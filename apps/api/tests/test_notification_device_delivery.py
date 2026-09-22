import json
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AuditEvent, Membership, Role, Tenant, User
from app.models.devices import ExecutiveDevice
from app.models.notifications import NotificationDelivery
from app.services.notification_device_delivery import (
    acknowledge_notification_delivery,
    dispatch_pending_notification_deliveries,
)
from app.services.notifications import create_notification, transition_notification


class FakeRedis:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def publish(self, channel: str, payload: str) -> int:
        self.events.append((channel, payload))
        return 1


class FakeBroker:
    def __init__(self, *, online: bool = True) -> None:
        self.client = FakeRedis()
        self.online = online

    def event_channel(self, tenant_id: str, device_id: str) -> str:
        return f"test:device-events:{tenant_id}:{device_id}"

    def snapshot(self, *, tenant_id: str, device_id: str):
        del tenant_id, device_id
        return SimpleNamespace(
            connection_state="online" if self.online else "offline",
            presence_state="idle",
            active_sessions=1 if self.online else 0,
            last_seen_at=None,
        )


def _owner_context(db):
    tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
    assert tenant is not None
    membership = db.scalar(
        select(Membership)
        .join(Role, Membership.role_id == Role.id)
        .where(
            Membership.tenant_id == tenant.id,
            Role.code == "owner",
            Membership.status == "active",
        )
    )
    assert membership is not None
    user = db.get(User, membership.user_id)
    assert user is not None
    return tenant, user


def test_device_notification_fanout_dispatch_ack_and_terminal_cleanup():
    broker = FakeBroker(online=True)

    with SessionLocal() as db:
        tenant, user = _owner_context(db)
        device = ExecutiveDevice(
            tenant_id=tenant.id,
            owner_user_id=user.id,
            device_key=f"step8b-{uuid4()}",
            display_name="Step 8B Test Device",
            platform="windows",
            device_type="desktop",
            status="trusted",
            trust_level="paired",
        )
        db.add(device)
        db.flush()

        notification, created = create_notification(
            db,
            tenant_id=tenant.id,
            recipient_user_id=user.id,
            category="executive",
            priority="P1",
            title="Visible delivery contract test",
            message="This governed test alert must become a durable device delivery.",
            source_type="test",
            dedupe_key=f"step8b-{uuid4()}",
            actor_user_id=user.id,
        )
        assert created is True
        db.commit()

        changed = dispatch_pending_notification_deliveries(
            db,
            tenant_id=tenant.id,
            device_id=device.id,
            broker=broker,
        )
        assert changed >= 2
        db.commit()

        deliveries = db.scalars(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_id == notification.id
            )
        ).all()
        generic = next(item for item in deliveries if item.device_id is None and item.channel == "device")
        concrete = next(item for item in deliveries if item.device_id == device.id)

        assert generic.status == "fanout"
        assert concrete.status == "pending"
        assert concrete.attempt_count == 1
        assert concrete.last_attempt_at is not None
        assert len(broker.client.events) == 1

        event = json.loads(broker.client.events[0][1])
        assert event["type"] == "notification.deliver"
        assert event["payload"]["delivery_id"] == concrete.id
        assert event["payload"]["notification_id"] == notification.id
        assert event["payload"]["priority"] == "P1"
        assert event["payload"]["ack_required"] is True
        assert event["payload"]["protocol_version"] == 1

        unchanged = dispatch_pending_notification_deliveries(
            db,
            tenant_id=tenant.id,
            device_id=device.id,
            broker=broker,
        )
        assert unchanged == 0
        assert len(broker.client.events) == 1

        acknowledged = acknowledge_notification_delivery(
            db,
            tenant_id=tenant.id,
            device_id=device.id,
            delivery_id=concrete.id,
            notification_id=notification.id,
            session_id="step8b-test-session",
            displayed=True,
            note="visible",
        )
        db.commit()
        assert acknowledged.status == "delivered"
        assert acknowledged.delivered_at is not None

        again = acknowledge_notification_delivery(
            db,
            tenant_id=tenant.id,
            device_id=device.id,
            delivery_id=concrete.id,
            notification_id=notification.id,
            session_id="step8b-test-session",
            displayed=True,
        )
        assert again.status == "delivered"

        db.refresh(notification)
        transition_notification(
            db,
            item=notification,
            action="acknowledge",
            actor_user_id=user.id,
            note="owner acknowledged",
        )
        db.commit()

        db.refresh(generic)
        db.refresh(concrete)
        assert generic.status == "cancelled"
        assert concrete.status == "delivered"

        actions = set(
            db.scalars(
                select(AuditEvent.action).where(AuditEvent.resource_id == notification.id)
            ).all()
        )
        assert "notification.delivery.dispatched" in actions
        assert "notification.delivery.acknowledged" in actions
