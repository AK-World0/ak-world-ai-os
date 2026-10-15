from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, DeviceCapabilityGrant, DeviceCommand, ExecutiveDevice
from app.services.audit import record_audit_event
from app.services.device_realtime import DevicePresenceBroker, get_device_presence_broker
from app.services.device_security import DEVICE_CAPABILITIES

MAX_DEVICE_COMMAND_PAYLOAD_BYTES = 8192
MAX_PENDING_DISPATCH_PER_CONNECT = 20

TERMINAL_COMMAND_STATUSES = {
    "completed",
    "failed",
    "verification_failed",
    "cancelled",
    "expired",
    "blocked",
}


@dataclass(frozen=True)
class DeviceActionSpec:
    action_type: str
    capability: str
    description: str


DEVICE_ACTIONS: dict[str, DeviceActionSpec] = {
    item.action_type: item
    for item in (
        DeviceActionSpec(
            "screen.read",
            "device.screen.read",
            "Read the currently visible authorized screen.",
        ),
        DeviceActionSpec(
            "notifications.read",
            "device.notifications.read",
            "Read authorized operating-system notifications.",
        ),
        DeviceActionSpec(
            "microphone.use",
            "device.microphone.use",
            "Use the microphone for an active owner task.",
        ),
        DeviceActionSpec("camera.use", "device.camera.use", "Use the camera for an explicit owner task."),
        DeviceActionSpec(
            "clipboard.read",
            "device.clipboard.read",
            "Read owner-authorized clipboard content.",
        ),
        DeviceActionSpec(
            "clipboard.write",
            "device.clipboard.write",
            "Write owner-approved clipboard content.",
        ),
        DeviceActionSpec("gui.workflow", "device.commands.execute", "Run an approved bounded Windows UI Automation workflow."),
        DeviceActionSpec("app.launch", "device.apps.launch", "Launch an installed application."),
        DeviceActionSpec("note.create", "device.files.write", "Create a new desktop text note without overwriting an existing file."),
        DeviceActionSpec(
            "browser.control",
            "device.browser.control",
            "Control an authorized browser session.",
        ),
        DeviceActionSpec(
            "keyboard.type",
            "device.keyboard.control",
            "Type into an authorized active application.",
        ),
        DeviceActionSpec(
            "pointer.control",
            "device.pointer.control",
            "Control pointer actions in an authorized application.",
        ),
        DeviceActionSpec("file.read", "device.files.read", "Read an owner-authorized local file."),
        DeviceActionSpec(
            "file.write",
            "device.files.write",
            "Create or modify an owner-authorized local file.",
        ),
        DeviceActionSpec("file.delete", "device.files.delete", "Delete an owner-authorized local file."),
        DeviceActionSpec("command.execute", "device.commands.execute", "Execute a governed local command."),
        DeviceActionSpec("system.settings", "device.system.settings", "Change governed system settings."),
    )
}


SENSITIVE_FIELD_NAMES = {
    "password",
    "passcode",
    "pin",
    "secret",
    "token",
    "api_key",
    "access_token",
    "refresh_token",
    "credential",
    "credentials",
}


def utc_now() -> datetime:
    return datetime.now(UTC)


def _json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")


def _contains_sensitive_field(value: Any) -> bool:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in SENSITIVE_FIELD_NAMES:
                return True
            if _contains_sensitive_field(nested):
                return True
        return False
    if isinstance(value, list):
        return any(_contains_sensitive_field(item) for item in value)
    return False


def validate_device_command_payload(payload: dict[str, Any]) -> None:
    size = len(_json_bytes(payload))
    if size > MAX_DEVICE_COMMAND_PAYLOAD_BYTES:
        raise ValueError(
            f"Device command payload exceeds {MAX_DEVICE_COMMAND_PAYLOAD_BYTES} bytes"
        )
    if _contains_sensitive_field(payload):
        raise ValueError(
            "Sensitive credentials are not allowed in persisted device command payloads"
        )


