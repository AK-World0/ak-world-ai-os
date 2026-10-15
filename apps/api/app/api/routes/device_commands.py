from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import ApprovalRequest, DeviceCapabilityGrant, DeviceCommand, ExecutiveDevice
from app.schemas.devices import (
    DeviceActionCatalogItem,
    DeviceCommandCancel,
    DeviceCommandCreate,
    DeviceCommandRead,
)
from app.services.audit import record_audit_event
from app.services.gui_workflow import validate_gui_plan
from app.services.device_commands import (
    DEVICE_ACTIONS,
    attempt_dispatch_device_command,
    cancel_device_command,
    command_request_fingerprint,
    expire_device_command,
    validate_device_command_payload,
)
from app.services.device_security import DEVICE_CAPABILITIES

router = APIRouter(prefix="/workspaces/{workspace}", tags=["device-commands"])


def _command_read(item: DeviceCommand) -> DeviceCommandRead:
    return DeviceCommandRead(
        id=item.id,
        device_id=item.device_id,
        requested_by_user_id=item.requested_by_user_id,
        requested_by_agent_id=item.requested_by_agent_id,
        action_type=item.action_type,
        capability=item.capability,
        risk_level=item.risk_level,
        status=item.status,
        idempotency_key=item.idempotency_key,
        correlation_id=item.correlation_id,
        approval_required=item.approval_required,
        approval_request_id=item.approval_request_id,
        timeout_seconds=item.timeout_seconds,
        expires_at=item.expires_at,
        dispatch_attempts=item.dispatch_attempts,
        dispatched_at=item.dispatched_at,
        last_dispatched_at=item.last_dispatched_at,
        acknowledged_at=item.acknowledged_at,
        execution_session_id=item.execution_session_id,
        completed_at=item.completed_at,
        payload=item.command_payload,
        result=item.command_result,
        verification=item.verification,
        error_message=item.error_message,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _get_device(db: DbSession, tenant_id: str, device_id: str) -> ExecutiveDevice:
    item = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == device_id,
            ExecutiveDevice.tenant_id == tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return item


def _require_commandable_device(item: ExecutiveDevice) -> None:
    if item.status != "trusted" or item.trust_level != "paired" or item.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Device is not trusted for command execution",
        )


def _get_command(
    db: DbSession,
    *,
    tenant_id: str,
    device_id: str,
    command_id: str,
) -> DeviceCommand:
    item = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.id == command_id,
            DeviceCommand.tenant_id == tenant_id,
            DeviceCommand.device_id == device_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device command not found")
    if expire_device_command(db, item):
        db.commit()
        db.refresh(item)
    return item


@router.get("/device-actions/catalog", response_model=list[DeviceActionCatalogItem])
def list_device_action_catalog(
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.commands.view"))],
) -> list[DeviceActionCatalogItem]:
    _ = access
    output: list[DeviceActionCatalogItem] = []
    for item in DEVICE_ACTIONS.values():
        capability = DEVICE_CAPABILITIES[item.capability]
        output.append(
            DeviceActionCatalogItem(
                action_type=item.action_type,
                capability=item.capability,
                risk_level=capability.risk_level,
                approval_required=capability.approval_required,
                description=item.description,
            )
        )
    return output


@router.get(
    "/devices/{device_id}/commands",
    response_model=list[DeviceCommandRead],
)
def list_device_commands(
    device_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.commands.view"))],
) -> list[DeviceCommandRead]:
    _get_device(db, access.membership.tenant_id, device_id)
    items = db.scalars(
        select(DeviceCommand)
        .where(
            DeviceCommand.tenant_id == access.membership.tenant_id,
            DeviceCommand.device_id == device_id,
        )
        .order_by(DeviceCommand.created_at.desc())
    ).all()
    changed = False
    for item in items:
        changed = expire_device_command(db, item) or changed
    if changed:
        db.commit()
    return [_command_read(item) for item in items]


@router.get(
    "/devices/{device_id}/commands/{command_id}",
    response_model=DeviceCommandRead,
)
def read_device_command(
    device_id: str,
    command_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.commands.view"))],
) -> DeviceCommandRead:
    _get_device(db, access.membership.tenant_id, device_id)
    item = _get_command(
        db,
        tenant_id=access.membership.tenant_id,
        device_id=device_id,
        command_id=command_id,
    )
    return _command_read(item)


