from __future__ import annotations

import inspect

from app.services import ai_gateway, research_intelligence
from app.services.ai_gateway import (
    _should_preserve_astra_customer_cost_overrun,
)
from app.services.astra_identity import (
    normalize_astra_identity_response,
)
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    route_preferences,
)


COST_ERROR = (
    "Actual metered cost exceeded the governed request cost ceiling"
)


def test_completed_astra_text_cost_overrun_is_preserved() -> None:
    assert _should_preserve_astra_customer_cost_overrun(
        governance_failure=COST_ERROR,
        request_metadata={
            "surface": "astra-ai",
            "external_actions": False,
        },
        web_search_requested=False,
    )


def test_cost_overrun_preservation_is_narrow() -> None:
    assert not _should_preserve_astra_customer_cost_overrun(
        governance_failure=COST_ERROR,
        request_metadata={
            "surface": "astra-ai",
            "external_actions": False,
        },
        web_search_requested=True,
    )
    assert not _should_preserve_astra_customer_cost_overrun(
        governance_failure=COST_ERROR,
        request_metadata={
            "surface": "internal-admin",
            "external_actions": False,
        },
        web_search_requested=False,
    )


def test_pre_call_cost_ceiling_still_exists() -> None:
    source = inspect.getsource(
        ai_gateway._execute_safe_text_analysis_once
    )
    assert (
        "Estimated request cost exceeds the governed request cost ceiling"
        in source
    )
    assert "astra_cost_overrun_preserved" in source


def test_quality_layer_preserves_usable_answer() -> None:
    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )
    assert "preserved_quality_answer" in source
    assert "astra_quality_degraded_answer_preserved" in source
    assert (
        "A temporary problem interrupted this answer. "
        "Your message is saved; use Try again and I’ll answer the same request."
        not in source
    )


def test_identity_and_creator_are_canonical() -> None:
    answers = (
        normalize_astra_identity_response(
            "Who are you?",
            "I'm Astra AI, an intelligent assistant.",
        ).casefold(),
        normalize_astra_identity_response(
            "who are you and whose created you",
            (
                "I'm Astra AI, an intelligent assistant created by "
                "the team behind the Astra AI product."
            ),
        ).casefold(),
        normalize_astra_identity_response(
            "ap ko kis ne banaya",
            "Mujhe aik AI team ne banaya.",
        ).casefold(),
    )

    for answer in answers:
        assert "ak world company" in answer
        assert "muhammad imran" in answer
        assert "hira tahir" in answer


def test_latest_response_stack_regressions_remain() -> None:
    gateway = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )
    turn = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )
    history = inspect.getsource(
        research_intelligence._conversation_history
    )

    assert "root_auto_recovery = bool(" in gateway
    assert "astra_root_recovery_attempted" in gateway
    assert "astra_root_recovery_succeeded" in gateway
    assert "interactive_budget_seconds = 30.0" in gateway

    assert "_render_request_specification(" in turn
    assert "validate_general_answer(" in turn
    assert "explicit_output_contract_instruction" in turn
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history

    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }
    assert route_preferences("smart")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("fast")[0].model_key == "claude-opus-4-8"
