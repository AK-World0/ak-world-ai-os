from app.api.routes import device_voice


def test_voice_language_contract():
    assert device_voice._speech_code("en") == "en-US"
    assert device_voice._speech_code("hi") == "hi-IN"
    assert device_voice.DEFAULT_PROFILE["voice_gender"] == "female"
    assert device_voice.DEFAULT_PROFILE["use_company_brain"] is True


def test_voice_routes_are_mounted():
    paths = {route.path for route in device_voice.router.routes}
    assert "/device-voice/profile" in paths
    assert "/device-voice/transcribe" in paths
    assert "/device-voice/synthesize" in paths
    assert "/device-voice/turn" in paths
    assert "/device-voice/workforce" in paths
    assert "/device-voice/workforce/jobs" in paths
    assert "/device-voice/remote/windows" in paths
    assert "/device-voice/remote/windows/launch" in paths
    assert "/device-voice/remote/windows/note" in paths
    assert "/device-voice/remote/windows/commands/{command_id}" in paths
    assert "/device-voice/remote/windows/history" in paths
    assert "/device-voice/remote/windows/commands/{command_id}/cancel" in paths



def test_v18_webm_opus_rate_normalization() -> None:
    normalized = device_voice._normalize_stt_payload(
        {
            "audio_base64": "AA==",
            "encoding": "WEBM_OPUS",
            "sample_rate_hertz": 0,
            "language_code": "en-US",
        }
    )
    assert normalized["sample_rate_hertz"] == 48000

    valid = device_voice._normalize_stt_payload(
        {
            "audio_base64": "AA==",
            "encoding": "WEBM_OPUS",
            "sample_rate_hertz": 24000,
            "language_code": "en-US",
        }
    )
    assert valid["sample_rate_hertz"] == 24000


def test_v18_chirp_defaults_and_payload_contract() -> None:
    assert device_voice._default_voice_name("roman_ur", "female") == "ur-IN-Chirp3-HD-Aoede"
    assert device_voice._default_voice_name("roman_ur", "male") == "ur-IN-Chirp3-HD-Achird"

    payload = device_voice._tts_payload(
        text="Assalam o Alaikum Boss",
        language="roman_ur",
        profile={
            "voice_gender": "female",
            "voice_name": "",
            "speaking_rate": 1.0,
        },
    )
    assert payload["voice_name"] == "ur-IN-Chirp3-HD-Aoede"
    assert "speaking_rate" not in payload


def test_v18_legacy_default_voice_migrates_to_chirp() -> None:
    payload = device_voice._tts_payload(
        text="Hello Boss",
        language="en",
        profile={
            "voice_gender": "female",
            "voice_name": "en-US-Wavenet-F",
            "speaking_rate": 1.0,
        },
    )
    assert payload["voice_name"] == "en-US-Chirp3-HD-Aoede"
    assert "speaking_rate" not in payload

def test_companion_internal_job_requires_device_credential(client) -> None:
    payload = {
        "task": "system_snapshot",
        "idempotency_key": "companion_test_credential_001",
    }
    response = client.post("/api/v1/device-voice/workforce/jobs", json=payload)
    assert response.status_code == 401


def test_companion_internal_job_receipt_and_worker_execution(client, auth_headers) -> None:
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.models import JobRun
    from app.services.job_runtime import execute_job_once

    pairing = client.post(
        "/api/v1/workspaces/ak-world/devices/pairings",
        headers=auth_headers,
        json={
            "display_name": "Companion Work Test",
            "platform": "windows",
            "device_type": "desktop",
            "requested_capabilities": ["device.apps.launch"],
        },
    )
    assert pairing.status_code == 201, pairing.text
    claimed = client.post(
        "/api/v1/device-pairing/claim",
        json={"pairing_token": pairing.json()["pairing_token"], "device_key": "test-work-device-01"},
    )
    assert claimed.status_code == 200, claimed.text
    headers = {"X-AK-Device-Secret": claimed.json()["device_secret"]}
    task = {
        "task": "evidence_review",
        "focus": "operations",
        "idempotency_key": "companion_review_001",
    }

    queued = client.post("/api/v1/device-voice/workforce/jobs", headers=headers, json=task)
    assert queued.status_code == 200, queued.text
    job_id = queued.json()["id"]
    assert queued.json()["status"] == "queued"
    assert queued.json()["duplicate"] is False

    duplicate = client.post("/api/v1/device-voice/workforce/jobs", headers=headers, json=task)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["id"] == job_id

    conflict = client.post(
        "/api/v1/device-voice/workforce/jobs",
        headers=headers,
        json={**task, "task": "system_snapshot"},
    )
    assert conflict.status_code == 409

    with SessionLocal() as db:
        job = db.scalar(select(JobRun).where(JobRun.id == job_id))
        assert job.handler_key == "internal.workflow_evidence_review"
        assert job.run_metadata["external_execution"] is False
        outcome = execute_job_once(db, job_id, "companion-test-worker")
        assert outcome.status == "completed", outcome.error_message

    roster = client.get("/api/v1/device-voice/workforce", headers=headers)
    assert roster.status_code == 200, roster.text
    assert roster.json()["source"] == "verified_tenant_database"
    actual = next(item for item in roster.json()["jobs"] if item["id"] == job_id)
    assert actual["status"] == "completed"
    assert actual["progress"] == 100
    assert isinstance(actual["result_summary"]["projects"], int)
    assert actual["result_summary"]["projects"] >= 0
    assert actual["result_summary"]["tasks"] >= 0
    assert "external_execution" not in actual["result_summary"]

    invalid = client.post(
        "/api/v1/device-voice/workforce/jobs",
        headers=headers,
        json={**task, "idempotency_key": "with spaces"},
    )
    assert invalid.status_code == 422


