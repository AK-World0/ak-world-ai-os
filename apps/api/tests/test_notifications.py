from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AuditEvent, User
from app.models.notifications import NotificationDelivery, OperatingNotification
from app.services.notifications import (
    process_due_notifications,
    transition_notification,
)


def test_notification_api_lifecycle_and_dedupe(client, auth_headers):
    payload = {
        "category": "executive",
        "priority": "P1",
        "title": "Owner attention required",
        "message": "A governed internal test alert needs acknowledgement.",
        "source_type": "test",
        "source_id": "step8a-test",
        "correlation_key": "step8a-correlation",
        "dedupe_key": "step8a-dedupe",
        "metadata": {"external_actions": False},
    }
    created = client.post(
        "/api/v1/workspaces/ak-world/notifications",
        headers=auth_headers,
        json=payload,
    )
    assert created.status_code == 201, created.text
    first = created.json()
    assert first["status"] == "open"
    assert first["priority"] == "P1"
    assert first["next_escalation_at"] is not None

    duplicate = client.post(
        "/api/v1/workspaces/ak-world/notifications",
        headers=auth_headers,
        json=payload,
    )
    assert duplicate.status_code == 201, duplicate.text
    assert duplicate.json()["id"] == first["id"]

    summary = client.get(
        "/api/v1/workspaces/ak-world/notifications/summary",
        headers=auth_headers,
    )
    assert summary.status_code == 200, summary.text
    assert summary.json()["p1_open_count"] == 1
    assert summary.json()["pending_device_deliveries"] == 1

    ack = client.post(
        f"/api/v1/workspaces/ak-world/notifications/{first['id']}/transition",
        headers=auth_headers,
        json={"action": "acknowledge", "note": "Owner saw the alert."},
    )
    assert ack.status_code == 200, ack.text
    assert ack.json()["status"] == "acknowledged"
    assert ack.json()["acknowledged_at"] is not None
    assert ack.json()["next_escalation_at"] is None

    with SessionLocal() as db:
        pending = db.scalars(
            select(NotificationDelivery).where(
                NotificationDelivery.notification_id == first["id"],
                NotificationDelivery.status == "pending",
            )
        ).all()
        assert pending == []
        actions = set(
            db.scalars(
                select(AuditEvent.action).where(
                    AuditEvent.resource_id == first["id"]
                )
            ).all()
        )
        assert "notification.created" in actions
        assert "notification.deduplicated" in actions
        assert "notification.acknowledge" in actions


def test_worker_escalates_due_notification_and_ack_stops_future_stages(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/notifications",
        headers=auth_headers,
        json={
            "category": "operations",
            "priority": "P1",
            "title": "Escalation worker test",
            "message": "This alert is forced due in the test database.",
            "source_type": "test",
            "dedupe_key": "step8a-worker",
        },
    )
    assert created.status_code == 201, created.text
    notification_id = created.json()["id"]

    with SessionLocal() as db:
        item = db.get(OperatingNotification, notification_id)
        assert item is not None
        item.next_escalation_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

        processed = process_due_notifications(db, now=datetime.now(UTC))
        assert processed == 1

        db.refresh(item)
        assert item.escalation_stage == 1

        transition_notification(
            db,
            item=item,
            action="acknowledge",
            actor_user_id=item.recipient_user_id,
            note="test ack",
        )
        db.commit()
        stage = item.escalation_stage

        processed_after_ack = process_due_notifications(
            db,
            now=datetime.now(UTC) + timedelta(days=2),
        )
        assert processed_after_ack == 0
        db.refresh(item)
        assert item.escalation_stage == stage


def test_secret_like_notification_content_is_rejected(client, auth_headers):
    response = client.post(
        "/api/v1/workspaces/ak-world/notifications",
        headers=auth_headers,
        json={
            "priority": "P2",
            "title": "Unsafe alert",
            "message": "Device credential dvc_not_allowed",
            "source_type": "test",
        },
    )
    assert response.status_code == 400
