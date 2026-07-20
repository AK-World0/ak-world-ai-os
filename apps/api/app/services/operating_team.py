from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIEmployee, Department, JobSchedule, OrganizationRelation, Tenant
from app.services.operating_agent_provider_execution import provider_agent_execution_enabled


AK_WORLD_OPERATING_TEAM: tuple[dict[str, Any], ...] = (
    {
        "agent_key": "ak-operations-manager",
        "display_name": "Operations Manager",
        "role_title": "AI Operations Manager",
        "department_key": "operations",
        "department_name": "Operations",
        "review_type": "operations",
        "quality_mode": "balanced",
        "schedule_key": "ak-operations-review",
        "schedule_name": "AK World operations review",
        "interval_seconds": 14_400,
        "initial_delay_seconds": 300,
        "skills": ["Operations review", "Project oversight", "Approval monitoring", "Risk escalation"],
        "permission_codes": ["workspace.view", "projects.view", "jobs.view", "approvals.view", "audit.view"],
        "brain_access": ["Business Profile", "Operations", "Policies"],
    },
    {
        "agent_key": "ak-lead-research",
        "display_name": "Lead Research Specialist",
        "role_title": "AI Lead Research Specialist",
        "department_key": "revenue",
        "department_name": "Revenue",
        "review_type": "lead_research",
        "quality_mode": "max",
        "schedule_key": "ak-lead-pipeline-review",
        "schedule_name": "AK World lead pipeline review",
        "interval_seconds": 21_600,
        "initial_delay_seconds": 420,
        "skills": ["Lead pipeline review", "Revenue signal review", "Evidence preparation"],
        "permission_codes": ["workspace.view", "revenue.view", "brain.retrieve", "projects.view"],
        "brain_access": ["Business Profile", "Sales", "Research"],
    },
    {
        "agent_key": "ak-sales-crm",
        "display_name": "Sales & CRM Coordinator",
        "role_title": "AI Sales & CRM Coordinator",
        "department_key": "revenue",
        "department_name": "Revenue",
        "review_type": "sales_crm",
        "quality_mode": "balanced",
        "schedule_key": "ak-sales-crm-review",
        "schedule_name": "AK World sales and CRM review",
        "interval_seconds": 14_400,
        "initial_delay_seconds": 540,
        "skills": ["CRM review", "Follow-up monitoring", "Opportunity tracking", "Proposal oversight"],
        "permission_codes": ["workspace.view", "revenue.view", "projects.view", "approvals.view"],
        "brain_access": ["Business Profile", "Sales", "Client Delivery"],
    },
    {
        "agent_key": "ak-email-calendar",
        "display_name": "Email & Calendar Coordinator",
        "role_title": "AI Email & Calendar Coordinator",
        "department_key": "operations",
        "department_name": "Operations",
        "review_type": "email_calendar",
        "quality_mode": "balanced",
        "schedule_key": "ak-email-calendar-review",
        "schedule_name": "AK World email and calendar review",
        "interval_seconds": 7_200,
        "initial_delay_seconds": 660,
        "skills": ["Inbox review", "Calendar review", "Meeting preparation", "Internal escalation"],
        "permission_codes": ["workspace.view", "inbox.view", "integrations.view", "projects.view"],
        "brain_access": ["Business Profile", "Operations", "Client Delivery"],
    },
    {
        "agent_key": "ak-daily-reporting",
        "display_name": "Daily Reporting Assistant",
        "role_title": "AI Daily Reporting Assistant",
        "department_key": "executive",
        "department_name": "Executive",
        "review_type": "daily_reporting",
        "quality_mode": "max",
        "schedule_key": "ak-daily-company-report",
        "schedule_name": "AK World daily company report",
        "interval_seconds": 86_400,
        "initial_delay_seconds": 900,
        "skills": ["Daily reporting", "KPI evidence", "Exception summary", "Operational briefing"],
        "permission_codes": ["workspace.view", "projects.view", "jobs.view", "revenue.view", "ai.usage.view", "audit.view"],
        "brain_access": ["Business Profile", "Operations", "Sales", "Client Delivery"],
    },
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_department(db: Session, *, tenant_id: str, key: str, name: str) -> Department:
    item = db.scalar(
        select(Department).where(
            Department.tenant_id == tenant_id,
            Department.department_key == key,
        )
    )
    if item is None:
        item = Department(
            tenant_id=tenant_id,
            department_key=key,
            name=name,
            description=f"AK World internal {name.lower()} department.",
            status="healthy",
            goal="Run governed internal operations with clear human accountability.",
            focus="Internal evidence, controlled automation and human-approved escalation.",
            manager_type="unassigned",
            performance=0,
            monthly_budget_cents=0,
            max_autonomy_level=2,
            department_metadata={
                "system_managed": True,
                "scope": "ak_world_internal",
                "external_actions_enabled": False,
            },
            is_active=True,
        )
        db.add(item)
        db.flush()
    return item


def _ensure_department_relation(
    db: Session,
    *,
    tenant_id: str,
    department_id: str,
    agent_id: str,
) -> None:
    existing = db.scalar(
        select(OrganizationRelation).where(
            OrganizationRelation.tenant_id == tenant_id,
            OrganizationRelation.parent_type == "department",
            OrganizationRelation.parent_id == department_id,
            OrganizationRelation.child_type == "agent",
            OrganizationRelation.child_id == agent_id,
            OrganizationRelation.relation_type == "manages",
        )
    )
    if existing is None:
        db.add(
            OrganizationRelation(
                tenant_id=tenant_id,
                parent_type="department",
                parent_id=department_id,
                child_type="agent",
                child_id=agent_id,
                relation_type="manages",
                relation_metadata={"system_managed": True, "scope": "ak_world_internal"},
            )
        )


def ensure_ak_world_operating_team(db: Session, tenant: Tenant) -> tuple[list[AIEmployee], list[JobSchedule]]:
    if tenant.slug != "ak-world":
        raise ValueError("The internal operating team can only be provisioned for the AK World tenant")

    now = utc_now()
    provider_execution_enabled = provider_agent_execution_enabled()
    agents: list[AIEmployee] = []
    schedules: list[JobSchedule] = []

    for definition in AK_WORLD_OPERATING_TEAM:
        department = _ensure_department(
            db,
            tenant_id=tenant.id,
            key=str(definition["department_key"]),
            name=str(definition["department_name"]),
        )

        agent = db.scalar(
            select(AIEmployee).where(
                AIEmployee.tenant_id == tenant.id,
                AIEmployee.agent_key == definition["agent_key"],
            )
        )
        if agent is None:
            agent = AIEmployee(
                tenant_id=tenant.id,
                department_id=department.id,
                agent_key=str(definition["agent_key"]),
                display_name=str(definition["display_name"]),
                role_title=str(definition["role_title"]),
                department=str(definition["department_name"]),
                status="idle",
                current_work=(
                    "Scheduled Agent Intelligence + Quality Engine reviews are active. "
                    + ("Provider-backed reasoning is enabled; outbound actions remain disabled." if provider_execution_enabled else "External AI and outbound actions remain disabled.")
                ),
                skills=list(definition["skills"]),
                tasks_completed=0,
                success_rate=0,
                monthly_cost_cents=0,
                autonomy_level=1,
                permission_codes=list(definition["permission_codes"]),
                brain_access=list(definition["brain_access"]),
                kpis={
                    "operating_profile": str(definition["review_type"]),
                    "automation_mode": "internal_read_only",
                    "intelligence_engine": "agent_quality_engine_v1",
                    "quality_engine_connected": True,
                    "quality_mode": str(definition["quality_mode"]),
                    "provider_activation_ready": True,
                    "provider_execution_enabled": provider_execution_enabled,
                    "external_ai_connected": provider_execution_enabled,
                    "outbound_enabled": False,
                },
                is_active=True,
            )
            db.add(agent)
            db.flush()
        else:
            agent.department_id = department.id
            agent.department = str(definition["department_name"])
            agent.is_active = True
            kpis = dict(agent.kpis or {})
            kpis.update(
                {
                    "operating_profile": str(definition["review_type"]),
                    "automation_mode": "internal_read_only",
                    "intelligence_engine": "agent_quality_engine_v1",
                    "quality_engine_connected": True,
                    "quality_mode": str(definition["quality_mode"]),
                    "provider_activation_ready": True,
                    "provider_execution_enabled": provider_execution_enabled,
                    "external_ai_connected": provider_execution_enabled,
                    "outbound_enabled": False,
                }
            )
            agent.kpis = kpis

        _ensure_department_relation(
            db,
            tenant_id=tenant.id,
            department_id=department.id,
            agent_id=agent.id,
        )

        schedule = db.scalar(
            select(JobSchedule).where(
                JobSchedule.tenant_id == tenant.id,
                JobSchedule.schedule_key == definition["schedule_key"],
            )
        )
        if schedule is None:
            schedule = JobSchedule(
                tenant_id=tenant.id,
                schedule_key=str(definition["schedule_key"]),
                name=str(definition["schedule_name"]),
                handler_key="internal.agent_operational_review",
                queue_name="default",
                interval_seconds=int(definition["interval_seconds"]),
                enabled=True,
                next_run_at=now + timedelta(seconds=int(definition["initial_delay_seconds"])),
                max_attempts=3,
                requires_approval=False,
                job_payload={
                    "agent_key": str(definition["agent_key"]),
                    "review_type": str(definition["review_type"]),
                    "quality_mode": str(definition["quality_mode"]),
                    "external_execution": False,
                    "external_ai": provider_execution_enabled,
                    "outbound_enabled": False,
                },
            )
            db.add(schedule)
            db.flush()
        else:
            schedule.name = str(definition["schedule_name"])
            schedule.handler_key = "internal.agent_operational_review"
            schedule.interval_seconds = int(definition["interval_seconds"])
            schedule.enabled = True
            schedule.requires_approval = False
            payload = dict(schedule.job_payload or {})
            payload.update(
                {
                    "agent_key": str(definition["agent_key"]),
                    "review_type": str(definition["review_type"]),
                    "quality_mode": str(definition["quality_mode"]),
                    "external_execution": False,
                    "external_ai": provider_execution_enabled,
                    "outbound_enabled": False,
                }
            )
            schedule.job_payload = payload

        agents.append(agent)
        schedules.append(schedule)

    db.flush()
    return agents, schedules


def operating_team_status(db: Session, tenant: Tenant) -> dict[str, Any]:
    members: list[dict[str, Any]] = []
    configured = True

    for definition in AK_WORLD_OPERATING_TEAM:
        agent = db.scalar(
            select(AIEmployee).where(
                AIEmployee.tenant_id == tenant.id,
                AIEmployee.agent_key == definition["agent_key"],
            )
        )
        schedule = db.scalar(
            select(JobSchedule).where(
                JobSchedule.tenant_id == tenant.id,
                JobSchedule.schedule_key == definition["schedule_key"],
            )
        )
        if agent is None or schedule is None:
            configured = False

        members.append(
            {
                "agent_key": str(definition["agent_key"]),
                "display_name": agent.display_name if agent else str(definition["display_name"]),
                "role_title": agent.role_title if agent else str(definition["role_title"]),
                "department": agent.department if agent else str(definition["department_name"]),
                "status": agent.status if agent else "not_configured",
                "schedule_key": str(definition["schedule_key"]),
                "schedule_enabled": bool(schedule.enabled) if schedule else False,
                "next_run_at": schedule.next_run_at if schedule else None,
                "last_run_at": schedule.last_run_at if schedule else None,
            }
        )

    return {
        "configured": configured,
        "runtime_mode": "internal_read_only",
        "external_ai_connected": False,
        "outbound_enabled": False,
        "members": members,
    }
