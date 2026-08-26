from __future__ import annotations

import ast
from pathlib import Path


REPO = Path(__file__).resolve().parents[3]

RESEARCH = (
    REPO / "apps/api/app/services/research_intelligence.py"
).read_text(encoding="utf-8")

GATEWAY = (
    REPO / "apps/api/app/services/ai_gateway.py"
).read_text(encoding="utf-8")

ADAPTERS = (
    REPO / "apps/api/app/services/ai_provider_adapters.py"
).read_text(encoding="utf-8")


def test_shared_turn_origin_is_available_to_standard_smart_chat() -> None:
    assert (
        '"astra_interactive_turn_started_monotonic"'
        in RESEARCH
    )
    assert "astra_turn_started_monotonic" in RESEARCH


def test_internal_preflight_cannot_consume_root_answer_budget() -> None:
    assert "internal_fast_preflight" in GATEWAY
    assert "interactive_budget_seconds = 4.0" in GATEWAY
    assert "attempt_cap_seconds = 3.5" in GATEWAY



def test_default_smart_instant_and_standard_have_foreground_deadlines() -> None:
    assert '"smart_fast"' in GATEWAY
    assert '"instant"' in GATEWAY
    assert '"standard"' in GATEWAY

    # Current unified ceilings: instant/fast gets enough time for a second
    # healthy AgentRouter candidate, while substantive interactive work keeps
    # the larger foreground ceiling.
    assert "interactive_budget_seconds = 30.0" in GATEWAY
    assert "interactive_budget_seconds = 45.0" in GATEWAY



def test_explicit_deep_modes_are_not_blanket_capped() -> None:
    # The foreground deadline is keyed by Smart/Smart Fast plus tier.
    # smart_think/smart_pro are deliberately absent from the mode set.
    start = GATEWAY.index("interactive_deadline = bool(")
    end = GATEWAY.index("if internal_fast_preflight:", start)
    policy = GATEWAY[start:end]

    assert '"smart"' in policy
    assert '"smart_fast"' in policy
    assert '"smart_think"' not in policy
    assert '"smart_pro"' not in policy


def test_provider_scope_tracks_absolute_monotonic_deadline() -> None:
    assert "_PROVIDER_DEADLINE_MONOTONIC" in ADAPTERS
    assert "time.monotonic() + normalized" in ADAPTERS
    assert "deadline - time.monotonic()" in ADAPTERS


def test_bluesminds_sse_loop_enforces_absolute_deadline() -> None:
    adapter_class = ADAPTERS.index(
        "class OpenAICompatibleChatAdapter:"
    )
    loop = ADAPTERS.index(
        "for line in response.iter_lines():",
        adapter_class,
    )
    check = ADAPTERS.index(
        "_raise_if_provider_deadline_expired(",
        loop,
    )

    assert loop < check
    assert (
        "_raise_if_provider_deadline_expired("
        in ADAPTERS[loop:loop + 500]
    )


def test_existing_fast_and_p0_contracts_remain_present() -> None:
    assert "fast_lane_provider_keys" in GATEWAY
    assert '"bluesminds-adapter"' in GATEWAY
    assert '"agentrouter-adapter"' in GATEWAY

    creation = RESEARCH.index(
        "user_message = AIWorkspaceMessage("
    )
    flush = RESEARCH.index(
        "db.flush()",
        creation,
    )
    commit = RESEARCH.index(
        "db.commit()",
        flush,
    )
    refresh = RESEARCH.index(
        "db.refresh(user_message)",
        commit,
    )

    assert creation < flush < commit < refresh


def test_python_sources_parse() -> None:
    ast.parse(RESEARCH)
    ast.parse(GATEWAY)
    ast.parse(ADAPTERS)
