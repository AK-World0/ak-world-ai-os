from __future__ import annotations

import inspect

from app.services import ai_gateway
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    route_preferences,
)



def test_fast_uses_current_agentrouter_fallback_chain() -> None:
    prefs = route_preferences("fast")

    assert [
        (
            item.provider_key,
            item.model_key,
        )
        for item in prefs
    ] == [
        (
            "agentrouter-adapter",
            "claude-opus-4-8",
        ),
        (
            "agentrouter-adapter",
            "gpt-5.6-sol",
        ),
        (
            "agentrouter-adapter",
            "claude-opus-5",
        ),
        (
            "bluesminds-adapter",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        ),
    ]




def test_smart_uses_current_agentrouter_fallback_chain() -> None:
    prefs = route_preferences("smart")

    assert [
        (
            item.provider_key,
            item.model_key,
        )
        for item in prefs
    ] == [
        (
            "agentrouter-adapter",
            "gpt-5.6-sol",
        ),
        (
            "agentrouter-adapter",
            "claude-opus-4-8",
        ),
        (
            "agentrouter-adapter",
            "claude-opus-5",
        ),
        (
            "bluesminds-adapter",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        ),
    ]



def test_instant_interactive_budget_has_room_for_real_fallback() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "interactive_budget_seconds = 30.0" in source
    assert "attempt_cap_seconds = 16.0" in source
    assert "attempt_cap_seconds = 3.5" in source


def test_fast_runtime_rank_cannot_promote_unstable_native_provider_first() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "intermittently timing-out BluesMinds" in source
    assert '== "agentrouter-adapter"' in source


def test_timeout_does_not_block_sibling_agentrouter_model() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert 'if kind in {"quota", "authentication", "configuration"}:' in source
    assert "blocked_provider_keys.add(provider.provider_key)" in source


def test_two_provider_boundary_remains_exact() -> None:
    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }


def test_deep_mode_primary_assignments_are_unchanged() -> None:
    assert route_preferences("reasoning")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("pro")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("research")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("coding")[0].model_key == "claude-opus-4-8"
    assert route_preferences("builder")[0].model_key == "claude-opus-4-8"
