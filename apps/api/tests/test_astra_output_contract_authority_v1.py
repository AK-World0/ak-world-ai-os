from __future__ import annotations

import inspect

from app.services import research_intelligence
from app.services.astra_output_contract import (
    build_output_contract_revision_input,
    infer_explicit_output_contract,
    mechanically_normalize_output,
    render_explicit_output_contract,
    validate_explicit_output_contract,
)


def test_labeled_line_contract_is_generic() -> None:
    request = (
        "Give exactly 3 lines:\n"
        "Diagnosis: [short finding]\n"
        "Fix: [maximum 10 words]\n"
        "Verify: [maximum 8 words]\n"
        "Plain text. No markdown or extra explanation."
    )
    contract = infer_explicit_output_contract(request)
    assert contract.exact_line_count == 3
    assert contract.required_line_labels == ("Diagnosis", "Fix", "Verify")
    assert contract.global_max_words is None

    answer = (
        "Diagnosis: Cache is stale\n"
        "Fix: Clear cache and restart the service\n"
        "Verify: Confirm the health endpoint returns 200"
    )
    assert validate_explicit_output_contract(answer, contract) == ()


def test_mechanical_normalizer_splits_labels_and_drops_extra_prose() -> None:
    request = (
        "Answer in exactly 2 lines:\n"
        "Choice: [name]\n"
        "Reason: [maximum 12 words]\n"
        "Plain text. No markdown. No extra explanation."
    )
    contract = infer_explicit_output_contract(request)
    draft = (
        "**Choice:** Option A Reason: It matches the constraints with lower risk.\n"
        "This is extra commentary."
    )
    normalized = mechanically_normalize_output(draft, contract)
    assert normalized.splitlines()[0].startswith("Choice:")
    assert normalized.splitlines()[1].startswith("Reason:")
    assert "**" not in normalized
    assert validate_explicit_output_contract(normalized, contract) == ()


def test_json_only_contract() -> None:
    contract = infer_explicit_output_contract("Return JSON only. No markdown.")
    assert validate_explicit_output_contract(
        '{"status":"ok","count":2}',
        contract,
    ) == ()
    assert validate_explicit_output_contract(
        'Here you go: {"status":"ok"}',
        contract,
    )


def test_exact_bullet_contract() -> None:
    contract = infer_explicit_output_contract(
        "Give exactly 4 bullet points and no headings."
    )
    answer = "- One\n- Two\n- Three\n- Four"
    assert validate_explicit_output_contract(answer, contract) == ()


def test_roman_urdu_script_constraint() -> None:
    contract = infer_explicit_output_contract(
        "Jawab Roman Urdu mein exactly 1 line mein do."
    )
    assert validate_explicit_output_contract(
        "Yeh aik seedha jawab hai.",
        contract,
    ) == ()
    assert validate_explicit_output_contract(
        "यह एक जवाब है।",
        contract,
    )


def test_highest_priority_instruction() -> None:
    contract = infer_explicit_output_contract(
        "Reply in exactly 2 lines. Plain text. No markdown."
    )
    rendered = render_explicit_output_contract(contract)
    assert "HIGHEST-PRIORITY USER OUTPUT CONTRACT" in rendered
    assert "override generic depth" in rendered
    assert "marketing" in rendered


def test_revision_prompt_is_domain_agnostic() -> None:
    contract = infer_explicit_output_contract(
        "Reply in exactly 2 lines:\n"
        "Result: [value]\n"
        "Check: [maximum 8 words]"
    )
    prompt = build_output_contract_revision_input(
        user_request="Compare the supplied measurements.",
        current_answer="Result: A Check: too much extra text",
        contract=contract,
        issues=("expected exactly 2 non-empty lines; got 1",),
    )
    assert "OUTPUT-CONTRACT FAILURES" in prompt
    for forbidden in (
        "wedding hall",
        "google ads",
        "website development",
        "seo",
        "online bookings",
    ):
        assert forbidden not in prompt.casefold()


def test_pipeline_wiring_and_noncommercial_completion() -> None:
    turn = inspect.getsource(research_intelligence.execute_workspace_turn)
    semantic = inspect.getsource(research_intelligence._resolve_semantic_turn)
    completion = inspect.getsource(research_intelligence._complete_astra_answer)

    assert "explicit_output_contract_instruction" in turn
    assert "internal_output_contract_revision" in turn
    assert "astra_output_contract_validation_ran" in turn
    assert "explicit_output_token_cap" in turn
    assert "explicit_first_turn_contract.short_final_answer" in semantic
    assert "No plan/payment/upgrade copy is appended" in completion
    assert "provider_still_incomplete = False" not in completion


def test_existing_general_intelligence_regressions_remain() -> None:
    turn = inspect.getsource(research_intelligence.execute_workspace_turn)
    history = inspect.getsource(research_intelligence._conversation_history)
    assert "_render_request_specification(" in turn
    assert "validate_general_answer(" in turn
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history

    creation = turn.index("user_message = AIWorkspaceMessage(")
    flush = turn.index("db.flush()", creation)
    commit = turn.index("db.commit()", flush)
    refresh = turn.index("db.refresh(user_message)", commit)
    assert creation < flush < commit < refresh
