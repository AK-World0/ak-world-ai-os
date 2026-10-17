"""Opt-in fallback for new, authorized companion reminders only.

Never processes the general notification backlog, schedules, or unrelated tenants.
A successful relay send is not a visible-device delivery receipt.
"""
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import exists, or_, select

from app.core.config import get_settings
from app.models import JobRun, OperatingNotification, Tenant, User, WorkTask
from app.models.devices import ExecutiveDevice
from app.models.notifications import NotificationDelivery
from app.services.access import get_membership_for_workspace
from app.services import device_push
from app.services.notifications import ensure_delivery

@dataclass(frozen=True)
class DeliveryScope:
    tenant_id: str
    owner_user_id: str
    not_before: datetime

    def __post_init__(self):
        UUID(self.tenant_id)
        UUID(self.owner_user_id)
        if self.not_before.tzinfo is None:
            raise ValueError("Companion notification cutoff must include timezone")

    @classmethod
    def from_environment(cls, env):
        mode = env.get("COMPANION_NOTIFICATION_DELIVERY_ENABLED", "0")
        if mode == "0":
            return None
        if mode != "1":
            raise ValueError("Invalid companion notification activation flag")
        return cls(env["COMPANION_DELIVERY_TENANT_ID"], env["COMPANION_DELIVERY_OWNER_ID"],
                   datetime.fromisoformat(env["COMPANION_DELIVERY_NOT_BEFORE"]))

def _utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

def _authorized(db, job, scope):
    meta = job.run_metadata or {}
    user, tenant = db.get(User, scope.owner_user_id), db.get(Tenant, scope.tenant_id)
    requested = db.get(ExecutiveDevice, meta.get("requested_from_device")) if meta.get("requested_from_device") else None
    if (not user or not user.is_active or not tenant or tenant.status != "active"
        or job.owner_type != "user" or job.owner_id != user.id
        or meta.get("source") != "executive-companion"
        or meta.get("requested_by_user_id") != user.id or requested is None
        or requested.tenant_id != tenant.id or requested.owner_user_id != user.id
        or requested.status != "trusted" or requested.revoked_at is not None):
        return False
    task = db.get(WorkTask, meta.get("task_id")) if meta.get("task_id") else None
    if (task is None or task.tenant_id != tenant.id or task.assignee_id != user.id
        or task.assignee_type != "user" or task.status in {"done", "cancelled"}
        or (task.task_metadata or {}).get("source") != "companion-reminder"):
        return False
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug)
    return bool(membership and (user.is_platform_admin or
        "notifications.manage" in {p.code for p in membership.role.permissions}))

def process_companion_fallbacks(db, scope, *, settings=None, now=None, limit=25):
    config = settings or get_settings()
    if scope is None or not config.fcm_relay_enabled:
        return 0
    if not isinstance(scope, DeliveryScope) or not 1 <= limit <= 25:
        raise ValueError("Bounded explicit companion delivery scope required")
    current = _utc(now or datetime.now(UTC))
    if _utc(scope.not_before) > current:
        raise ValueError("Companion delivery cutoff cannot be in the future")
    final_delivery = exists(select(NotificationDelivery.id).where(
        NotificationDelivery.notification_id == OperatingNotification.id,
        NotificationDelivery.device_id == ExecutiveDevice.id,
        NotificationDelivery.channel == "device",
        or_(NotificationDelivery.status.in_(("delivered", "cancelled")),
            NotificationDelivery.delivery_metadata["fcm_sent_at"].as_string().is_not(None)),
    ).correlate(OperatingNotification, ExecutiveDevice))
    waiting_device = exists(select(ExecutiveDevice.id).where(
        ExecutiveDevice.tenant_id == scope.tenant_id,
        ExecutiveDevice.owner_user_id == scope.owner_user_id,
        ExecutiveDevice.platform == "android", ExecutiveDevice.status == "trusted",
        ExecutiveDevice.revoked_at.is_(None), ~final_delivery,
    ).correlate(OperatingNotification))
    notifications = db.scalars(select(OperatingNotification).join(
        JobRun, JobRun.id == OperatingNotification.source_id).where(
        OperatingNotification.tenant_id == scope.tenant_id,
        OperatingNotification.recipient_user_id == scope.owner_user_id,
        OperatingNotification.source_type == "companion_reminder",
        OperatingNotification.status == "open",
        OperatingNotification.created_at >= scope.not_before,
        waiting_device,
        JobRun.tenant_id == scope.tenant_id,
        JobRun.owner_type == "user", JobRun.owner_id == scope.owner_user_id,
        JobRun.queue_name == "executive-companion-v1",
        JobRun.handler_key == "companion.reminder", JobRun.status == "completed",
    ).order_by(OperatingNotification.notification_metadata["companion_fallback_checked_at"].as_string().asc().nulls_first(),
               OperatingNotification.created_at).limit(limit)
      .with_for_update(of=OperatingNotification, skip_locked=True)).all()
    changed = 0
    broker = device_push.get_device_presence_broker()
    for notification in notifications:
        # Rotate refused/deferred items too, so a bounded batch cannot starve newer work.
        notification.notification_metadata = {**(notification.notification_metadata or {}),
            "companion_fallback_checked_at": current.isoformat()}
        job = db.get(JobRun, notification.source_id)
        if job is None or not _authorized(db, job, scope):
            continue
        if _utc(notification.created_at) > current - timedelta(seconds=config.fcm_fallback_after_seconds):
            continue
        devices = db.scalars(select(ExecutiveDevice).where(
            ExecutiveDevice.tenant_id == scope.tenant_id,
            ExecutiveDevice.owner_user_id == scope.owner_user_id,
            ExecutiveDevice.platform == "android", ExecutiveDevice.status == "trusted",
            ExecutiveDevice.revoked_at.is_(None))).all()
        for device in devices:
            if device_push.active_device_push_token(device, settings=config) is None:
                continue
            delivery = ensure_delivery(db, notification=notification, channel="device", stage=0,
                status="pending", device_id=device.id,
                metadata={"reason": "companion_scoped_fallback", "transport": "pending"})
            if delivery.status != "pending" or (delivery.delivery_metadata or {}).get("fcm_sent_at"):
                continue
            if delivery.last_attempt_at and _utc(delivery.last_attempt_at) > current - timedelta(seconds=15):
                continue
            try:
                presence = broker.snapshot(tenant_id=scope.tenant_id, device_id=device.id)
                online = presence.connection_state == "online" and presence.active_sessions > 0
            except Exception:
                online = False
            if online and (delivery.last_attempt_at is None or
                _utc(delivery.last_attempt_at) > current - timedelta(seconds=config.fcm_fallback_after_seconds)):
                continue
            if device_push.send_fcm_delivery(db, device=device, delivery=delivery,
                                             notification=notification, settings=config):
                changed += 1
            else:
                # Keep pending for retry, without a tight failed-provider request loop.
                delivery.last_attempt_at = current
        db.flush()
    db.commit()
    return changed
