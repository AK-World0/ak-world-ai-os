from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.notifications import (
    NotificationDelivery,
    NotificationEscalationRule,
    OperatingNotification,
)
from app.services.audit import record_audit_event


ACTIVE_NOTIFICATION_STATUSES = {"open", "acknowledged"}
TERMINAL_NOTIFICATION_STATUSES = {"resolved", "cancelled"}
ALLOWED_PRIORITIES = {"P1", "P2", "P3", "P4"}
ALLOWED_CHANNELS = {"in_app", "device"}

DEFAULT_RULES: dict[str, list[int]] = {
    "P1": [300, 900, 1800],
    "P2": [1800, 3600, 7200],
    "P3": [7200, 14400],
    "P4": [],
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


def _contains_sensitive_field(value: Any) -> bool:
    if isinstance(value, dict):
        for key, nested in value.items():
            normalized = str(key).strip().lower().replace("-", "_")
            if normalized in SENSITIVE_FIELD_NAMES or _contains_sensitive_field(nested):
                return True
        return False
    if isinstance(value, list):
        return any(_contains_sensitive_field(item) for item in value)
    return False


def validate_notification_content(
    *,
    title: str,
    message: str,
    metadata: dict[str, Any],
) -> None:
    if _contains_sensitive_field(metadata):
        raise ValueError("Sensitive credential fields are not allowed in notification metadata")
    combined = f"{title}\n{message}".lower()
    forbidden_markers = ("dvc_", "pair_", "authorization: bearer ", "x-ak-device-secret")
    if any(marker in combined for marker in forbidden_markers):
        raise ValueError("Secret-like credential material is not allowed in notification content")


def ensure_default_escalation_rule(
    db: Session,
    *,
    tenant_id: str,
    priority: str,
) -> NotificationEscalationRule:
    if priority not in ALLOWED_PRIORITIES:
        raise ValueError(f"Unsupported notification priority: {priority}")
    rule_key = f"default-{priority.lower()}"
    item = db.scalar(
        select(NotificationEscalationRule).where(
            NotificationEscalationRule.tenant_id == tenant_id,
            NotificationEscalationRule.rule_key == rule_key,
        )
    )
    if item is not None:
        return item

    item = NotificationEscalationRule(
        tenant_id=tenant_id,
        rule_key=rule_key,
        name=f"Default {priority} notification escalation",
        priority=priority,
        enabled=True,
        stage_delays_seconds=list(DEFAULT_RULES[priority]),
        channels=["in_app", "device"],
        timezone="UTC",
        rule_metadata={
            "system_default": True,
            "external_channels_enabled": False,
        },
    )
    db.add(item)
    db.flush()
    return item


def _first_escalation_time(
    *,
    now: datetime,
    rule: NotificationEscalationRule,
) -> datetime | None:
    if not rule.enabled:
        return None
    delays = [int(item) for item in list(rule.stage_delays_seconds or [])]
    if not delays:
        return None
    return now + timedelta(seconds=delays[0])


def _delivery_key(
    notification_id: str,
    *,
    channel: str,
    stage: int,
    device_id: str | None = None,
) -> str:
    suffix = device_id or "generic"
    return f"notification:{notification_id}:{channel}:stage:{stage}:{suffix}"


def ensure_delivery(
    db: Session,
    *,
    notification: OperatingNotification,
    channel: str,
    stage: int,
    status: str,
    device_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> NotificationDelivery:
    if channel not in ALLOWED_CHANNELS:
        raise ValueError(f"Unsupported notification channel: {channel}")
    key = _delivery_key(
        notification.id,
        channel=channel,
        stage=stage,
        device_id=device_id,
    )
    existing = db.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.tenant_id == notification.tenant_id,
            NotificationDelivery.delivery_key == key,
        )
    )
    if existing is not None:
        return existing

    now = utc_now()
    item = NotificationDelivery(
        tenant_id=notification.tenant_id,
        notification_id=notification.id,
        recipient_user_id=notification.recipient_user_id,
        device_id=device_id,
        delivery_key=key,
        channel=channel,
        status=status,
        attempt_count=1 if status == "delivered" else 0,
        last_attempt_at=now if status == "delivered" else None,
        delivered_at=now if status == "delivered" else None,
        delivery_metadata={
            **(metadata or {}),
            "stage": stage,
            "external_delivery": False,
        },
    )
    db.add(item)
    db.flush()
    return item


