from __future__ import annotations

import inspect

from app.services import ai_gateway
from app.services import research_intelligence
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    route_preferences,
)


def test_root_recovery_is_one_bounded_same_turn_rescue() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "root_auto_recovery = bool(" in source
    assert "root_recovery_reserve_seconds" in source
    assert "9.0" in source
    assert "10.0" in source
    assert ":root-recovery-1" in source
    assert "astra_root_recovery_attempted" in source
    assert "astra_root_recovery_succeeded" in source
    assert "available_for_attempt_seconds" in source

    assert "interactive_budget_seconds = 30.0" in source
    assert (
        '"astra_interactive_turn_started_monotonic"'
        in source
    )


def test_root_recovery_is_not_used_for_manual_retry_or_quality_passes() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert 'not metadata.get("regenerate")' in source
    assert 'not metadata.get("internal_quality_retry")' in source
    assert 'not metadata.get("internal_quality_revision")' in source
    assert 'not metadata.get("internal_quality_judge")' in source
    assert 'not metadata.get("internal_continuation")' in source


def test_root_recovery_is_agentrouter_only_and_precedes_native_last_resort() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert '== "agentrouter-adapter"' in source
    assert '!= "agentrouter-adapter"' in source
    assert '("claude-opus-4-8", "gpt-5.6-sol")' in source
    assert '("gpt-5.6-sol", "claude-opus-4-8")' in source


def test_normal_interactive_agentrouter_attempt_keeps_recovery_headroom() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "attempt_cap_seconds = min(" in source
    assert "14.0" in source
    assert "Astra root recovery reserve reached" in source


def test_existing_system_contracts_remain() -> None:
    turn = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )
    history = inspect.getsource(
        research_intelligence._conversation_history
    )

    creation = turn.index(
        "user_message = AIWorkspaceMessage("
    )
    flush = turn.index("db.flush()", creation)
    commit = turn.index("db.commit()", flush)
    refresh = turn.index(
        "db.refresh(user_message)",
        commit,
    )

    assert creation < flush < commit < refresh
    assert "_render_request_specification(" in turn
    assert "validate_general_answer(" in turn
    assert "explicit_output_contract_instruction" in turn
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history

    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }

    assert (
        route_preferences("fast")[0].model_key
        == "claude-opus-4-8"
    )
    assert (
        route_preferences("smart")[0].model_key
        == "gpt-5.6-sol"
    )
    assert (
        route_preferences("reasoning")[0].model_key
        == "gpt-5.6-sol"
    )
    assert (
        route_preferences("coding")[0].model_key
        == "claude-opus-4-8"
    )