def test_android_owner_remote_windows_launch_guards_and_receipt(client, auth_headers) -> None:
    """Phone can request only an explicitly granted low-risk Windows launch."""
    from app.core.database import SessionLocal
    from app.models import DeviceCapabilityGrant, DeviceCommand, ExecutiveDevice
    from sqlalchemy import select

    def pair(platform: str, key: str) -> dict:
        created = client.post(
            "/api/v1/workspaces/ak-world/devices/pairings",
            headers=auth_headers,
            json={
                "display_name": f"Test {platform}",
                "platform": platform,
                "device_type": "desktop" if platform == "windows" else "mobile",
                "requested_capabilities": ["device.apps.launch"],
            },
        )
        assert created.status_code == 201, created.text
        claimed = client.post(
            "/api/v1/device-pairing/claim",
            json={"pairing_token": created.json()["pairing_token"], "device_key": key},
        )
        assert claimed.status_code == 200, claimed.text
        return claimed.json()

    windows = pair("windows", "companion-remote-windows-01")
    android = pair("android", "companion-remote-android-01")
    phone = {"X-AK-Device-Secret": android["device_secret"]}
    desktop = {"X-AK-Device-Secret": windows["device_secret"]}

    blocked = client.post(
        "/api/v1/device-voice/remote/windows/launch",
        headers=desktop,
        json={
            "target_device_id": windows["device_id"],
            "app": "notepad",
            "idempotency_key": "android_remote_00000001",
        },
    )
    assert blocked.status_code == 403

    devices = client.get("/api/v1/device-voice/remote/windows", headers=phone)
    assert devices.status_code == 200, devices.text
    ids = {entry["id"] for entry in devices.json()["devices"]}
    assert windows["device_id"] in ids

    payload = {
        "target_device_id": windows["device_id"],
        "app": "notepad",
        "idempotency_key": "android_remote_00000001",
    }
    queued = client.post("/api/v1/device-voice/remote/windows/launch", headers=phone, json=payload)
    assert queued.status_code == 200, queued.text
    command_id = queued.json()["command_id"]
    assert queued.json()["status"] in {"queued", "dispatched"}
    with SessionLocal() as db:
        command = db.scalar(select(DeviceCommand).where(DeviceCommand.id == queued.json()["command_id"]))
        assert command is not None
        assert command.action_type == "app.launch"
        assert command.command_payload == {"app": "notepad"}

    duplicate = client.post("/api/v1/device-voice/remote/windows/launch", headers=phone, json=payload)
    assert duplicate.status_code == 200
    assert duplicate.json()["command_id"] == command_id
    assert duplicate.json()["duplicate"] is True

    conflict = client.post(
        "/api/v1/device-voice/remote/windows/launch",
        headers=phone,
        json={**payload, "app": "calculator"},
    )
    assert conflict.status_code == 409

    history = client.get("/api/v1/device-voice/remote/windows/history", headers=phone)
    assert history.status_code == 200, history.text
    assert any(item["command_id"] == command_id for item in history.json()["commands"])
    receipt = client.get(f"/api/v1/device-voice/remote/windows/commands/{command_id}", headers=phone)
    assert receipt.status_code == 200
    assert receipt.json()["verified"] is False

    # A different paired desktop never gains access to the issuing phone's
    # command history or its cancellation endpoint.
    foreign_history = client.get("/api/v1/device-voice/remote/windows/history", headers=desktop)
    assert foreign_history.status_code == 403
    foreign_cancel = client.post(
        f"/api/v1/device-voice/remote/windows/commands/{command_id}/cancel",
        headers=desktop,
    )
    assert foreign_cancel.status_code == 403

    # Cancellation is allowed only before the PC receives the command.
    if queued.json()["status"] == "queued":
        cancelled = client.post(
            f"/api/v1/device-voice/remote/windows/commands/{command_id}/cancel",
            headers=phone,
        )
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "cancelled"
        after_cancel = client.get(
            "/api/v1/device-voice/remote/windows/history", headers=phone
        )
        item = next(
            entry for entry in after_cancel.json()["commands"]
            if entry["command_id"] == command_id
        )
        assert item["can_cancel"] is False
        assert item["verified"] is False
        assert "text" not in item and "command_payload" not in item
    else:
        no_cancel = client.post(
            f"/api/v1/device-voice/remote/windows/commands/{command_id}/cancel",
            headers=phone,
        )
        assert no_cancel.status_code == 409

    unauthorized = client.post(
        "/api/v1/device-voice/remote/windows/launch",
        headers=phone,
        json={**payload, "app": "powershell", "idempotency_key": "android_remote_00000002"},
    )
    assert unauthorized.status_code == 422

    with SessionLocal() as db:
        grant = db.scalar(select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.device_id == windows["device_id"],
            DeviceCapabilityGrant.capability == "device.apps.launch",
        ))
        assert grant is not None
        grant.allowed = False
        db.commit()

    forbidden = client.post(
        "/api/v1/device-voice/remote/windows/launch",
        headers=phone,
        json={**payload, "idempotency_key": "android_remote_00000003"},
    )
    assert forbidden.status_code == 403


