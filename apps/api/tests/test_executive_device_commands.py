from __future__ import annotations

import fakeredis
import pytest
from sqlalchemy import select

from app.api.routes import device_realtime as realtime_routes
from app.models import AuditEvent, DeviceCommand
from app.services import device_commands as command_service
from app.services.device_realtime import DevicePresenceBroker


@pytest.fixture
def command_broker(monkeypatch) -> DevicePresenceBroker:
    client = fakeredis.FakeRedis(decode_responses=True)
    broker = DevicePresenceBroker(
        "redis://unused",
        prefix="step5-test",
        stale_seconds=60,
        client=client,
    )
    monkeypatch.setattr(realtime_routes, "get_device_presence_broker", lambda: broker)
    monkeypatch.setattr(command_service, "get_device_presence_broker", lambda: broker)
    return broker


def _pair_and_claim(
    client,
    auth_headers,
    *,
    device_key: str,
    capabilities: list[str],
) -> dict[str, str]:
    pairing = client.post(
        "/api/v1/workspaces/ak-world/devices/pairings",
        headers=auth_headers,
        json={
            "display_name": "Step 5 Test Device",
            "platform": "windows",
            "device_type": "desktop",
            "requested_capabilities": capabilities,
        },
    )
    assert pairing.status_code == 201, pairing.text
    claim = client.post(
        "/api/v1/device-pairing/claim",
        json={
            "pairing_token": pairing.json()["pairing_token"],
            "device_key": device_key,
            "client_version": "0.2.0",
        },
    )
    assert claim.status_code == 200, claim.text
    return claim.json()


def test_low_risk_command_is_queued_and_idempotent(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-idempotent",
        capabilities=["device.apps.launch"],
    )

    request = {
        "action_type": "app.launch",
        "idempotency_key": "idem-step5-app-launch-001",
        "timeout_seconds": 120,
        "payload": {"app_id": "notepad"},
    }
    created = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json=request,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "queued"
    assert body["approval_required"] is False
    assert body["capability"] == "device.apps.launch"

    duplicate = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json=request,
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["id"] == body["id"]

    conflict_request = {
        **request,
        "payload": {"app_id": "calculator"},
    }
    conflict = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json=conflict_request,
    )
    assert conflict.status_code == 409


def test_critical_command_requires_approval_then_dispatches_over_realtime(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-critical",
        capabilities=["device.commands.execute"],
    )

    created = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "command.execute",
            "idempotency_key": "idem-step5-critical-001",
            "timeout_seconds": 180,
            "payload": {"command": "echo step5-safe-test"},
        },
    )
    assert created.status_code == 201, created.text
    command = created.json()
    assert command["status"] == "waiting_approval"
    assert command["approval_required"] is True
    assert command["approval_request_id"]

    approved = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{command['approval_request_id']}/decision",
        headers=auth_headers,
        json={"decision": "approved", "note": "Owner approved controlled test command."},
    )
    assert approved.status_code == 200, approved.text

    read_after_approval = client.get(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands/{command['id']}",
        headers=auth_headers,
    )
    assert read_after_approval.status_code == 200
    assert read_after_approval.json()["status"] == "queued"

    with client.websocket_connect(
        "/api/v1/device-realtime/connect",
        headers={"X-AK-Device-Secret": claimed["device_secret"]},
    ) as websocket:
        ready = websocket.receive_json()
        assert ready["type"] == "presence.ready"

        delivered = websocket.receive_json()
        assert delivered["type"] == "device.command"
        assert delivered["payload"]["command_id"] == command["id"]
        assert delivered["payload"]["action_type"] == "command.execute"
        assert delivered["payload"]["capability"] == "device.commands.execute"

        websocket.send_json(
            {
                "type": "command.ack",
                "command_id": command["id"],
                "accepted": True,
            }
        )
        ack = websocket.receive_json()
        assert ack["type"] == "command.state"
        assert ack["command_id"] == command["id"]
        assert ack["status"] == "acknowledged"
        assert ack["execute"] is True

        websocket.send_json(
            {
                "type": "command.result",
                "command_id": command["id"],
                "outcome": "success",
                "result": {"exit_code": 0},
                "verification": {
                    "verified": True,
                    "method": "test-runtime",
                },
            }
        )
        result_ack = websocket.receive_json()
        assert result_ack["type"] == "command.state"
        assert result_ack["status"] == "completed"

        websocket.send_json({"type": "disconnect"})
        assert websocket.receive_json()["type"] == "presence.goodbye"

    final = client.get(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands/{command['id']}",
        headers=auth_headers,
    )
    assert final.status_code == 200
    assert final.json()["status"] == "completed"
    assert final.json()["verification"]["verified"] is True


def test_success_without_verification_becomes_verification_failed(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-verify",
        capabilities=["device.apps.launch"],
    )

    with client.websocket_connect(
        "/api/v1/device-realtime/connect",
        headers={"X-AK-Device-Secret": claimed["device_secret"]},
    ) as websocket:
        assert websocket.receive_json()["type"] == "presence.ready"

        created = client.post(
            f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
            headers=auth_headers,
            json={
                "action_type": "app.launch",
                "idempotency_key": "idem-step5-verify-001",
                "payload": {"app_id": "notepad"},
            },
        )
        assert created.status_code == 201, created.text
        command = created.json()
        assert command["status"] == "dispatched"

        delivered = websocket.receive_json()
        assert delivered["type"] == "device.command"
        assert delivered["payload"]["command_id"] == command["id"]

        websocket.send_json(
            {
                "type": "command.ack",
                "command_id": command["id"],
                "accepted": True,
            }
        )
        lease = websocket.receive_json()
        assert lease["type"] == "command.state"
        assert lease["status"] == "acknowledged"
        assert lease["execute"] is True

        websocket.send_json(
            {
                "type": "command.result",
                "command_id": command["id"],
                "outcome": "success",
                "result": {"launched": True},
                "verification": {"verified": False},
            }
        )
        response = websocket.receive_json()
        assert response["type"] == "command.state"
        assert response["status"] == "verification_failed"

        websocket.send_json({"type": "disconnect"})
        assert websocket.receive_json()["type"] == "presence.goodbye"