def validate_device_command_evidence(
    result: dict[str, Any],
    verification: dict[str, Any],
) -> None:
    combined_size = len(_json_bytes({"result": result, "verification": verification}))
    if combined_size > MAX_DEVICE_COMMAND_PAYLOAD_BYTES:
        raise ValueError(
            f"Device command result evidence exceeds {MAX_DEVICE_COMMAND_PAYLOAD_BYTES} bytes"
        )
    if _contains_sensitive_field(result) or _contains_sensitive_field(verification):
        raise ValueError(
            "Sensitive credentials are not allowed in persisted device command result evidence"
        )


def command_request_fingerprint(
    *,
    device_id: str,
    action_type: str,
    payload: dict[str, Any],
    timeout_seconds: int,
    requested_by_agent_id: str | None,
    correlation_id: str | None,
) -> str:
    digest_input = {
        "device_id": device_id,
        "action_type": action_type,
        "payload": payload,
        "timeout_seconds": timeout_seconds,
        "requested_by_agent_id": requested_by_agent_id,
        "correlation_id": correlation_id,
    }
    return hashlib.sha256(_json_bytes(digest_input)).hexdigest()


def command_event_payload(item: DeviceCommand) -> dict[str, Any]:
    return {
        "command_id": item.id,
        "action_type": item.action_type,
        "capability": item.capability,
        "risk_level": item.risk_level,
        "payload": dict(item.command_payload or {}),
        "correlation_id": item.correlation_id,
        "expires_at": item.expires_at.isoformat(),
        "dispatch_attempt": item.dispatch_attempts + 1,
        "ack_required": True,
        "protocol_version": 1,
    }


def _get_device(db: Session, item: DeviceCommand) -> ExecutiveDevice | None:
    return db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == item.device_id,
            ExecutiveDevice.tenant_id == item.tenant_id,
        )
    )


def _get_grant(db: Session, item: DeviceCommand) -> DeviceCapabilityGrant | None:
    return db.scalar(
        select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.tenant_id == item.tenant_id,
            DeviceCapabilityGrant.device_id == item.device_id,
            DeviceCapabilityGrant.capability == item.capability,
        )
    )


def _get_approval(db: Session, item: DeviceCommand) -> ApprovalRequest | None:
    if not item.approval_request_id:
        return None
    return db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == item.approval_request_id,
            ApprovalRequest.tenant_id == item.tenant_id,
        )
    )


def expire_device_command(
    db: Session,
    item: DeviceCommand,
    *,
    now: datetime | None = None,
) -> bool:
    current = now or utc_now()
    if item.status in TERMINAL_COMMAND_STATUSES:
        return False
    expires_at = item.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at > current:
        return False

    item.status = "expired"
    item.completed_at = current
    item.error_message = "Device command expired before completion."

    approval = _get_approval(db, item)
    if approval is not None and approval.status == "pending":
        approval.status = "rejected"
        approval.resolution_note = "Linked device command expired before execution."
        approval.resolved_at = current

    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=None,
        action="device.command.expired",
        resource_type="device_command",
        resource_id=item.id,
        outcome="warning",
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "capability": item.capability,
        },
    )
    return True


def _block_command(
    db: Session,
    item: DeviceCommand,
    *,
    reason: str,
) -> None:
    if item.status in TERMINAL_COMMAND_STATUSES:
        return
    item.status = "blocked"
    item.completed_at = utc_now()
    item.error_message = reason
    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=None,
        action="device.command.blocked",
        resource_type="device_command",
        resource_id=item.id,
        outcome="blocked",
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "capability": item.capability,
            "reason": reason,
        },
    )