def test_text_first_voice_turn_contract() -> None:
    payload = device_voice.VoiceTurnRequest(content="Hello", include_audio=False)
    assert payload.include_audio is False
    assert device_voice.VoiceTurnRequest(content="Hello").include_audio is True


def test_android_remote_desktop_note_is_permission_gated(client, auth_headers) -> None:
    """Android-to-Windows note creation must never bypass a file-write grant."""
    from sqlalchemy import select
    from app.core.database import SessionLocal
    from app.models import DeviceCommand

    def pair(platform: str, key: str, capabilities: list[str]) -> dict:
        response = client.post(
            "/api/v1/workspaces/ak-world/devices/pairings",
            headers=auth_headers,
            json={
                "display_name": "Companion Note",
                "platform": platform,
                "device_type": "mobile" if platform == "android" else "desktop",
                "requested_capabilities": capabilities,
            },
        )
        assert response.status_code == 201, response.text
        claimed = client.post(
            "/api/v1/device-pairing/claim",
            json={"pairing_token": response.json()["pairing_token"], "device_key": key},
        )
        assert claimed.status_code == 200, claimed.text
        return claimed.json()

    windows = pair("windows", "notes-windows-test", ["device.apps.launch", "device.files.write"])
    android = pair("android", "notes-android-test", ["device.apps.launch"])
    headers = {"X-AK-Device-Secret": android["device_secret"]}
    request = {
        "target_device_id": windows["device_id"],
        "filename": "Owner Notes.txt",
        "text": "Verified owner message only.",
        "idempotency_key": "remote_note_idem_000001",
    }
    created = client.post("/api/v1/device-voice/remote/windows/note", headers=headers, json=request)
    assert created.status_code == 200, created.text
    assert created.json()["status"] in {"queued", "dispatched"}
    command_id = created.json()["command_id"]
    with SessionLocal() as db:
        command = db.scalar(select(DeviceCommand).where(DeviceCommand.id == command_id))
        assert command is not None
        assert command.action_type == "note.create"
        assert command.capability == "device.files.write"
        assert command.command_payload["filename"] == "Owner Notes.txt"

    duplicate = client.post("/api/v1/device-voice/remote/windows/note", headers=headers, json=request)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True

    traversal = client.post(
        "/api/v1/device-voice/remote/windows/note",
        headers=headers,
        json={**request, "filename": "../../secrets.txt", "idempotency_key": "remote_note_idem_000002"},
    )
    assert traversal.status_code == 422

    status = client.get(f"/api/v1/device-voice/remote/windows/commands/{command_id}", headers=headers)
    assert status.status_code == 200
    assert status.json()["verified"] is False
