from datetime import UTC, datetime, timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import JobRun, Membership, OperatingNotification, Tenant, User, WorkTask
from app.models.devices import ExecutiveDevice
from app.models.notifications import NotificationDelivery
from app.services import device_push
from app.services.companion_delivery import DeliveryScope, process_companion_fallbacks
from app.services.notifications import create_notification

@pytest.fixture
def context(tmp_path, monkeypatch):
    secret = tmp_path / "fixture-hmac"
    secret.write_bytes(b"fixture-only-not-production-secret"*2)
    settings = SimpleNamespace(fcm_relay_enabled=True, fcm_relay_url="https://fixture.invalid",
        fcm_relay_hmac_file=str(secret), fcm_fallback_after_seconds=30, fcm_relay_timeout_seconds=2)
    sends = []
    def post(url, **kwargs):
        sends.append(json.loads(kwargs["content"]))
        return SimpleNamespace(status_code=200, json=lambda: {"message_name": "fixture/send"})
    monkeypatch.setattr(device_push.httpx, "post", post)
    broker = SimpleNamespace(snapshot=lambda **kwargs: SimpleNamespace(connection_state="offline", active_sessions=0))
    monkeypatch.setattr(device_push, "get_device_presence_broker", lambda: broker)
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug=="ak-world"))
        owner = db.scalar(select(User).where(User.email=="owner@example.com"))
        device = ExecutiveDevice(tenant_id=tenant.id, owner_user_id=owner.id, device_key=uuid4().hex,
            display_name="Fixture phone", platform="android", device_type="mobile", status="trusted", trust_level="paired")
        db.add(device)
        db.flush()
        device_push.register_device_push_token(db, device=device,
            token="fixture-fcm-token-abcdefghijklmnopqrstuvwxyz", app_version="fixture", settings=settings)
        db.commit()
        yield db, tenant, owner, device, settings, sends, broker

def reminder(db, tenant, owner, device, *, minutes_ago=2, source="companion_reminder", queue="executive-companion-v1"):
    task = WorkTask(tenant_id=tenant.id, title="Fixture task", assignee_type="user",
        assignee_id=owner.id, labels=["companion-reminder"], task_metadata={"source": "companion-reminder"})
    db.add(task)
    db.flush()
    job = JobRun(tenant_id=tenant.id, job_key="fixture-"+uuid4().hex, name="Fixture reminder",
        queue_name=queue, handler_key="companion.reminder", status="completed", owner_type="user",
        owner_id=owner.id, run_metadata={"source": "executive-companion",
            "requested_by_user_id": owner.id, "requested_from_device": device.id, "task_id": task.id})
    db.add(job)
    db.flush()
    item,_ = create_notification(db, tenant_id=tenant.id, recipient_user_id=owner.id,
        category="companion_reminder", priority="P2", title="Fixture reminder",
        message="Private fixture reminder", source_type=source, source_id=job.id)
    item.created_at = datetime.now(UTC)-timedelta(minutes=minutes_ago)
    db.commit()
    return item

def scope_for(tenant, owner):
    return DeliveryScope(tenant.id, owner.id, datetime.now(UTC)-timedelta(hours=1))

def test_relay_send_is_deduplicated_but_not_a_visible_delivery_receipt(context):
    db, tenant, owner, device, settings, sends, _ = context
    item = reminder(db, tenant, owner, device)
    scope = scope_for(tenant, owner)
    assert process_companion_fallbacks(db, scope, settings=settings)==1
    assert process_companion_fallbacks(db, scope, settings=settings)==0
    assert len(sends)==1
    row = db.scalar(select(NotificationDelivery).where(NotificationDelivery.notification_id==item.id,
        NotificationDelivery.device_id==device.id))
    assert row.status=="pending" and row.delivered_at is None
    assert row.delivery_metadata["fcm_sent_at"]
    assert sends[0]["data"]["notification_id"]==item.id

def test_copied_old_and_noncompanion_and_default_queue_notifications_never_send(context):
    db, tenant, owner, device, settings, sends, _ = context
    reminder(db, tenant, owner, device, minutes_ago=120)
    reminder(db, tenant, owner, device, source="executive")
    reminder(db, tenant, owner, device, queue="default")
    assert process_companion_fallbacks(db, scope_for(tenant, owner), settings=settings)==0
    assert sends==[]

def test_wrong_owner_and_wrong_tenant_are_excluded(context):
    db, tenant, owner, device, settings, sends, _ = context
    reminder(db, tenant, owner, device)
    cutoff = datetime.now(UTC)-timedelta(hours=1)
    assert process_companion_fallbacks(db, DeliveryScope(str(uuid4()), owner.id, cutoff), settings=settings)==0
    assert process_companion_fallbacks(db, DeliveryScope(tenant.id, str(uuid4()), cutoff), settings=settings)==0
    assert sends==[]