def test_command_creation_enforces_capability_and_sensitive_payload_policy(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-policy",
        capabilities=["device.apps.launch"],
    )

    denied = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "file.delete",
            "idempotency_key": "idem-step5-policy-001",
            "payload": {"path": "C:/tmp/example.txt"},
        },
    )
    assert denied.status_code == 403

    secret_payload = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "app.launch",
            "idempotency_key": "idem-step5-policy-002",
            "payload": {"app_id": "browser", "password": "must-not-persist"},
        },
    )
    assert secret_payload.status_code == 422

    unsupported = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "external.email.send",
            "idempotency_key": "idem-step5-policy-003",
            "payload": {"to": "nobody@example.com"},
        },
    )
    assert unsupported.status_code == 422


def test_queued_command_can_cancel_and_audit(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-cancel",
        capabilities=["device.apps.launch"],
    )

    created = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "app.launch",
            "idempotency_key": "idem-step5-cancel-001",
            "payload": {"app_id": "notepad"},
        },
    )
    assert created.status_code == 201
    command_id = created.json()["id"]

    cancelled = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands/{command_id}/cancel",
        headers=auth_headers,
        json={"note": "Owner changed plan before dispatch."},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"

    from app.core.database import SessionLocal

    with SessionLocal() as db:
        row = db.scalar(select(DeviceCommand).where(DeviceCommand.id == command_id))
        assert row is not None
        audit = db.scalar(
            select(AuditEvent).where(
                AuditEvent.resource_type == "device_command",
                AuditEvent.resource_id == command_id,
                AuditEvent.action == "device.command.cancelled",
            )
        )
        assert audit is not None

def test_command_execution_lease_allows_only_one_realtime_session(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-lease",
        capabilities=["device.apps.launch"],
    )

    created = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "app.launch",
            "idempotency_key": "idem-step5-lease-001",
            "payload": {"app_id": "notepad"},
        },
    )
    assert created.status_code == 201
    command_id = created.json()["id"]

    from app.core.database import SessionLocal

    with SessionLocal() as db:
        item = db.scalar(select(DeviceCommand).where(DeviceCommand.id == command_id))
        assert item is not None
        item.status = "dispatched"
        db.commit()

    with SessionLocal() as db:
        item, granted = command_service.acknowledge_device_command(
            db,
            tenant_id=claimed["tenant_id"],
            device_id=claimed["device_id"],
            command_id=command_id,
            session_id="session-primary",
            accepted=True,
        )
        db.commit()
        assert item.status == "acknowledged"
        assert granted is True
        assert item.execution_session_id == "session-primary"

    with SessionLocal() as db:
        item, granted = command_service.acknowledge_device_command(
            db,
            tenant_id=claimed["tenant_id"],
            device_id=claimed["device_id"],
            command_id=command_id,
            session_id="session-secondary",
            accepted=True,
        )
        assert item.status == "acknowledged"
        assert granted is False

        with pytest.raises(ValueError, match="execution lease"):
            command_service.record_device_command_result(
                db,
                tenant_id=claimed["tenant_id"],
                device_id=claimed["device_id"],
                command_id=command_id,
                session_id="session-secondary",
                outcome="success",
                result={"launched": True},
                verification={"verified": True},
            )

def test_device_command_approval_requires_command_management_permission(
    client,
    auth_headers,
    command_broker,
):
    claimed = _pair_and_claim(
        client,
        auth_headers,
        device_key="win-step5-approval-rbac",
        capabilities=["device.commands.execute"],
    )

    created = client.post(
        f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/commands",
        headers=auth_headers,
        json={
            "action_type": "command.execute",
            "idempotency_key": "idem-step5-approval-rbac-001",
            "payload": {"command": "echo approval-rbac-test"},
        },
    )
    assert created.status_code == 201
    approval_id = created.json()["approval_request_id"]
    assert approval_id

    from app.core.database import SessionLocal
    from app.core.security import hash_password
    from app.models import Membership, Role, Tenant, User

    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        assert tenant is not None
        manager_role = db.scalar(
            select(Role).where(
                Role.tenant_id == tenant.id,
                Role.code == "manager",
            )
        )
        assert manager_role is not None
        manager = User(
            email="step5-manager@example.com",
            full_name="Step 5 Manager",
            password_hash=hash_password("Strong-Manager-Password-123!"),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(manager)
        db.flush()
        db.add(
            Membership(
                tenant_id=tenant.id,
                user_id=manager.id,
                role_id=manager_role.id,
                status="active",
            )
        )
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "step5-manager@example.com",
            "password": "Strong-Manager-Password-123!",
        },
    )
    assert login.status_code == 200
    manager_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    decision = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{approval_id}/decision",
        headers=manager_headers,
        json={"decision": "approved", "note": "Manager should not authorize device command."},
    )
    assert decision.status_code == 403