@router.post(
    "/devices/{device_id}/commands",
    response_model=DeviceCommandRead,
    status_code=status.HTTP_201_CREATED,
)
def create_device_command(
    device_id: str,
    payload: DeviceCommandCreate,
    response: Response,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.commands.manage"))],
) -> DeviceCommandRead:
    device = _get_device(db, access.membership.tenant_id, device_id)
    _require_commandable_device(device)

    action_spec = DEVICE_ACTIONS.get(payload.action_type)
    if action_spec is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported device action",
        )

    try:
        validate_device_command_payload(payload.payload)
        if payload.action_type == "gui.workflow":
            required = validate_gui_plan(payload.payload)
            for capability in required:
                allowed = db.scalar(select(DeviceCapabilityGrant).where(
                    DeviceCapabilityGrant.tenant_id == device.tenant_id,
                    DeviceCapabilityGrant.device_id == device.id,
                    DeviceCapabilityGrant.capability == capability,
                    DeviceCapabilityGrant.allowed.is_(True),
                ))
                if allowed is None:
                    raise HTTPException(status_code=403, detail="Required GUI capability is not granted")
            if device.platform != "windows":
                raise ValueError("Windows GUI target required")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    grant = db.scalar(
        select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.tenant_id == access.membership.tenant_id,
            DeviceCapabilityGrant.device_id == device.id,
            DeviceCapabilityGrant.capability == action_spec.capability,
        )
    )
    if grant is None or not grant.allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Required device capability is not granted",
        )

    capability_spec = DEVICE_CAPABILITIES[action_spec.capability]
    approval_required = capability_spec.approval_required or grant.approval_required
    fingerprint = command_request_fingerprint(
        device_id=device.id,
        action_type=payload.action_type,
        payload=payload.payload,
        timeout_seconds=payload.timeout_seconds,
        requested_by_agent_id=payload.requested_by_agent_id,
        correlation_id=payload.correlation_id,
    )

    existing = db.scalar(
        select(DeviceCommand).where(
            DeviceCommand.tenant_id == access.membership.tenant_id,
            DeviceCommand.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_fingerprint != fingerprint:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": "Idempotency key was already used for a different command request",
                    "command_id": existing.id,
                },
            )
        response.status_code = status.HTTP_200_OK
        return _command_read(existing)

    now = datetime.now(UTC)
    queue_lifetime_seconds = max(
        payload.timeout_seconds,
        3600 if approval_required else 600,
    )
    item = DeviceCommand(
        tenant_id=access.membership.tenant_id,
        device_id=device.id,
        requested_by_user_id=access.user.id,
        requested_by_agent_id=payload.requested_by_agent_id,
        action_type=payload.action_type,
        capability=action_spec.capability,
        risk_level=capability_spec.risk_level,
        status="waiting_approval" if approval_required else "queued",
        idempotency_key=payload.idempotency_key,
        request_fingerprint=fingerprint,
        correlation_id=payload.correlation_id,
        approval_required=approval_required,
        timeout_seconds=payload.timeout_seconds,
        expires_at=now + timedelta(seconds=queue_lifetime_seconds),
        command_payload=dict(payload.payload),
        command_result={},
        verification={},
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key already used",
        ) from exc

    if approval_required:
        approval = ApprovalRequest(
            tenant_id=access.membership.tenant_id,
            requested_by_user_id=access.user.id,
            requested_by_agent_id=payload.requested_by_agent_id,
            action_type="device.command.execute",
            risk_level=capability_spec.risk_level,
            status="pending",
            title=f"Approve device action: {payload.action_type}",
            summary=(
                f"Allow {payload.action_type} on trusted device {device.display_name}. "
                "The command remains blocked until an authorized human approves it."
            ),
            evidence={
                "command_id": item.id,
                "device_id": device.id,
                "device_name": device.display_name,
                "action_type": item.action_type,
                "capability": item.capability,
                "risk_level": item.risk_level,
                "payload_keys": sorted(item.command_payload),
                **({"gui_plan": item.command_payload} if item.action_type == "gui.workflow" else {}),
            },
            required_permission="devices.commands.manage",
        )
        db.add(approval)
        db.flush()
        item.approval_request_id = approval.id

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="device.command.created",
        resource_type="device_command",
        resource_id=item.id,
        metadata={
            "device_id": device.id,
            "action_type": item.action_type,
            "capability": item.capability,
            "risk_level": item.risk_level,
            "approval_required": item.approval_required,
            "status": item.status,
        },
    )
    db.commit()
    db.refresh(item)

    if item.status == "queued":
        attempt_dispatch_device_command(db, item)
        db.commit()
        db.refresh(item)

    return _command_read(item)


@router.post(
    "/devices/{device_id}/commands/{command_id}/cancel",
    response_model=DeviceCommandRead,
)
def cancel_command(
    device_id: str,
    command_id: str,
    payload: DeviceCommandCancel,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.commands.manage"))],
) -> DeviceCommandRead:
    _get_device(db, access.membership.tenant_id, device_id)
    item = _get_command(
        db,
        tenant_id=access.membership.tenant_id,
        device_id=device_id,
        command_id=command_id,
    )
    try:
        cancel_device_command(
            db,
            item,
            actor_user_id=access.user.id,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    db.commit()
    db.refresh(item)
    return _command_read(item)

