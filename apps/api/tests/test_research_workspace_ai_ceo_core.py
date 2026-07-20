from __future__ import annotations

from app.models.intelligence import (
    AIWorkspaceConversation,
    AIWorkspaceMessage,
    ExecutiveObservation,
    ExecutivePlan,
    ResearchCitation,
    ResearchSession,
    ResearchSource,
)
from app.schemas.intelligence import (
    AIWorkspaceMessageCreate,
    ResearchSessionCreate,
    ResearchSourceCreate,
)
from app.services.ai_gateway import SAFE_TASK_TYPES
from app.services.executive_intelligence import deterministic_priorities, deterministic_risks
from app.services.job_runtime import SAFE_HANDLER_KEYS


def test_research_and_executive_task_types_are_governed() -> None:
    assert "text.deep_research" in SAFE_TASK_TYPES
    assert "text.executive_analysis" in SAFE_TASK_TYPES


def test_research_and_ai_ceo_handlers_are_system_registered() -> None:
    assert "internal.research_synthesis" in SAFE_HANDLER_KEYS
    assert "internal.ai_ceo_review" in SAFE_HANDLER_KEYS


def test_intelligence_persistence_tables_are_explicit() -> None:
    assert AIWorkspaceConversation.__tablename__ == "ai_workspace_conversations"
    assert AIWorkspaceMessage.__tablename__ == "ai_workspace_messages"
    assert ResearchSession.__tablename__ == "research_sessions"
    assert ResearchSource.__tablename__ == "research_sources"
    assert ResearchCitation.__tablename__ == "research_citations"
    assert ExecutiveObservation.__tablename__ == "executive_observations"
    assert ExecutivePlan.__tablename__ == "executive_plans"


def test_workspace_and_research_schema_bounds() -> None:
    message = AIWorkspaceMessageCreate(content="Analyze this business update")
    assert message.use_company_brain is False
    assert message.brain_limit == 5

    session = ResearchSessionCreate(
        title="Competitor research",
        query="Compare the supplied competitor evidence and identify strategic gaps.",
        sources=[
            ResearchSourceCreate(
                title="Competitor pricing page",
                url="https://example.com/pricing",
                snippet="Public pricing evidence supplied for governed synthesis.",
                trust_score=80,
            )
        ],
    )
    assert session.queue_when_ready is True
    assert session.include_company_brain is True
    assert session.sources[0].source_type == "manual"


def test_ai_ceo_prioritizes_governance_customer_and_operations_risk() -> None:
    evidence = {
        "critical_customer_cases": 2,
        "pending_approvals": 3,
        "failed_jobs": 1,
        "blocked_tasks": 4,
        "sales_followups_due": 5,
        "open_customer_escalations": 1,
        "qualified_leads": 6,
    }
    priorities = deterministic_priorities(evidence)
    risks = deterministic_risks(evidence)

    assert priorities[0]["priority"] == "P1"
    assert priorities[0]["domain"] == "customer_experience"
    assert any(item["domain"] == "governance" for item in priorities)
    assert any(item["domain"] == "operations" for item in priorities)
    assert all(item["external_action"] is False for item in priorities)
    assert any(item["severity"] == "critical" for item in risks)
    assert any(item["severity"] == "high" for item in risks)


def test_ai_ceo_healthy_state_still_produces_a_safe_priority() -> None:
    priorities = deterministic_priorities({})
    assert len(priorities) == 1
    assert priorities[0]["priority"] == "P3"
    assert priorities[0]["external_action"] is False
