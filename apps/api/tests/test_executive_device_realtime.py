from __future__ import annotations

import json
import time

import fakeredis
import pytest
from starlette.websockets import WebSocketDisconnect

from app.api.routes import device_realtime as realtime_routes
from app.services.device_realtime import DevicePresenceBroker


@pytest.fixture
def presence_broker(monkeypatch) -> DevicePresenceBroker:
    client = fakeredis.FakeRedis(decode_responses=True)
    broker = DevicePresenceBroker(
        "redis://unused",
        prefix="step4-test",
        stale_seconds=60,
        client=client,
    )
    monkeypatch.setattr(realtime_routes, "get_device_presence_broker", lambda: broker)
    return broker


def _wait_for_connection_state(
    client,
    auth_headers,
    device_id: str,
    expected_state: str,
    *,
    timeout_seconds: float = 2.0,
):
    deadline = time.monotonic() + timeout_seconds
    response = None
    while time.monotonic() < deadline:
        response = client.get(
            f"/api/v1/workspaces/ak-world/devices/{device_id}/presence",
            headers=auth_headers,
        )
        assert response.status_code == 200, response.text
        if response.json()["connection_state"] == expected_state:
            return response
        time.sleep(0.05)

    assert response is not None
    assert response.json()["connection_state"] == expected_state
    return response

def _pair_and_claim(client, auth_headers, *, device_key: str = "win-step4-owner-001") -> dict[str, str]:
    pairing = client.post(
        "/api/v1/workspaces/ak-world/devices/pairings",
        headers=auth_headers,
        json={
            "display_name": "Owner Windows",
            "platform": "windows",
            "device_type": "desktop",
            "requested_capabilities": ["device.apps.launch"],
        },
    )
    assert pairing.status_code == 201, pairing.text
    claim = client.post(
        "/api/v1/device-pairing/claim",
        json={
            "pairing_token": pairing.json()["pairing_token"],
            "device_key": device_key,
            "client_version": "0.1.0",
        },
    )
    assert claim.status_code == 200, claim.text
    return claim.json()


def test_device_websocket_heartbeat_presence_and_disconnect(
    client,
    auth_headers,
    presence_broker,
):
    claimed = _pair_and_claim(client, auth_headers)

    with client.websocket_connect(
        "/api/v1/device-realtime/connect",
        headers={"X-AK-Device-Secret": claimed["device_secret"]},
    ) as websocket:
        ready = websocket.receive_json()
        assert ready["type"] == "presence.ready"
        assert ready["device_id"] == claimed["device_id"]
        assert ready["connection_state"] == "online"

        websocket.send_json({"type": "heartbeat", "presence_state": "working"})
        ack = websocket.receive_json()
        assert ack["type"] == "heartbeat.ack"
        assert ack["presence_state"] == "working"
        assert ack["active_sessions"] == 1

        presence = client.get(
            f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/presence",
            headers=auth_headers,
        )
        assert presence.status_code == 200, presence.text
        assert presence.json()["connection_state"] == "online"
        assert presence.json()["presence_state"] == "working"
        assert presence.json()["active_sessions"] == 1

        websocket.send_json({"type": "disconnect"})
        goodbye = websocket.receive_json()
        assert goodbye["type"] == "presence.goodbye"
        assert goodbye["device_id"] == claimed["device_id"]

    presence = _wait_for_connection_state(
        client,
        auth_headers,
        claimed["device_id"],
        "offline",
    )
    assert presence.json()["active_sessions"] == 0


def test_device_websocket_rejects_invalid_secret(client, presence_broker):
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            "/api/v1/device-realtime/connect",
            headers={"X-AK-Device-Secret": "dvc_invalid-invalid-invalid-invalid"},
        ):
            pass
    assert exc_info.value.code == 4401


def test_rotated_device_secret_revokes_existing_realtime_session(
    client,
    auth_headers,
    presence_broker,
):
    claimed = _pair_and_claim(client, auth_headers, device_key="win-step4-owner-002")

    with client.websocket_connect(
        "/api/v1/device-realtime/connect",
        headers={"X-AK-Device-Secret": claimed["device_secret"]},
    ) as websocket:
        assert websocket.receive_json()["type"] == "presence.ready"

        rotated = client.post(
            f"/api/v1/workspaces/ak-world/devices/{claimed['device_id']}/credentials/rotate",
            headers=auth_headers,
        )
        assert rotated.status_code == 200, rotated.text

        websocket.send_json({"type": "heartbeat", "presence_state": "idle"})
        with pytest.raises(WebSocketDisconnect) as exc_info:
            websocket.receive_json()
        assert exc_info.value.code == 4401


def test_presence_pubsub_foundation_delivers_structured_event(presence_broker):
    tenant_id = "tenant-test"
    device_id = "device-test"
    pubsub = presence_broker.open_pubsub()
    channel = presence_broker.event_channel(tenant_id, device_id)
    pubsub.subscribe(channel)

    presence_broker.publish_event(
        tenant_id=tenant_id,
        device_id=device_id,
        event_type="device.event.test",
        payload={"value": 7},
    )

    received = None
    for _ in range(20):
        item = pubsub.get_message(ignore_subscribe_messages=True, timeout=0.1)
        if item and item.get("type") == "message":
            received = json.loads(item["data"])
            break

    pubsub.close()
    assert received is not None
    assert received["type"] == "device.event.test"
    assert received["tenant_id"] == tenant_id
    assert received["device_id"] == device_id
    assert received["payload"] == {"value": 7}
