from __future__ import annotations

from types import SimpleNamespace

from app.services.agent_quality_engine import (
    aggregate_execution_usage,
    build_agent_execution_plan,
    evaluate_quality_gate,
    expected_quality_passes,
)


def test_quality_modes_reserve_exact_pipeline_calls() -> None:
    assert expected_quality_passes("fast") == 1
    assert expected_quality_passes("balanced") == 2
    assert expected_quality_passes("max") == 3


def test_website_plan_uses_cross_functional_specialists() -> None:
    plan = build_agent_execution_plan(
        capability="website_builder",
        quality_mode="max",
        input_text="Build a production ecommerce website with payments and mobile UX",
    )
    roles = {item.role for item in plan.specialists}
    assert plan.complexity == "high"
    assert plan.expected_ai_calls == 3
    assert "UX/UI Architect" in roles
    assert "Senior Web Engineer" in roles
    assert "Visual QA Reviewer" in roles
    assert len(plan.acceptance_criteria) >= 3


def test_quality_gate_rejects_obvious_false_external_completion() -> None:
    result = evaluate_quality_gate(
        output_text=(
            "I deployed the website and it is now live. "
            "This is a sufficiently long response body used to verify that false completion claims fail the gate."
        ),
        capability="website_builder",
        execution_scope="builder_planning_until_isolated_build_runtime",
    )
    assert result.passed is False
    assert result.checks["no_obvious_false_external_completion"] is False


def test_quality_gate_accepts_truthful_substantive_planning_output() -> None:
    result = evaluate_quality_gate(
        output_text=(
            "The isolated build runtime is not connected yet. I can provide the implementation architecture, responsive component plan, "
            "data integrations, security controls, testing sequence, and deployment checklist without claiming that code was executed."
        ),
        capability="website_builder",
        execution_scope="builder_planning_until_isolated_build_runtime",
    )
    assert result.passed is True
    assert result.score == 100


def test_usage_aggregation_includes_all_quality_passes() -> None:
    items = [
        SimpleNamespace(input_tokens=100, output_tokens=50, total_tokens=150, cost_microusd=1000),
        SimpleNamespace(input_tokens=80, output_tokens=40, total_tokens=120, cost_microusd=800),
        SimpleNamespace(input_tokens=120, output_tokens=60, total_tokens=180, cost_microusd=1200),
    ]
    usage = aggregate_execution_usage(items)
    assert usage == {
        "input_tokens": 300,
        "output_tokens": 150,
        "total_tokens": 450,
        "cost_microusd": 3000,
    }
