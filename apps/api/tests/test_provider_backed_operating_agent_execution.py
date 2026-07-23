from __future__ import annotations

from types import SimpleNamespace

import app.services.operating_agent_provider_execution as provider_execution
from app.services.operating_agent_intelligence import (
    assess_operating_review,
    update_agent_quality_kpis,
)


def _assessment():
    return assess_operating_review(
        review_type="operations",
        evidence={
            "projects": 3,
            "tasks": 7,
            "pending_approvals": 1,
            "active_jobs": 2,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
        quality_mode="max",
    )


def test_provider_execution_disabled_returns_zero_call_result(monkeypatch):
    monkeypatch.setattr(
        provider_execution,
        "provider_agent_execution_enabled",
        lambda: False,
    )
    result = provider_execution.execute_provider_backed_operating_review(
        None,
        tenant=SimpleNamespace(id="tenant-1"),
        actor_user_id=None,
        job_id="job-1",
        job_attempt=1,
        agent_key="ak-operations-manager",
        review_type="operations",
        evidence={
            "projects": 3,
            "tasks": 7,
            "pending_approvals": 1,
            "active_jobs": 2,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
        assessment=_assessment(),
    )
    assert result.status == "disabled"
    assert result.provider_execution is False
    assert result.executed_ai_calls == 0
    assert result.usage["cost_microusd"] == 0


def test_max_mode_executes_draft_critic_revision_with_fake_gateway(monkeypatch):
    calls = []

    monkeypatch.setattr(
        provider_execution,
        "provider_agent_execution_enabled",
        lambda: True,
    )
    monkeypatch.setattr(
        provider_execution,
        "_owner_enabled_for_agent",
        lambda *args, **kwargs: True,
    )
    monkeypatch.setattr(
        provider_execution,
        "ensure_ai_catalog",
        lambda db, tenant: None,
    )
    monkeypatch.setattr(
        provider_execution,
        "_estimate_total_run_cost",
        lambda db, tenant_id, prompt, planned_calls: 3000,
    )
    decision = SimpleNamespace(
        allowed=True,
        reason="allowed",
        evidence_fingerprint="fingerprint",
        public_metadata=lambda: {
            "allowed": True,
            "reason": "allowed",
            "evidence_fingerprint": "fingerprint",
            "estimated_run_cost_microusd": 3000,
        },
    )
    monkeypatch.setattr(
        provider_execution,
        "evaluate_agent_spend_policy",
        lambda *args, **kwargs: decision,
    )
    monkeypatch.setattr(
        provider_execution,
        "persist_agent_spend_decision",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        provider_execution,
        "get_settings",
        lambda: SimpleNamespace(
            ai_agent_max_calls_per_run=3,
            ai_agent_max_total_cost_microusd=100000,
        ),
    )

    outputs = [
        "This governed operating analysis reviews the supplied evidence, prioritizes pending approvals, monitors active jobs, and recommends policy-compliant next actions without claiming external execution.",
        "The draft is grounded and useful. Strengthen prioritization by explicitly separating immediate approval risk from routine monitoring and preserve the no-outbound boundary.",
        "Final governed operating analysis: address pending approvals first, monitor active jobs for stalls or retries, then prioritize open work by impact and risk. Evidence remains tenant-scoped, and no external or outbound action is claimed.",
    ]

    def fake_execute(db, **kwargs):
        index = len(calls)
        calls.append(kwargs)
        execution = SimpleNamespace(
            id=f"exec-{index + 1}",
            status="completed",
            output_text=outputs[index],
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
            cost_microusd=1000,
        )
        model = SimpleNamespace(model_key="provider-model")
        provider = SimpleNamespace(provider_key="provider-key")
        return execution, model, provider

    monkeypatch.setattr(
        provider_execution,
        "execute_safe_text_analysis",
        fake_execute,
    )

    result = provider_execution.execute_provider_backed_operating_review(
        None,
        tenant=SimpleNamespace(id="tenant-1"),
        actor_user_id=None,
        job_id="job-2",
        job_attempt=1,
        agent_key="ak-operations-manager",
        review_type="operations",
        evidence={
            "projects": 3,
            "tasks": 7,
            "pending_approvals": 1,
            "active_jobs": 2,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
        assessment=_assessment(),
    )

    assert result.status == "completed"
    assert result.provider_execution is True
    assert result.executed_ai_calls == 3
    assert result.quality_passed is True
    assert result.quality_score == 100
    assert result.usage["total_tokens"] == 450
    assert result.usage["cost_microusd"] == 3000
    assert result.governor["allowed"] is True
    assert result.governor["reservation_recorded"] is True
    assert len(calls) == 3
    assert all(call["task_type"] == "text.agent_operational_review" for call in calls)


def test_provider_score_updates_agent_kpis():
    assessment = _assessment()
    kpis, score = update_agent_quality_kpis(
        current_kpis={"quality_samples": 1},
        current_success_rate=100,
        assessment=assessment,
        provider_execution={
            "status": "completed",
            "provider_execution": True,
            "executed_ai_calls": 3,
            "quality_passed": True,
            "quality_score": 100,
            "provider_keys": ["provider-key"],
            "model_keys": ["provider-model"],
            "usage": {"cost_microusd": 3000},
        },
    )
    assert score == 100
    assert kpis["external_ai_connected"] is True
    assert kpis["executed_ai_calls"] == 3
    assert kpis["provider_execution_status"] == "completed"
    assert kpis["last_ai_cost_microusd"] == 3000
    assert kpis["outbound_enabled"] is False


def test_owner_switch_blocks_provider_execution_even_when_global_gate_is_on(monkeypatch):
    monkeypatch.setattr(provider_execution, "provider_agent_execution_enabled", lambda: True)
    monkeypatch.setattr(provider_execution, "_owner_enabled_for_agent", lambda *args, **kwargs: False)
    result = provider_execution.execute_provider_backed_operating_review(
        None,
        tenant=SimpleNamespace(id="tenant-1"),
        actor_user_id=None,
        job_id="job-owner-off",
        job_attempt=1,
        agent_key="ak-operations-manager",
        review_type="operations",
        evidence={"active_jobs": 0, "external_execution": False, "outbound_enabled": False},
        assessment=_assessment(),
    )
    assert result.status == "disabled"
    assert result.executed_ai_calls == 0
    assert result.usage["cost_microusd"] == 0
