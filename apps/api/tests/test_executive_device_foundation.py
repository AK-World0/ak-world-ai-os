from __future__ import annotations

from app.core.database import SessionLocal
from app.models import DeviceCredential, DevicePairingSession
from app.services.device_security import hash_secret


def _create_pairing(client, auth_headers, capabilities=None):
    return client.post(
        "/api/v1/workspaces/ak-world/devices/pairings",
        headers=auth_headers,
        json={
            "display_name": "Owner Windows PC",
            "platform": "windows",
            "device_type": "desktop",
            "requested_capabilities": capabilities or ["device.apps.launch", "device.files.read"],
        },
    )


def test_owner_can_create_and_claim_one_time_pairing(client, auth_headers):
    created = _create_pairing(client, auth_headers)
    assert created.status_code == 201, created.text
    payload = created.json()
    raw_token = payload["pairing_token"]
    assert raw_token.startswith("pair_")

    with SessionLocal() as db:
        row = db.query(DevicePairingSession).filter(DevicePairingSession.id == payload["id"]).one()
        assert row.token_hash == hash_secret(raw_token)
        assert raw_token not in row.token_hash

    claimed = client.post(
        "/api/v1/device-pairing/claim",
        json={
            "pairing_token": raw_token,
            "device_key": "win-owner-001",
            "public_key": "test-public-key",
            "client_version": "0.1.0",
            "os_version": "Windows Test",
            "metadata": {"channel": "test"},
        },
    )
    assert claimed.status_code == 200, claimed.text
    result = claimed.json()
    assert result["status"] == "trusted"
    assert result["device_secret"].startswith("dvc_")

    with SessionLocal() as db:
        cred = db.query(DeviceCredential).filter(DeviceCredential.device_id == result["device_id"]).one()
        assert cred.secret_hash == hash_secret(result["device_secret"])
        assert result["device_secret"] not in cred.secret_hash

    replay = client.post(
        "/api/v1/device-pairing/claim",
        json={"pairing_token": raw_token, "device_key": "win-owner-002"},
    )
    assert replay.status_code == 404


def test_device_inventory_and_capabilities_are_tenant_scoped(client, auth_headers):
    created = _create_pairing(client, auth_headers, ["device.apps.launch", "device.files.delete"])
    claimed = client.post(
        "/api/v1/device-pairing/claim",
        json={"pairing_token": created.json()["pairing_token"], "device_key": "win-owner-003"},
    )
    assert claimed.status_code == 200
    device_id = claimed.json()["device_id"]

    devices = client.get("/api/v1/workspaces/ak-world/devices", headers=auth_headers)
    assert devices.status_code == 200
    assert any(item["id"] == device_id for item in devices.json())

    grants = client.get(
        f"/api/v1/workspaces/ak-world/devices/{device_id}/capabilities",
        headers=auth_headers,
    )
    assert grants.status_code == 200
    by_code = {item["capability"]: item for item in grants.json()}
    assert by_code["device.apps.launch"]["approval_required"] is False
    assert by_code["device.files.delete"]["approval_required"] is True


def test_critical_capability_cannot_disable_required_approval(client, auth_headers):
    created = _create_pairing(client, auth_headers)
    claimed = client.post(
        "/api/v1/device-pairing/claim",
        json={"pairing_token": created.json()["pairing_token"], "device_key": "win-owner-004"},
    )
    device_id = claimed.json()["device_id"]

    updated = client.put(
        f"/api/v1/workspaces/ak-world/devices/{device_id}/capabilities/device.commands.execute",
        headers=auth_headers,
        json={
            "capability": "device.commands.execute",
            "allowed": True,
            "approval_required": False,
            "metadata": {},
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["approval_required"] is True


def test_credential_rotation_and_device_revocation(client, auth_headers):
    created = _create_pairing(client, auth_headers)
    claimed = client.post(
        "/api/v1/device-pairing/claim",
        json={"pairing_token": created.json()["pairing_token"], "device_key": "win-owner-005"},
    )
    device_id = claimed.json()["device_id"]
    original_secret = claimed.json()["device_secret"]

    rotated = client.post(
        f"/api/v1/workspaces/ak-world/devices/{device_id}/credentials/rotate",
        headers=auth_headers,
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["device_secret"] != original_secret

    revoked = client.post(
        f"/api/v1/workspaces/ak-world/devices/{device_id}/revoke",
        headers=auth_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    assert revoked.json()["connection_state"] == "offline"

    with SessionLocal() as db:
        active = db.query(DeviceCredential).filter(
            DeviceCredential.device_id == device_id,
            DeviceCredential.status == "active",
        ).count()
        assert active == 0


def test_owner_receives_device_permissions_after_bootstrap(client, auth_headers):
    me = client.get("/api/v1/auth/me", headers=auth_headers)
    assert me.status_code == 200
    permissions = set(me.json()["workspaces"][0]["permissions"])
    assert {
        "devices.view",
        "devices.pair",
        "devices.manage",
        "devices.capabilities.manage",
    }.issubset(permissions)