def command_policy_allows_dispatch(db: Session, item: DeviceCommand) -> bool:
    if expire_device_command(db, item):
        return False

    spec = DEVICE_ACTIONS.get(item.action_type)
    if spec is None or spec.capability != item.capability:
        _block_command(db, item, reason="Command action/capability policy no longer matches.")
        return False

    device = _get_device(db, item)
    if (
        device is None
        or device.status != "trusted"
        or device.trust_level != "paired"
        or device.revoked_at is not None
    ):
        _block_command(db, item, reason="Device is not currently trusted for command execution.")
        return False

    grant = _get_grant(db, item)
    if grant is None or not grant.allowed:
        _block_command(db, item, reason="Required device capability is not granted.")
        return False

    capability_spec = DEVICE_CAPABILITIES[item.capability]
    must_approve = item.approval_required or capability_spec.approval_required or grant.approval_required
    if must_approve:
        approval = _get_approval(db, item)
        if approval is None:
            _block_command(db, item, reason="Required approval record is missing.")
            return False
        if approval.status == "pending":
            item.status = "waiting_approval"
            return False
        if approval.status != "approved":
            item.status = "cancelled"
            item.completed_at = utc_now()
            item.error_message = "Required approval was not granted."
            return False

    return True


def attempt_dispatch_device_command(
    db: Session,
    item: DeviceCommand,
    *,
    broker: DevicePresenceBroker | None = None,
) -> bool:
    if item.status not in {"queued", "waiting_approval"}:
        return False

    if not command_policy_allows_dispatch(db, item):
        return False

    if item.status == "waiting_approval":
        item.status = "queued"

    active_broker = broker or get_device_presence_broker()
    try:
        presence = active_broker.snapshot(
            tenant_id=item.tenant_id,
            device_id=item.device_id,
        )
    except Exception:
        return False

    if presence.connection_state != "online" or presence.active_sessions < 1:
        return False

    try:
        recipients = active_broker.publish_event(
            tenant_id=item.tenant_id,
            device_id=item.device_id,
            event_type="device.command",
            payload=command_event_payload(item),
        )
    except Exception:
        return False

    item.dispatch_attempts += 1
    item.last_dispatched_at = utc_now()
    if recipients < 1:
        return False

    item.status = "dispatched"
    item.dispatched_at = item.dispatched_at or item.last_dispatched_at
    item.expires_at = item.last_dispatched_at + timedelta(seconds=item.timeout_seconds)
    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=None,
        action="device.command.dispatched",
        resource_type="device_command",
        resource_id=item.id,
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "capability": item.capability,
            "dispatch_attempts": item.dispatch_attempts,
            "recipient_sessions": recipients,
        },
    )
    return True


def expire_active_device_commands(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
) -> int:
    items = db.scalars(
        select(DeviceCommand).where(
            DeviceCommand.tenant_id == tenant_id,
            DeviceCommand.device_id == device_id,
            DeviceCommand.status.in_(
                ("queued", "waiting_approval", "dispatched", "acknowledged")
            ),
        )
    ).all()
    expired = 0
    for item in items:
        if expire_device_command(db, item):
            expired += 1
    return expired


def dispatch_pending_device_commands(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
    broker: DevicePresenceBroker | None = None,
    limit: int = MAX_PENDING_DISPATCH_PER_CONNECT,
) -> int:
    items = db.scalars(
        select(DeviceCommand)
        .where(
            DeviceCommand.tenant_id == tenant_id,
            DeviceCommand.device_id == device_id,
            DeviceCommand.status.in_(("queued", "waiting_approval")),
        )
        .order_by(DeviceCommand.created_at.asc())
        .limit(limit)
    ).all()

    dispatched = 0
    for item in items:
        if attempt_dispatch_device_command(db, item, broker=broker):
            dispatched += 1
    return dispatched


def acknowledge_device_command(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
    command_id: str,
    session_id: str,
    accepted: bool,
    note: str | None = None,
) -> tuple[DeviceCommand, bool]:
    item = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.id == command_id,
            DeviceCommand.tenant_id == tenant_id,
            DeviceCommand.device_id == device_id,
        )
    )
    if item is None:
        raise LookupError("Device command not found")

    if item.status in TERMINAL_COMMAND_STATUSES:
        return item, False
    if expire_device_command(db, item):
        return item, False

    if item.status == "acknowledged":
        return item, item.execution_session_id == session_id

    if item.status != "dispatched":
        raise ValueError("Device command is not in an acknowledgeable state")

    if accepted:
        item.status = "acknowledged"
        item.acknowledged_at = utc_now()
        item.execution_session_id = session_id
        record_audit_event(
            db,
            tenant_id=item.tenant_id,
            actor_user_id=None,
            action="device.command.acknowledged",
            resource_type="device_command",
            resource_id=item.id,
            metadata={
                "device_id": item.device_id,
                "action_type": item.action_type,
                "execution_session_id": session_id,
            },
        )
        return item, True

    item.status = "failed"
    item.completed_at = utc_now()
    item.error_message = (note or "Device rejected the command.")[:2000]
    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=None,
        action="device.command.rejected_by_device",
        resource_type="device_command",
        resource_id=item.id,
        outcome="failure",
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "note": item.error_message,
        },
    )
    return item, False


