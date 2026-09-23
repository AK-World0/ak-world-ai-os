from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.devices import ExecutiveDevice
from app.models.notifications import NotificationDelivery, OperatingNotification
from app.services.audit import record_audit_event
from app.services.device_realtime import DevicePresenceBroker, get_device_presence_broker
from app.services.notifications import ensure_delivery

DEVICE_NOTIFICATION_RETRY_SECONDS = 15
MAX_PENDING_PER_DEVICE = 50


def utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    # Normalize DB datetimes for SQLite/PostgreSQL-safe UTC comparison.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def notification_event_payload(
    *,
    delivery: NotificationDelivery,
    notification: OperatingNotification,
) -> dict[str, Any]:
    metadata = dict(delivery.delivery_metadata or {})
    return {
        "type": "notification.deliver",
        "payload": {
            "delivery_id": delivery.id,
            "notification_id": notification.id,
            "category": notification.category,
            "priority": notification.priority,
            "title": notification.title,
            "message": notification.message,
            "escalation_stage": int(metadata.get("stage", notification.escalation_stage or 0)),
            "created_at": notification.created_at.isoformat(),
            "ack_required": True,
            "protocol_version": 1,
        },
    }


def _trusted_device(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
) -> ExecutiveDevice | None:
    return db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == device_id,
            ExecutiveDevice.tenant_id == tenant_id,
            ExecutiveDevice.status == "trusted",
        )
    )


def _delivery_for_stage(
    db: Session,
    *,
    notification_id: str,
    device_id: str,
    stage: int,
) -> NotificationDelivery | None:
    rows = db.scalars(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == notification_id,
            NotificationDelivery.device_id == device_id,
            NotificationDelivery.channel == "device",
        )
    ).all()
    for row in rows:
        metadata = dict(row.delivery_metadata or {})
        try:
            row_stage = int(metadata.get("stage", 0))
        except (TypeError, ValueError):
            row_stage = 0
        if row_stage == stage:
            return row
    return None


def dispatch_pending_notification_deliveries(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
    broker: DevicePresenceBroker | None = None,
    now: datetime | None = None,
    limit: int = MAX_PENDING_PER_DEVICE,
) -> int:
    current = _as_utc(now) if now is not None else utc_now()
    active_broker = broker or get_device_presence_broker()

    device = _trusted_device(db, tenant_id=tenant_id, device_id=device_id)
    if device is None:
        return 0

    changed = 0

    generic_rows = db.scalars(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.tenant_id == tenant_id,
            NotificationDelivery.recipient_user_id == device.owner_user_id,
            NotificationDelivery.channel == "device",
            NotificationDelivery.device_id.is_(None),
            NotificationDelivery.status.in_(("pending", "fanout")),
        )
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
    ).all()

    for parent in generic_rows:
        notification = db.get(OperatingNotification, parent.notification_id)
        if notification is None or notification.status != "open":
            if parent.status != "cancelled":
                parent.status = "cancelled"
                parent.error_message = "Notification is no longer open"
                changed += 1
            continue

        parent_meta = dict(parent.delivery_metadata or {})
        try:
            stage = int(parent_meta.get("stage", notification.escalation_stage or 0))
        except (TypeError, ValueError):
            stage = int(notification.escalation_stage or 0)

        existing = _delivery_for_stage(
            db,
            notification_id=notification.id,
            device_id=device.id,
            stage=stage,
        )
        if existing is None:
            ensure_delivery(
                db,
                notification=notification,
                channel="device",
                stage=stage,
                status="pending",
                device_id=device.id,
                metadata={
                    "reason": "trusted_device_fanout",
                    "parent_delivery_id": parent.id,
                    "transport": "realtime",
                },
            )
            changed += 1

        if parent.status != "fanout" or parent_meta.get("fanout_pending", True):
            parent.status = "fanout"
            parent.delivery_metadata = {
                **parent_meta,
                "stage": stage,
                "fanout_pending": False,
                "fanout_completed_at": current.isoformat(),
                "external_delivery": False,
            }
            changed += 1

    pending = db.scalars(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.tenant_id == tenant_id,
            NotificationDelivery.device_id == device.id,
            NotificationDelivery.channel == "device",
            NotificationDelivery.status == "pending",
        )
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
    ).all()

    try:
        presence = active_broker.snapshot(tenant_id=tenant_id, device_id=device.id)
    except Exception:
        return changed

    if presence.connection_state != "online" or presence.active_sessions < 1:
        return changed

    retry_before = current - timedelta(seconds=DEVICE_NOTIFICATION_RETRY_SECONDS)

    for delivery in pending:
        notification = db.get(OperatingNotification, delivery.notification_id)
        if notification is None or notification.status != "open":
            delivery.status = "cancelled"
            delivery.error_message = "Notification is no longer open"
            changed += 1
            continue

        if (
            delivery.last_attempt_at is not None
            and _as_utc(delivery.last_attempt_at) > retry_before
        ):
            continue

        payload = notification_event_payload(
            delivery=delivery,
            notification=notification,
        )
        published = int(
            active_broker.client.publish(
                active_broker.event_channel(tenant_id, device.id),
                json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str),
            )
            or 0
        )
        if published < 1:
            continue

        delivery.attempt_count = int(delivery.attempt_count or 0) + 1
        delivery.last_attempt_at = current
        delivery.error_message = None
        delivery.delivery_metadata = {
            **dict(delivery.delivery_metadata or {}),
            "transport": "realtime",
            "last_dispatch_at": current.isoformat(),
            "last_subscriber_count": published,
            "external_delivery": False,
        }
        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=None,
            action="notification.delivery.dispatched",
            resource_type="notification",
            resource_id=notification.id,
            metadata={
                "delivery_id": delivery.id,
                "device_id": device.id,
                "attempt_count": delivery.attempt_count,
                "transport": "realtime",
                "external_delivery": False,
            },
        )
        changed += 1

    return changed