def create_notification(
    db: Session,
    *,
    tenant_id: str,
    recipient_user_id: str,
    category: str,
    priority: str,
    title: str,
    message: str,
    source_type: str,
    source_id: str | None = None,
    correlation_key: str | None = None,
    dedupe_key: str | None = None,
    metadata: dict[str, Any] | None = None,
    actor_user_id: str | None = None,
) -> tuple[OperatingNotification, bool]:
    clean_metadata = dict(metadata or {})
    validate_notification_content(
        title=title,
        message=message,
        metadata=clean_metadata,
    )
    if priority not in ALLOWED_PRIORITIES:
        raise ValueError(f"Unsupported notification priority: {priority}")

    if dedupe_key:
        existing = db.scalar(
            select(OperatingNotification).where(
                OperatingNotification.tenant_id == tenant_id,
                OperatingNotification.dedupe_key == dedupe_key,
                OperatingNotification.status.in_(ACTIVE_NOTIFICATION_STATUSES),
            )
        )
        if existing is not None:
            record_audit_event(
                db,
                tenant_id=tenant_id,
                actor_user_id=actor_user_id,
                action="notification.deduplicated",
                resource_type="notification",
                resource_id=existing.id,
                metadata={"dedupe_key": dedupe_key},
            )
            return existing, False

    now = utc_now()
    rule = ensure_default_escalation_rule(
        db,
        tenant_id=tenant_id,
        priority=priority,
    )
    item = OperatingNotification(
        tenant_id=tenant_id,
        recipient_user_id=recipient_user_id,
        escalation_rule_id=rule.id,
        category=category.strip().lower(),
        priority=priority,
        status="open",
        title=title.strip(),
        message=message.strip(),
        source_type=source_type.strip().lower(),
        source_id=source_id,
        correlation_key=correlation_key,
        dedupe_key=dedupe_key,
        escalation_stage=0,
        next_escalation_at=_first_escalation_time(now=now, rule=rule),
        notification_metadata={
            **clean_metadata,
            "external_delivery_enabled": False,
        },
    )
    db.add(item)
    db.flush()

    ensure_delivery(
        db,
        notification=item,
        channel="in_app",
        stage=0,
        status="delivered",
        metadata={"reason": "notification_created"},
    )
    if "device" in set(rule.channels or []):
        ensure_delivery(
            db,
            notification=item,
            channel="device",
            stage=0,
            status="pending",
            metadata={"reason": "notification_created", "fanout_pending": True},
        )

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="notification.created",
        resource_type="notification",
        resource_id=item.id,
        metadata={
            "category": item.category,
            "priority": item.priority,
            "source_type": item.source_type,
            "recipient_user_id": item.recipient_user_id,
            "external_delivery": False,
        },
    )
    return item, True


def transition_notification(
    db: Session,
    *,
    item: OperatingNotification,
    action: str,
    actor_user_id: str | None,
    note: str | None = None,
) -> OperatingNotification:
    now = utc_now()
    previous = item.status

    if action == "read":
        item.read_at = item.read_at or now
    elif action == "acknowledge":
        if item.status != "open":
            raise ValueError("Only open notifications can be acknowledged")
        item.status = "acknowledged"
        item.read_at = item.read_at or now
        item.acknowledged_at = now
        item.next_escalation_at = None
    elif action == "resolve":
        if item.status not in {"open", "acknowledged"}:
            raise ValueError("Only active notifications can be resolved")
        item.status = "resolved"
        item.read_at = item.read_at or now
        item.resolved_at = now
        item.next_escalation_at = None
    elif action == "cancel":
        if item.status in TERMINAL_NOTIFICATION_STATUSES:
            raise ValueError("Notification is already terminal")
        item.status = "cancelled"
        item.next_escalation_at = None
    elif action == "reopen":
        if item.status not in TERMINAL_NOTIFICATION_STATUSES:
            raise ValueError("Only terminal notifications can be reopened")
        rule = None
        if item.escalation_rule_id:
            rule = db.get(NotificationEscalationRule, item.escalation_rule_id)
        if rule is None:
            rule = ensure_default_escalation_rule(
                db,
                tenant_id=item.tenant_id,
                priority=item.priority,
            )
            item.escalation_rule_id = rule.id
        item.status = "open"
        item.acknowledged_at = None
        item.resolved_at = None
        item.escalation_stage = 0
        item.next_escalation_at = _first_escalation_time(now=now, rule=rule)
    else:
        raise ValueError(f"Unsupported notification action: {action}")

    if action in {"acknowledge", "resolve", "cancel"}:
        db.execute(
            update(NotificationDelivery)
            .where(
                NotificationDelivery.tenant_id == item.tenant_id,
                NotificationDelivery.notification_id == item.id,
                NotificationDelivery.status.in_(("pending", "fanout")),
            )
            .values(
                status="cancelled",
                error_message=f"Notification {action}d before pending delivery",
                updated_at=now,
            )
        )

    record_audit_event(
        db,
        tenant_id=item.tenant_id,
        actor_user_id=actor_user_id,
        action=f"notification.{action}",
        resource_type="notification",
        resource_id=item.id,
        metadata={
            "previous_status": previous,
            "status": item.status,
            "note": note or "",
            "escalation_stage": item.escalation_stage,
        },
    )
    return item


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour, minute = value.split(":", 1)
    return int(hour), int(minute)


