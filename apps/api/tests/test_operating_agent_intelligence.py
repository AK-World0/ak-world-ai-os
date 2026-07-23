from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AIEmployee, JobRun, Tenant
from app.services.job_runtime import execute_job_once
from app.services.operating_agent_intelligence import (
    assess_operating_review,
    default_quality_mode,
    review_profile,
    update_agent_quality_kpis,
)


def test_operating_review_profiles_map_to_intelligence_capabilities():
    assert review_profile("operations").capability == "company_ops"
    assert review_profile("lead_research").capability == "research"
    assert review_profile("daily_reporting").capability == "company_ops"
    assert default_quality_mode("lead_research") == "max"
    assert default_quality_mode("operations") == "balanced"


def test_operating_review_quality_gate_and_plan_are_provider_safe():
    assessment = assess_operating_review(
        review_type="operations",
        evidence={
            "projects": 2,
            "tasks": 7,
            "pending_approvals": 1,
            "active_jobs": 3,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
    )

    assert assessment.passed is True
    assert assessment.score == 100
    assert assessment.capability == "company_ops"
    assert assessment.quality_mode == "balanced"
    assert assessment.plan["planned_ai_calls"] == 2
    assert assessment.plan["executed_ai_calls"] == 0
    assert assessment.plan["provider_execution"] is False
    assert assessment.recommendations


def test_operating_review_quality_gate_fails_on_incomplete_evidence():
    assessment = assess_operating_review(
        review_type="lead_research",
        evidence={
            "revenue_signals": 1,
            "leads": 2,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
    )

    assert assessment.passed is False
    assert assessment.checks["required_evidence_present"] is False
    assert assessment.quality_mode == "max"
    assert assessment.plan["planned_ai_calls"] == 3


def test_agent_quality_kpis_use_rolling_performance_score():
    assessment = assess_operating_review(
        review_type="email_calendar",
        evidence={
            "conversations": 4,
            "upcoming_calendar_events": 2,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
        },
    )
    kpis, score = update_agent_quality_kpis(
        current_kpis={"quality_samples": 2},
        current_success_rate=90,
        assessment=assessment,
    )

    assert score == 93
    assert kpis["quality_samples"] == 3
    assert kpis["quality_engine_connected"] is True
    assert kpis["executed_ai_calls"] == 0
    assert kpis["external_ai_connected"] is False


def test_operating_agent_runtime_returns_quality_verified_intelligence(client, auth_headers):
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        agent = db.scalar(
            select(AIEmployee).where(
                AIEmployee.tenant_id == tenant.id,
                AIEmployee.agent_key == "ak-operations-manager",
            )
        )
        assert agent is not None
        agent.is_active = True
        agent.status = "idle"
        db.flush()

        job = JobRun(
            tenant_id=tenant.id,
            job_key="test.agent-intelligence-runtime",
            handler_key="internal.agent_operational_review",
            name="Quality-verified operations review",
            status="queued",
            queue_name="default",
            idempotency_key="test-agent-intelligence-runtime",
            requires_approval=False,
            max_attempts=1,
            run_metadata={
                "agent_key": "ak-operations-manager",
                "review_type": "operations",
                "quality_mode": "balanced",
                "external_execution": False,
                "external_ai": False,
                "outbound_enabled": False,
            },
        )
        db.add(job)
        db.commit()

        completed = execute_job_once(db, job.id, "test-intelligence-worker")
        assert completed.status == "completed"
        assert completed.result["intelligence"]["quality_passed"] is True
        assert completed.result["intelligence"]["quality_score"] == 100
        assert completed.result["intelligence"]["plan"]["planned_ai_calls"] == 2
        assert completed.result["intelligence"]["plan"]["executed_ai_calls"] == 0
        assert completed.result["external_execution"] is False
        assert completed.result["outbound_enabled"] is False

        db.refresh(agent)
        assert agent.tasks_completed >= 1
        assert agent.success_rate > 0
        assert agent.kpis["quality_engine_connected"] is True
        assert agent.kpis["last_quality_passed"] is True
        assert agent.kpis["executed_ai_calls"] == 0
