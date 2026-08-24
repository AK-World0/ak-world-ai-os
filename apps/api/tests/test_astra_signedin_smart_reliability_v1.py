from __future__ import annotations

import inspect

from app.services import ai_gateway
from app.services import ai_provider_adapters
from app.services import research_intelligence
from app.services.ai_provider_adapters import (
    _effective_provider_timeout_seconds,
    provider_timeout_scope,
)


class _Settings:
    ai_gateway_timeout_seconds = 120.0


def test_request_local_provider_timeout_is_effective() -> None:
    settings = _Settings()

    with provider_timeout_scope(2.5):
        timeout = _effective_provider_timeout_seconds(settings)

    assert 0.25 <= timeout <= 2.5


def test_agentrouter_codex_uses_request_local_timeout_when_present() -> None:
    source = inspect.getsource(
        ai_provider_adapters.AgentRouterCodexResponsesAdapter.execute
    )

    assert "_PROVIDER_TIMEOUT_OVERRIDE_SECONDS.get()" in source
    assert "_effective_provider_timeout_seconds(" in source
    assert "if provider_timeout_override is None" in source


def test_fast_runtime_evidence_can_lead_recovery() -> None:
    source = inspect.getsource(
        ai_gateway._rank_fast_candidates_by_recent_runtime
    )

    assert "15000.0" in source
    assert "Runtime evidence is authoritative" in source
    assert "must not become the leading Smart/Fast route" not in source


def test_internal_preflight_never_uses_slow_cli_rescue() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert '"astra_fast_preflight_native_only"' in source
    assert "attempt_cap_seconds = 2.75" in source


def test_fast_native_root_timeout_is_short() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "attempt_cap_seconds = 3.5" in source
    assert "Astra interactive turn budget exhausted" in source


def test_simple_first_turn_skips_semantic_model_preflight() -> None:
    source = inspect.getsource(
        research_intelligence._resolve_semantic_turn
    )

    assert "simple_first_turn_fast_path" in source
    assert "not _has_assistant" in source
    assert "not attachment_facts" in source
    assert "<= 180" in source


def test_existing_request_spec_and_continuity_contracts_remain() -> None:
    turn_source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )
    history_source = inspect.getsource(
        research_intelligence._conversation_history
    )

    assert "_render_request_specification(" in turn_source
    assert "_request_spec_generation_instruction(" in turn_source
    assert "validate_general_answer(" in turn_source
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history_source

    creation = turn_source.index("user_message = AIWorkspaceMessage(")
    flush = turn_source.index("db.flush()", creation)
    commit = turn_source.index("db.commit()", flush)
    refresh = turn_source.index("db.refresh(user_message)", commit)

    assert creation < flush < commit < refresh
