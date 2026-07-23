from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_ai_generation_proxy_has_no_fixed_total_timeout() -> None:
    proxy = read_repo("apps/web/app/api/backend/[...path]/route.ts")
    guest = read_repo("apps/web/app/api/astra/guest/route.ts")
    assert "isConversationGeneration" in proxy
    assert "isConversationGeneration\n    ? request.signal" in proxy
    assert "AbortSignal.timeout(190_000)" not in guest
    assert 'code: "BACKEND_UNAVAILABLE"' in proxy


def test_microphone_permission_is_requested_from_user_click() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "navigator.mediaDevices.getUserMedia({ audio: true })" in chat
    assert "Retry microphone" in chat
    assert "Microphone permission is blocked" in chat
    assert "ensureMicrophonePermission(\"dictation\")" in chat
    assert 'account.workspace.plan_code === "astra_free"' in chat
    assert "Premium Live Voice" in chat
    assert "await startLiveVoice()" in chat


def test_source_menu_exposes_computer_and_cloud_destinations_honestly() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "Upload from computer" in chat
    assert "Google Drive" in chat
    assert "Google Drive" in chat
    assert "Company Brain" in chat
    assert "OneDrive / SharePoint" not in chat
    assert "openGoogleDrivePicker" in chat


def test_failed_ai_executions_do_not_consume_customer_credits() -> None:
    quotas = read_api("app/services/quotas.py")
    assert 'AIExecution.status.in_(("running", "completed"))' in quotas
    assert 'execution_metadata["internal_continuation"]' in quotas
    assert "Failed provider calls remain auditable" in quotas


def test_failed_guest_attempt_does_not_consume_preview() -> None:
    route = read_api("app/api/routes/astra.py")
    guest_section = route[route.index("def guest_chat"):route.index("def _attachment_read")]
    assert guest_section.count("db.delete(reservation)") == 3
    assert 'reservation.status = "failed"' not in guest_section
