from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import ApprovalRequest, DeviceCapabilityGrant, DeviceCommand


def test_gui_requires_scoped_grants_human_approval_and_revalidates_every_lease(client, auth_headers):
    paired = client.post("/api/v1/workspaces/ak-world/devices/pairings", headers=auth_headers, json={
        "display_name": "GUI contract desktop", "platform": "windows", "device_type": "desktop",
        "requested_capabilities": ["device.commands.execute", "device.screen.read", "device.keyboard.control"],
    })
    assert paired.status_code == 201, paired.text
    claimed = client.post("/api/v1/device-pairing/claim", json={
        "pairing_token": paired.json()["pairing_token"], "device_key": "gui-contract-owner-desktop",
    }).json()
    headers = {"X-AK-Device-Secret": claimed["device_secret"]}
    plan = {"steps": [{"app": "notepad", "pid": 123, "process_start_ms": 1800000000000, "window_title": "Untitled - Notepad", "operation": "set_value",
                       "control_type": "Edit", "text": "explicit owner note"}],
            "idempotency_key": "gui_contract_request_01"}
    path = "/api/v1/device-voice/gui/workflows"
    assert client.post(path, json=plan).status_code == 401
    invalid = client.post(path, headers=headers, json={**plan, "steps": [{**plan["steps"][0], "app": "browser"}]})
    assert invalid.status_code == 422, invalid.text
    created = client.post(path, headers=headers, json=plan)
    assert created.status_code == 200, created.text
    command = created.json()
    assert command["status"] == "waiting_approval"
    assert command["approval_required"] is True
    assert command["capability"] == "device.commands.execute"
    duplicate = client.post(path, headers=headers, json=plan)
    assert duplicate.json()["id"] == command["id"]
    with SessionLocal() as db:
        approval = db.get(ApprovalRequest, command["approval_request_id"])
        assert approval.evidence["gui_plan"] == {"steps": plan["steps"]}
    lease = f"/api/v1/device-voice/gui/{command['id']}/lease"
    assert client.post(lease, headers=headers, json={"session_id": "current-session"}).json()["allowed"] is False
    # Exercise current acknowledged lease without changing external OS state.
    with SessionLocal() as db:
        item = db.get(DeviceCommand, command["id"])
        item.status = "acknowledged"
        item.execution_session_id = "current-session"
        approval = db.get(ApprovalRequest, item.approval_request_id)
        approval.status = "approved"
        db.commit()
    assert client.post(lease, headers=headers, json={"session_id": "other-session"}).json()["allowed"] is False
    assert client.post(lease, headers=headers, json={"session_id": "current-session"}).json()["allowed"] is True
    with SessionLocal() as db:
        grant = db.scalar(select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.device_id == claimed["device_id"],
            DeviceCapabilityGrant.capability == "device.keyboard.control",
        ))
        grant.allowed = False
        db.commit()
    assert client.post(lease, headers=headers, json={"session_id": "current-session"}).json()["allowed"] is False
    assert client.post(path, headers=headers, json={**plan, "idempotency_key": "gui_contract_request_02"}).status_code == 403
    history = client.get(path, headers=headers).json()
    assert history["commands"][0]["id"] == command["id"]
    assert history["commands"][0]["verification"] == {}


def test_streaming_route_rejects_missing_or_wrong_credential(client):
    for headers in [{}, {"X-AK-Device-Secret": "invalid-device-secret"}]:
        assert client.get("/api/v1/device-voice/capabilities", headers=headers).status_code == 401
        from starlette.websockets import WebSocketDisconnect
        import pytest
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/v1/device-voice/stream", headers=headers):
                pass


def test_streaming_rejects_inactive_owner_without_starting_provider(client, auth_headers, monkeypatch):
    from app.models import ExecutiveDevice, User
    from starlette.websockets import WebSocketDisconnect
    import pytest

    created = client.post("/api/v1/workspaces/ak-world/devices/pairings", headers=auth_headers, json={
        "display_name": "Speech ownership guard", "platform": "windows", "device_type": "desktop",
        "requested_capabilities": ["device.microphone.use"],
    })
    assert created.status_code == 201, created.text
    claimed = client.post("/api/v1/device-pairing/claim", json={
        "pairing_token": created.json()["pairing_token"], "device_key": "speech-owner-revocation-test",
    }).json()
    headers = {"X-AK-Device-Secret": claimed["device_secret"]}
    with SessionLocal() as db:
        device = db.get(ExecutiveDevice, claimed["device_id"])
        owner_id = device.owner_user_id
        user = db.get(User, owner_id)
        user.is_active = False
        db.commit()
    monkeypatch.setenv("SPEECH_STREAMING_ENABLED", "true")
    try:
        for path in ["/api/v1/device-voice/stream", "/api/v1/device-voice/synthesize/stream"]:
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(path, headers=headers):
                    pass
    finally:
        with SessionLocal() as db:
            db.get(User, owner_id).is_active = True
            db.commit()
