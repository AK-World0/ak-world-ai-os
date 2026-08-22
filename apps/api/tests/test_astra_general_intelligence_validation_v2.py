from __future__ import annotations

from app.services.astra_general_quality import (
    build_general_revision_input,
    revision_is_material_improvement,
    should_run_bounded_general_revision,
    validate_general_answer,
)


def test_simple_unstructured_answer_does_not_trigger_extra_revision() -> None:
    result = validate_general_answer(
        answer="Islamabad is the capital of Pakistan.",
        required_sections=(),
        planning_required=False,
    )

    assert result.passed is True
    assert result.should_revise is False

    assert should_run_bounded_general_revision(
        result,
        tier="instant",
        planning_required=False,
        required_section_count=0,
    ) is False


def test_multi_part_missing_coverage_is_detected_generically() -> None:
    result = validate_general_answer(
        answer=(
            "Actions: contact qualified prospects daily. "
            "KPIs: track response and conversion rates."
        ),
        required_sections=(
            "actions",
            "KPIs",
            "risks",
            "decision criteria",
        ),
        planning_required=True,
    )

    assert "risks" in result.missing_required_sections
    assert "decision criteria" in result.missing_required_sections
    assert result.should_revise is True


def test_unclosed_code_fence_is_critical_completion_issue() -> None:
    result = validate_general_answer(
        answer="Use this code:\n```python\nprint('hello')",
        required_sections=(),
        planning_required=False,
    )

    assert result.critical_completion_issue is True
    assert "unclosed code fence" in result.completion_issues

    assert should_run_bounded_general_revision(
        result,
        tier="instant",
        planning_required=False,
        required_section_count=0,
    ) is True


def test_explicit_arithmetic_contradiction_is_detected() -> None:
    bad = validate_general_answer(
        answer="Budget check: 40 + 30 = 90.",
        required_sections=(),
        planning_required=True,
    )

    good = validate_general_answer(
        answer="Budget check: 40 + 30 = 70.",
        required_sections=(),
        planning_required=True,
    )

    assert bad.consistency_issues
    assert bad.should_revise is True
    assert good.consistency_issues == ()


def test_revision_acceptance_is_monotonic() -> None:
    previous = validate_general_answer(
        answer="Actions: do the work.",
        required_sections=(
            "actions",
            "KPIs",
            "risks",
            "decision criteria",
        ),
        planning_required=True,
    )

    revised = validate_general_answer(
        answer=(
            "Actions: do the work. "
            "KPIs: measure progress. "
            "Risks: list failure modes. "
            "Decision criteria: continue only when the measured target is met."
        ),
        required_sections=(
            "actions",
            "KPIs",
            "risks",
            "decision criteria",
        ),
        planning_required=True,
    )

    assert revision_is_material_improvement(
        previous=previous,
        revised=revised,
    ) is True


def test_revision_input_is_domain_agnostic_and_hidden() -> None:
    validation = validate_general_answer(
        answer="Diagnosis: restart the service.",
        required_sections=(
            "diagnosis",
            "steps",
            "verification",
        ),
        planning_required=True,
    )

    text = build_general_revision_input(
        user_request="Fix this software issue and tell me how to verify it.",
        request_specification=(
            "INTERNAL REQUEST SPECIFICATION\n"
            "GOAL: restore service\n"
            "REQUIRED OUTPUT: diagnosis | steps | verification"
        ),
        draft="Diagnosis: restart the service.",
        validation=validation,
    )

    assert "DETERMINISTIC VALIDATION ISSUES" in text
    assert "Return only the corrected customer-facing answer" in text

    for forbidden in (
        "wedding halls",
        "marquees",
        "cargo/logistics",
        "pkr 60,000",
        "10 paying clients",
    ):
        assert forbidden not in text.casefold()