def _quiet_hours_defer_until(
    *,
    now: datetime,
    rule: NotificationEscalationRule,
) -> datetime | None:
    if not rule.quiet_hours_start or not rule.quiet_hours_end:
        return None
    try:
        zone = ZoneInfo(rule.timezone or "UTC")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("UTC")

    local_now = now.astimezone(zone)
    start_h, start_m = _parse_hhmm(rule.quiet_hours_start)
    end_h, end_m = _parse_hhmm(rule.quiet_hours_end)
    current_minutes = local_now.hour * 60 + local_now.minute
    start_minutes = start_h * 60 + start_m
    end_minutes = end_h * 60 + end_m

    if start_minutes == end_minutes:
        return None

    in_quiet = False
    target_day = local_now.date()
    if start_minutes < end_minutes:
        in_quiet = start_minutes <= current_minutes < end_minutes
    else:
        in_quiet = current_minutes >= start_minutes or current_minutes < end_minutes
        if current_minutes >= start_minutes:
            target_day = (local_now + timedelta(days=1)).date()

    if not in_quiet:
        return None

    target_local = datetime(
        target_day.year,
        target_day.month,
        target_day.day,
        end_h,
        end_m,
        tzinfo=zone,
    )
    return target_local.astimezone(UTC)


def process_due_notifications(
    db: Session,
    *,
    now: datetime | None = None,
    limit: int = 100,
) -> int:
    current = now or utc_now()
    items = db.scalars(
        select(OperatingNotification)
        .where(
            OperatingNotification.status == "open",
            OperatingNotification.next_escalation_at.is_not(None),
            OperatingNotification.next_escalation_at <= current,
        )
        .order_by(
            OperatingNotification.next_escalation_at.asc(),
            OperatingNotification.created_at.asc(),
        )
        .limit(limit)
    ).all()

    processed = 0
    for item in items:
        rule = (
            db.get(NotificationEscalationRule, item.escalation_rule_id)
            if item.escalation_rule_id
            else None
        )
        if rule is None or not rule.enabled:
            item.next_escalation_at = None
            continue

        defer_until = _quiet_hours_defer_until(now=current, rule=rule)
        if defer_until is not None and defer_until > current:
            item.next_escalation_at = defer_until
            record_audit_event(
                db,
                tenant_id=item.tenant_id,
                actor_user_id=None,
                action="notification.escalation.deferred_quiet_hours",
                resource_type="notification",
                resource_id=item.id,
                metadata={
                    "defer_until": defer_until.isoformat(),
                    "timezone": rule.timezone,
                },
            )
            processed += 1
            continue

        delays = [int(value) for value in list(rule.stage_delays_seconds or [])]
        next_stage = item.escalation_stage + 1
        item.escalation_stage = next_stage

        ensure_delivery(
            db,
            notification=item,
            channel="in_app",
            stage=next_stage,
            status="delivered",
            metadata={"reason": "escalation_stage"},
        )
        if "device" in set(rule.channels or []):
            ensure_delivery(
                db,
                notification=item,
                channel="device",
                stage=next_stage,
                status="pending",
                metadata={"reason": "escalation_stage", "fanout_pending": True},
            )

        if next_stage < len(delays):
            item.next_escalation_at = current + timedelta(seconds=delays[next_stage])
        else:
            item.next_escalation_at = None

        record_audit_event(
            db,
            tenant_id=item.tenant_id,
            actor_user_id=None,
            action="notification.escalated",
            resource_type="notification",
            resource_id=item.id,
            metadata={
                "priority": item.priority,
                "escalation_stage": item.escalation_stage,
                "next_escalation_at": (
                    item.next_escalation_at.isoformat()
                    if item.next_escalation_at
                    else None
                ),
                "external_delivery": False,
            },
        )
        processed += 1

    if processed:
        db.commit()
    return processed
