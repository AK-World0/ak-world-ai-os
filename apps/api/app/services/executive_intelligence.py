from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    AIEmployee,
    ApprovalRequest,
    CustomerConversation,
    CustomerEscalation,
    Department,
    ExecutiveObservation,
    ExecutivePlan,
    HumanEmployee,
    JobRun,
    KnowledgeSource,
    RevenueFollowUp,
    RevenueLead,
    RevenueOpportunity,
    RevenueProposal,
    SupportCase,
    WorkHandoff,
    WorkTask,
)
from app.services.ai_gateway import execute_safe_text_analysis
from app.services.audit import record_audit_event


class ExecutiveIntelligenceError(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def _count(db: Session, model: type[Any], tenant_id: str, *criteria: Any) -> int:
    statement = select(func.count()).select_from(model).where(model.tenant_id == tenant_id)
    for criterion in criteria:
        statement = statement.where(criterion)
    return int(db.scalar(statement) or 0)


def collect_executive_evidence(db: Session, *, tenant_id: str) -> dict[str, Any]:
    return {
        "generated_at": utc_now().isoformat(),
        "pending_approvals": _count(db, ApprovalRequest, tenant_id, ApprovalRequest.status == "pending"),
        "failed_jobs": _count(db, JobRun, tenant_id, JobRun.status == "failed"),
        "active_jobs": _count(db, JobRun, tenant_id, JobRun.status.in_(["queued", "scheduled", "running", "waiting_approval"])),
        "open_tasks": _count(db, WorkTask, tenant_id, WorkTask.status != "done"),
        "blocked_tasks": _count(db, WorkTask, tenant_id, WorkTask.status == "blocked"),
        "active_agents": _count(db, AIEmployee, tenant_id, AIEmployee.is_active.is_(True)),
        "active_departments": _count(db, Department, tenant_id, Department.is_active.is_(True)),
        "active_humans": _count(db, HumanEmployee, tenant_id, HumanEmployee.is_active.is_(True)),
        "open_handoffs": _count(db, WorkHandoff, tenant_id, WorkHandoff.status.in_(["pending", "accepted", "in_progress"])),
        "qualified_leads": _count(db, RevenueLead, tenant_id, RevenueLead.status.in_(["qualified", "human_review"])),
        "open_opportunities": _count(db, RevenueOpportunity, tenant_id, RevenueOpportunity.stage.not_in(["won", "lost"])),
        "sales_followups_due": _count(db, RevenueFollowUp, tenant_id, RevenueFollowUp.status.in_(["scheduled", "due"]), RevenueFollowUp.scheduled_at <= utc_now()),
        "proposals_in_review": _count(db, RevenueProposal, tenant_id, RevenueProposal.status == "review"),
        "open_customer_conversations": _count(db, CustomerConversation, tenant_id, CustomerConversation.status.in_(["open", "pending_customer", "pending_human"])),
        "critical_customer_cases": _count(db, SupportCase, tenant_id, SupportCase.priority == "P1", SupportCase.status.not_in(["resolved", "closed"])),
        "open_customer_escalations": _count(db, CustomerEscalation, tenant_id, CustomerEscalation.status.in_(["open", "acknowledged"])),
        "company_brain_sources": _count(db, KnowledgeSource, tenant_id, KnowledgeSource.status != "archived"),
        "external_execution": False,
        "outbound_enabled": False,
    }


def deterministic_priorities(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    priorities: list[dict[str, Any]] = []
    rules = (
        ("critical_customer_cases", "P1", "Resolve critical customer cases", "customer_experience"),
        ("pending_approvals", "P1", "Review pending approvals", "governance"),
        ("failed_jobs", "P1", "Investigate failed jobs", "operations"),
        ("blocked_tasks", "P2", "Unblock stalled work", "projects"),
        ("sales_followups_due", "P2", "Review sales follow-ups due", "revenue"),
        ("open_customer_escalations", "P2", "Review open customer escalations", "customer_experience"),
        ("qualified_leads", "P3", "Prioritize qualified leads for human-approved next steps", "revenue"),
    )
    for key, priority, title, domain in rules:
        value = int(evidence.get(key) or 0)
        if value > 0:
            priorities.append(
                {
                    "priority": priority,
                    "title": title,
                    "domain": domain,
                    "evidence_key": key,
                    "evidence_value": value,
                    "external_action": False,
                }
            )
    if not priorities:
        priorities.append(
            {
                "priority": "P3",
                "title": "Maintain healthy operating cadence and review growth opportunities",
                "domain": "executive",
                "evidence_key": "system_state",
                "evidence_value": 0,
                "external_action": False,
            }
        )
    return priorities[:8]


def deterministic_risks(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []
    for key, label, severity in (
        ("critical_customer_cases", "Critical customer cases require attention", "critical"),
        ("failed_jobs", "Failed background jobs may indicate operational degradation", "high"),
        ("blocked_tasks", "Blocked tasks may delay project delivery", "medium"),
        ("pending_approvals", "Pending approvals may block governed execution", "medium"),
    ):
        value = int(evidence.get(key) or 0)
        if value:
            risks.append({"risk": label, "severity": severity, "count": value})
    return risks


def _persist_observations(
    db: Session,
    *,
    tenant_id: str,
    cycle_key: str,
    priorities: list[dict[str, Any]],
    risks: list[dict[str, Any]],
) -> list[ExecutiveObservation]:
    observations: list[ExecutiveObservation] = []
    for index, priority in enumerate(priorities, start=1):
        item = ExecutiveObservation(
            tenant_id=tenant_id,
            observation_key=f"{cycle_key}:priority:{index}",
            observation_type="priority_signal",
            title=str(priority["title"]),
            summary=(
                f"{priority['title']} based on {priority['evidence_key']}="
                f"{priority['evidence_value']}. No external action is executed by this observation."
            ),
            severity="attention" if priority["priority"] in {"P1", "P2"} else "info",
            evidence=priority,
        )
        db.add(item)
        observations.append(item)
    for index, risk in enumerate(risks, start=1):
        item = ExecutiveObservation(
            tenant_id=tenant_id,
            observation_key=f"{cycle_key}:risk:{index}",
            observation_type="risk_signal",
            title=str(risk["risk"]),
            summary=f"Detected from tenant-scoped operational evidence. Count: {risk['count']}.",
            severity=str(risk["severity"]),
            evidence=risk,
        )
        db.add(item)
        observations.append(item)
    db.flush()
    return observations


def run_executive_cycle(
    db: Session,
    *,
    tenant_id: str,
    actor_user_id: str | None,
    job_id: str,
    horizon: str,
    objective: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    evidence = collect_executive_evidence(db, tenant_id=tenant_id)
    priorities = deterministic_priorities(evidence)
    risks = deterministic_risks(evidence)
    cycle_key = f"ai-ceo-{job_id}"

    observations = _persist_observations(
        db,
        tenant_id=tenant_id,
        cycle_key=cycle_key,
        priorities=priorities,
        risks=risks,
    )

    prompt = (
        f"EXECUTIVE OBJECTIVE:\n{objective}\n\n"
        f"PLANNING HORIZON: {horizon}\n\n"
        "TENANT-SCOPED COMPANY EVIDENCE:\n"
        + json.dumps(evidence, sort_keys=True, indent=2)
        + "\n\nDETERMINISTIC PRIORITY SIGNALS:\n"
        + json.dumps(priorities, sort_keys=True, indent=2)
        + "\n\nDETERMINISTIC RISK SIGNALS:\n"
        + json.dumps(risks, sort_keys=True, indent=2)
    )

    execution, model, provider = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=actor_user_id,
        task_type="text.executive_analysis",
        input_text=prompt,
        instruction=(
            "Act as the AK World AI CEO / Executive Orchestrator. Produce a concise governed executive brief with: "
            "Company State, Top Priorities, Risks, Decisions Requiring Human Authority, and Next Internal Assignments. "
            "Base the brief only on supplied evidence. Never claim an email, call, payment, publication, deployment, purchase, "
            "calendar write, or other external action occurred. The owner remains final authority for critical decisions."
        ),
        idempotency_key=idempotency_key,
        max_output_tokens=1000,
        request_metadata={
            "surface": "ai-ceo",
            "job_id": job_id,
            "horizon": horizon,
            "observation_count": len(observations),
            "external_actions": False,
            "owner_final_authority": True,
        },
    )

    plan = ExecutivePlan(
        tenant_id=tenant_id,
        created_by_user_id=actor_user_id,
        plan_key=cycle_key,
        title=f"AK World AI CEO {horizon.title()} Operating Plan",
        horizon=horizon,
        status="ready_for_review",
        objective=objective,
        summary=execution.output_text or "Executive analysis completed.",
        priorities=priorities,
        risks=risks,
        decisions=[
            {
                "decision": "Critical external or irreversible actions require owner/admin approval",
                "authority": "human",
                "status": "policy_enforced",
            }
        ],
        execution_id=execution.id,
        plan_metadata={
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "cost_microusd": execution.cost_microusd,
            "total_tokens": execution.total_tokens,
            "observation_ids": [item.id for item in observations],
            "evidence": evidence,
            "external_actions": False,
            "owner_final_authority": True,
        },
    )
    db.add(plan)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="executive.ai_ceo_cycle.completed",
        resource_type="executive_plan",
        resource_id=plan.id,
        metadata={
            "job_id": job_id,
            "horizon": horizon,
            "execution_id": execution.id,
            "priority_count": len(priorities),
            "risk_count": len(risks),
            "cost_microusd": execution.cost_microusd,
            "provider_key": provider.provider_key,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(plan)
    return {
        "executive_plan_id": plan.id,
        "execution_id": execution.id,
        "observation_count": len(observations),
        "priority_count": len(priorities),
        "risk_count": len(risks),
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "cost_microusd": execution.cost_microusd,
        "total_tokens": execution.total_tokens,
        "external_ai": provider.external_execution,
        "external_execution": False,
        "outbound_enabled": False,
        "owner_final_authority": True,
    }
