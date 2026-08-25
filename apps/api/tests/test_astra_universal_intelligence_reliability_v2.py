from __future__ import annotations

import inspect

from app.services import ai_gateway, research_intelligence
from app.services.astra_output_contract import (
    infer_explicit_output_contract,
    mechanically_normalize_output,
    validate_explicit_output_contract,
)
from app.services.astra_universal_intelligence_policy import (
    should_suppress_web_context,
    structured_output_requires_standard_budget,
    user_explicitly_forbids_web,
    user_explicitly_requests_web,
)
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    route_preferences,
)


def test_exact_numbered_items_are_domain_general() -> None:
    contract = infer_explicit_output_contract(
        "Ask exactly 3 numbered questions. No heading."
    )

    assert contract.exact_bullet_count == 3
    assert contract.numbered_list_required is True
    assert contract.enforceable is True

    draft = (
        "What observation changed?\n"
        "What evidence supports it?\n"
        "What result would confirm it?"
    )

    normalized = mechanically_normalize_output(
        draft,
        contract,
    )

    assert normalized.startswith("1. ")
    assert "\n2. " in normalized
    assert "\n3. " in normalized
    assert validate_explicit_output_contract(
        normalized,
        contract,
    ) == ()


def test_exact_line_reflow_is_structural_only() -> None:
    contract = infer_explicit_output_contract(
        "Reply in exactly 4 lines. Plain text."
    )

    normalized = mechanically_normalize_output(
        "North: 12 South: 9 East: 7 West: 4",
        contract,
    )

    assert len(normalized.splitlines()) == 4
    assert validate_explicit_output_contract(
        normalized,
        contract,
    ) == ()


def test_no_web_is_hard_negative_across_languages() -> None:
    prompts = (
        "Do not use web search. Calculate these supplied values.",
        "Web search use mat karo. Sirf provided text rewrite karo.",
        "बिना वेब सर्च के दिए हुए टेक्स्ट का सारांश दो।",
    )

    for prompt in prompts:
        assert user_explicitly_forbids_web(prompt)
        assert should_suppress_web_context(prompt)


def test_self_contained_work_defaults_without_retrieval() -> None:
    prompts = (
        "Rewrite this paragraph in a professional tone.",
        "Calculate the percentages from these supplied numbers.",
        "Ask exactly 3 diagnostic questions from this scenario.",
        "Create a 5-row table from the data I supplied.",
    )

    for prompt in prompts:
        assert should_suppress_web_context(prompt)


def test_fresh_information_and_explicit_research_keep_web() -> None:
    prompts = (
        "Search the web for the latest release notes.",
        "What is the current regulation? Use official sources.",
        "Browse https://example.com and summarize it.",
    )

    for prompt in prompts:
        assert user_explicitly_requests_web(prompt)
        assert not should_suppress_web_context(prompt)


def test_medium_structured_workload_gets_standard_signal() -> None:
    contract = infer_explicit_output_contract(
        "Create exactly 7 numbered steps."
    )

    assert structured_output_requires_standard_budget(
        "Create exactly 7 numbered steps.",
        contract,
    )

    table_contract = infer_explicit_output_contract(
        "Create a 7-row table with daily responsibilities."
    )

    assert structured_output_requires_standard_budget(
        "Create a 7-row table with daily responsibilities.",
        table_contract,
    )


def test_final_contract_runs_after_quality_and_before_persistence() -> None:
    source = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )

    final_index = source.index(
        "astra_final_output_contract_validation_ran"
    )
    assistant_index = source.index(
        "assistant_message = AIWorkspaceMessage("
    )

    assert final_index < assistant_index


def test_retrieval_policy_is_wired() -> None:
    source = inspect.getsource(
        research_intelligence._should_request_web_context
    )

    assert "should_suppress_web_context" in source
    assert "return False" in source


def test_structured_budget_preserves_normal_instant_budget() -> None:
    source = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )

    assert "astra_structured_output_workload" in source
    assert "interactive_budget_seconds = 45.0" in source
    assert "interactive_budget_seconds = 30.0" in source


def test_existing_intelligence_and_recovery_stack_remains() -> None:
    gateway = inspect.getsource(
        ai_gateway.execute_safe_text_analysis
    )
    once = inspect.getsource(
        ai_gateway._execute_safe_text_analysis_once
    )
    turn = inspect.getsource(
        research_intelligence.execute_workspace_turn
    )
    history = inspect.getsource(
        research_intelligence._conversation_history
    )

    assert "root_auto_recovery = bool(" in gateway
    assert "astra_root_recovery_attempted" in gateway
    assert "astra_cost_overrun_preserved" in once
    assert "_render_request_specification(" in turn
    assert "validate_general_answer(" in turn
    assert "explicit_output_contract_instruction" in turn
    assert "astra_quality_degraded_answer_preserved" in turn
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history

    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }
    assert route_preferences("smart")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("fast")[0].model_key == "claude-opus-4-8"
