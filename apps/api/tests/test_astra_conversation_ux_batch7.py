from __future__ import annotations

import ast
from pathlib import Path

from app.services.astra_final_core import mode_profile, normalize_agent_mode
from app.services.astra_project_bundle import GENERATED_PROJECT_ASSET_TTL_MINUTES, is_source_project_bundle_request
from app.services.astra_quality import adaptive_output_token_limit, classify_public_capability


REPO = Path(__file__).resolve().parents[3]

def read_repo(relative: str) -> str:
    return (REPO / relative).read_text(encoding="utf-8")


def test_primary_pro_mode_exists_and_uses_max_quality() -> None:
    assert normalize_agent_mode("pro") == "smart_pro"
    profile = mode_profile("smart_pro")
    assert profile.family == "smart"
    assert profile.quality_preference == "max"


def test_reported_website_idea_prompt_stays_normal_chat() -> None:
    request = "meje website full feature ki sath banani idea do"
    assert classify_public_capability(request, mode="smart") == "chat"
    assert adaptive_output_token_limit(
        text=request,
        capability="chat",
        mode="smart",
        configured_max=4000,
    ) <= 600


def test_explicit_website_build_still_routes_to_builder_and_zip() -> None:
    request = "Mere liye complete website bana do aur editable source zip do"
    assert classify_public_capability(request, mode="smart") == "website_builder"
    assert is_source_project_bundle_request(request, plan_code="astra_pro", capability="website_builder")
    assert not is_source_project_bundle_request(
        "Mujhe full feature website ke ideas do",
        plan_code="astra_pro",
        capability="chat",
    )


def test_generated_project_zip_ttl_is_exactly_five_minutes() -> None:
    assert GENERATED_PROJECT_ASSET_TTL_MINUTES == 5
    source = read_repo("apps/api/app/services/astra_project_bundle.py")
    assert source.count("timedelta(minutes=GENERATED_PROJECT_ASSET_TTL_MINUTES)") == 2
    assert "download_ttl_minutes" in source



def test_expired_generated_zip_is_blocked_and_cleanup_worker_is_wired() -> None:
    route = read_repo("apps/api/app/api/routes/astra.py")
    attachments = read_repo("apps/api/app/services/astra_attachments.py")
    worker = read_repo("apps/worker/run.py")
    assert "item.expires_at <= datetime.now(UTC)" in route
    assert "Generated asset not found or expired" in route
    assert "def cleanup_expired_astra_attachments" in attachments
    assert "delete_attachment(db, item)" in attachments
    assert "cleanup_expired_astra_attachments" in worker

def test_internal_continuations_are_not_customer_streamed() -> None:
    source = read_repo("apps/api/app/services/research_intelligence.py")
    continuation_start = source.index('code=f"continuation_{segment_index}"')
    continuation_end = source.index("segment_text = _strip_continuation_marker", continuation_start)
    block = source[continuation_start:continuation_end]
    assert "RunTextPublisher(run_id, prefix=" not in block
    assert "stream_callback=None" in block
    assert "_can_preserve_quality_draft" in source


def test_main_chat_modes_are_simple_and_specialists_are_separate() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert 'type AstraPrimaryMode = "smart" | "smart_fast" | "smart_think" | "smart_pro"' in chat
    assert "const ASTRA_PRIMARY_MODES" in chat
    assert "const ASTRA_SPECIALIST_GROUPS" in chat
    assert 'label: "Research Agent"' in chat
    assert 'label: "Coding Agent"' in chat
    assert 'label: "Business Agent"' in chat
    main_menu = chat[chat.index("{modelMenu ?"):chat.index("</div> : null}", chat.index("{modelMenu ?")) + 13]
    assert "ASTRA_PRIMARY_MODES.map" in main_menu
    assert "ASTRA_SPECIALIST_GROUPS.map" not in main_menu
    assert "Specialist tools" in main_menu


def test_chat_turn_uses_stable_client_id_and_final_reconciliation() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "const clientTurnKey = crypto.randomUUID();" in chat
    assert "activeTurnKeyRef.current = clientTurnKey;" in chat
    assert 'idempotency_key: `astra-chat-${clientTurnKey ?? crypto.randomUUID()}`' in chat
    assert "client_turn_id: clientTurnKey" in chat
    assert "turn.user_message.id" in chat
    assert "current.some((item) => item.id === assistant.id)" in chat
    assert "sending && !responseFinalized" in chat
    assert "activeTurnKeyRef.current = null;" in chat


def test_welcome_is_five_seconds_and_company_link_is_present() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "5_000" in chat
    assert "30_000" not in chat
    assert 'href="https://akworldservice.com/"' in chat
    assert "Visit AK World Company" in chat


def test_zip_download_countdown_is_visible() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "Expires in ${Math.floor(remainingSeconds / 60)}" in chat
    assert "Expired — regenerate to download again" in chat
    assert "generatedAssetExpired" in chat


def test_modified_python_sources_parse() -> None:
    for relative in (
        "apps/api/app/services/astra_final_core.py",
        "apps/api/app/services/astra_quality.py",
        "apps/api/app/services/astra_project_bundle.py",
        "apps/api/app/services/research_intelligence.py",
    ):
        ast.parse(read_repo(relative), filename=relative)