def acknowledge_notification_delivery(
    db: Session,
    *,
    tenant_id: str,
    device_id: str,
    delivery_id: str,
    notification_id: str,
    session_id: str,
    displayed: bool,
    note: str | None = None,
    transport: str = "realtime",
    external_delivery: bool = False,
) -> NotificationDelivery:
    if not displayed:
        raise ValueError("Notification delivery can only be acknowledged after visible display")
    if note is not None and len(note) > 280:
        raise ValueError("Notification acknowledgement note is too long")

    delivery = db.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.id == delivery_id,
            NotificationDelivery.tenant_id == tenant_id,
            NotificationDelivery.device_id == device_id,
            NotificationDelivery.notification_id == notification_id,
            NotificationDelivery.channel == "device",
        )
    )
    if delivery is None:
        raise LookupError("Notification delivery was not found for this device")

    if delivery.status == "delivered":
        return delivery
    if delivery.status != "pending":
        raise ValueError(f"Notification delivery is not pending: {delivery.status}")

    notification = db.get(OperatingNotification, notification_id)
    if notification is None:
        raise LookupError("Notification was not found")

    now = utc_now()
    delivery.status = "delivered"
    delivery.delivered_at = now
    delivery.last_attempt_at = delivery.last_attempt_at or now
    delivery.attempt_count = max(1, int(delivery.attempt_count or 0))
    delivery.error_message = None
    delivery.delivery_metadata = {
        **dict(delivery.delivery_metadata or {}),
        "displayed": True,
        "acknowledged_at": now.isoformat(),
        "ack_session_id": session_id,
        "ack_transport": transport,
        "external_delivery": external_delivery,
    }

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=None,
        action="notification.delivery.acknowledged",
        resource_type="notification",
        resource_id=notification.id,
        metadata={
            "delivery_id": delivery.id,
            "device_id": device_id,
            "displayed": True,
            "session_id": session_id,
            "transport": transport,
            "external_delivery": external_delivery,
        },
    )
    return delivery