@pytest.mark.parametrize("revoke", ["device", "user", "membership", "tenant", "task"])
def test_current_authorization_revocation_prevents_send(context, revoke):
    db, tenant, owner, device, settings, sends, _ = context
    reminder(db, tenant, owner, device)
    if revoke=="device":
        device.revoked_at=datetime.now(UTC)
    elif revoke=="user":
        owner.is_active=False
    elif revoke=="tenant":
        tenant.status="suspended"
    elif revoke=="task":
        job=db.scalar(select(JobRun).where(JobRun.owner_id==owner.id))
        db.get(WorkTask, job.run_metadata["task_id"]).status="done"
    else:
        membership=db.scalar(select(Membership).where(Membership.tenant_id==tenant.id, Membership.user_id==owner.id))
        membership.status="inactive"
    db.commit()
    assert process_companion_fallbacks(db, scope_for(tenant, owner), settings=settings)==0
    assert sends==[]

def test_new_notification_waits_for_realtime_window_and_online_device_is_not_pushed(context):
    db, tenant, owner, device, settings, sends, broker = context
    item=reminder(db, tenant, owner, device, minutes_ago=0)
    scope=scope_for(tenant, owner)
    assert process_companion_fallbacks(db, scope, settings=settings)==0
    item.created_at=datetime.now(UTC)-timedelta(minutes=2)
    db.commit()
    broker.snapshot=lambda **kwargs: SimpleNamespace(connection_state="online", active_sessions=1)
    assert process_companion_fallbacks(db, scope, settings=settings)==0
    assert sends==[]

def test_failed_relay_retains_pending_and_throttles_immediate_retry(context, monkeypatch):
    db, tenant, owner, device, settings, sends, _ = context
    item=reminder(db, tenant, owner, device)
    attempts=[]
    def failed(*args, **kwargs):
        attempts.append(1)
        return SimpleNamespace(status_code=503)
    monkeypatch.setattr(device_push.httpx, "post", failed)
    scope=scope_for(tenant, owner)
    assert process_companion_fallbacks(db, scope, settings=settings)==0
    assert process_companion_fallbacks(db, scope, settings=settings)==0
    assert len(attempts)==1
    row=db.scalar(select(NotificationDelivery).where(NotificationDelivery.notification_id==item.id,
        NotificationDelivery.device_id==device.id))
    assert row.status=="pending" and not (row.delivery_metadata or {}).get("fcm_sent_at")

def test_sent_notifications_do_not_starve_new_items_in_a_bounded_batch(context):
    db, tenant, owner, device, settings, sends, _ = context
    reminder(db, tenant, owner, device)
    reminder(db, tenant, owner, device)
    scope=scope_for(tenant, owner)
    assert process_companion_fallbacks(db, scope, settings=settings, limit=1)==1
    assert process_companion_fallbacks(db, scope, settings=settings, limit=1)==1
    assert len(sends)==2

def test_delivery_requires_explicit_valid_scope_and_disabled_is_noop(context):
    db, tenant, owner, device, settings, sends, _ = context
    reminder(db, tenant, owner, device)
    assert DeliveryScope.from_environment({}) is None
    with pytest.raises((KeyError, ValueError)):
        DeliveryScope.from_environment({"COMPANION_NOTIFICATION_DELIVERY_ENABLED": "1"})
    with pytest.raises(ValueError):
        DeliveryScope(tenant.id, owner.id, datetime.now())
    with pytest.raises(ValueError):
        process_companion_fallbacks(db, scope_for(tenant, owner), settings=settings, limit=26)
    with pytest.raises(ValueError):
        process_companion_fallbacks(db, DeliveryScope(tenant.id, owner.id, datetime.now(UTC)+timedelta(hours=1)), settings=settings)
    settings.fcm_relay_enabled=False
    assert process_companion_fallbacks(db, scope_for(tenant, owner), settings=settings)==0
    assert sends==[]

def test_refused_old_item_does_not_starve_a_new_authorized_reminder(context):
    db, tenant, owner, device, settings, sends, _ = context
    old=reminder(db, tenant, owner, device, minutes_ago=3)
    old_job=db.get(JobRun, old.source_id)
    db.get(WorkTask, old_job.run_metadata["task_id"]).status="done"
    db.commit()
    reminder(db, tenant, owner, device)
    scope=scope_for(tenant, owner)
    assert process_companion_fallbacks(db, scope, settings=settings, limit=1)==0
    assert process_companion_fallbacks(db, scope, settings=settings, limit=1)==1
    assert len(sends)==1
