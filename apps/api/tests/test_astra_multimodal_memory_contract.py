from __future__ import annotations

from pathlib import Path

from app.services.astra_attachments import PLAN_POLICIES
from app.services.astra_identity import normalize_astra_identity_response
from app.services.astra_memory import is_safe_memory_candidate

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_astra_identity_never_claims_provider_identity() -> None:
    answer = normalize_astra_identity_response("Who are you?", "I am OpenAI, an AI assistant.")
    assert "Astra AI" in answer
    assert "OpenAI" not in answer
    assert normalize_astra_identity_response("Aap kaun ho?", "I am ChatGPT.").startswith("Main Astra AI hoon")


def test_memory_rejects_common_secrets() -> None:
    assert not is_safe_memory_candidate("Remember my password is very-secret-password-123")
    assert not is_safe_memory_candidate("From now on use API key sk-1234567890abcdefghijklmnop")
    assert is_safe_memory_candidate("Remember that my active project is the AK World portfolio redesign and keep the existing branding.")


def test_attachment_limits_match_product_policy() -> None:
    assert PLAN_POLICIES["astra_free"] == {
        "max_files": 1,
        "image_max_bytes": 204_800,
        "document_max_bytes": 2_097_152,
    }
    assert PLAN_POLICIES["astra_pro"]["max_files"] == 5
    assert PLAN_POLICIES["astra_max"]["max_files"] == 10
    assert PLAN_POLICIES["astra_max"]["document_max_bytes"] == 26_214_400


def test_attachment_pipeline_is_private_scanned_and_temporary() -> None:
    source = read_api("app/services/astra_attachments.py")
    assert "scan_or_raise" in source
    assert "get_brain_storage" in source
    assert "expires_at=utc_now() + timedelta(minutes=policy.ttl_minutes)" in source
    assert "cleanup_expired_astra_attachments" in source
    worker = read_repo("apps/worker/run.py")
    assert "cleanup_expired_astra_attachments" in worker


def test_chat_uses_safe_markdown_code_actions_and_continuation() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    renderer = read_repo("apps/web/components/astra/astra-message.tsx")
    assert "<AstraMessage" in chat
    assert "navigator.clipboard.writeText" in renderer
    assert "Resume interrupted response" in renderer
    assert "Continue generating" not in renderer
    assert "dangerouslySetInnerHTML" not in renderer
    assert 'message.role === "assistant"' in chat
    assert '<AstraMessage text={message.text}' in chat


def test_voice_is_browser_streamed_without_recorded_audio_upload() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "webkitSpeechRecognition" in chat
    assert "recognition.continuous = true" in chat
    assert "RTCPeerConnection" in chat
    assert "navigator.mediaDevices.getUserMedia" in chat
    assert "MediaRecorder" not in chat


def test_multimodal_gateway_and_persistence_contract() -> None:
    gateway = read_api("app/services/ai_gateway.py")
    adapters = read_api("app/services/ai_provider_adapters.py")
    intelligence = read_api("app/services/research_intelligence.py")
    assert "image_inputs" in gateway
    assert '"type": "input_image"' in adapters
    assert '"type": "image"' in adapters
    assert '"inlineData"' in adapters
    assert "relevant_memory_text" in intelligence
    assert "remember_user_message" in intelligence
    assert '"truncated": truncated' in intelligence


def test_migration_extends_astra_without_duplicate_backend() -> None:
    migration = read_api("alembic/versions/a5b6c7d8e9f0_astra_multimodal_memory.py")
    assert 'down_revision: Union[str, None] = "9d4e6f7a8b9c"' in migration
    assert '"astra_attachments"' in migration
    assert '"astra_user_memories"' in migration