def record_device_command_result(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
    command_id: str,
    session_id: str,
    outcome: str,
    result: dict[str, Any] | None,
    verification: dict[str, Any] | None,
    error_message: str | None = None,
) -> DeviceCommand:
    item = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.id == command_id,
            DeviceCommand.tenant_id == tenant_id,
            DeviceCommand.device_id == device_id,
        )
    )
    if item is None:
        raise LookupError("Device command not found")

    if item.status in TERMINAL_COMMAND_STATUSES:
        return item
    if expire_device_command(db, item):
        return item
    if item.status != "acknowledged":
        raise ValueError("Device command must be acknowledged before reporting a result")
    if item.execution_session_id != session_id:
        raise ValueError("Device command execution lease belongs to another realtime session")
    if outcome not in {"success", "failed", "cancelled"}:
        raise ValueError("Unsupported device command outcome")

    result_value = dict(result or {})
    verification_value = dict(verification or {})
    validate_device_command_evidence(result_value, verification_value)

    item.command_result = result_value
    item.verification = verification_value
    item.completed_at = utc_now()

    if outcome == "success":
        if item.verification.get("verified") is True:
            item.status = "completed"
            item.error_message = None
            audit_action = "device.command.completed"
            audit_outcome = "success"
        else:
            item.status = "verification_failed"
            item.error_message = "Device reported success without verified completion evidence."
            audit_action = "device.command.verification_failed"
            audit_outcome = "failure"
    elif outcome == "cancelled":
        item.status = "cancelled"
        item.error_message = (error_message or "Command cancelled by device runtime.")[:2000]
        audit_action = "device.command.cancelled_by_device"
        audit_outcome = "warning"
    else:
        item.status = "failed"
        item.error_message = (error_message or "Device command failed.")[:2000]
        audit_action = "device.command.failed"
        audit_outcome = "failure"

    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=None,
        action=audit_action,
        resource_type="device_command",
        resource_id=item.id,
        outcome=audit_outcome,
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "capability": item.capability,
            "verification": item.verification,
        },
    )
    return item


def cancel_device_command(
    db: Session,
    item: DeviceCommand,
    *,
    actor_user_id: str,
    note: str | None = None,
) -> DeviceCommand:
    if item.status in TERMINAL_COMMAND_STATUSES:
        return item
    if item.status not in {"waiting_approval", "queued"}:
        raise ValueError(
            "Dispatched or acknowledged commands cannot be safely cancelled from the cloud broker"
        )

    now = utc_now()
    item.status = "cancelled"
    item.completed_at = now
    item.error_message = (note or "Cancelled by an authorized user before dispatch.")[:2000]

    approval = _get_approval(db, item)
    if approval is not None and approval.status == "pending":
        approval.status = "rejected"
        approval.resolved_by_user_id = actor_user_id
        approval.resolution_note = "Linked device command was cancelled before dispatch."
        approval.resolved_at = now
        record_audit_event(
            db,
            tenant_id=item.tenant_id,
            actor_user_id=actor_user_id,
            action="approval.rejected",
            resource_type="approval",
            resource_id=approval.id,
            outcome="warning",
            metadata={
                "reason": "linked_device_command_cancelled",
                "device_command_id": item.id,
            },
        )

    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=actor_user_id,
        action="device.command.cancelled",
        resource_type="device_command",
        resource_id=item.id,
        outcome="warning",
        metadata={
            "device_id": item.device_id,
            "action_type": item.action_type,
            "note": item.error_message,
        },
    )
    return item

