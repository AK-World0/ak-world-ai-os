from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    AIEmployee,
    ApprovalRequest,
    AuditEvent,
    CustomerConversation,
    CustomerEscalation,
    Department,
    HumanEmployee,
    JobRun,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSource,
    RevenueFollowUp,
    RevenueLead,
    RevenueMeeting,
    RevenueOpportunity,
    RevenueProposal,
    SupportCase,
    WorkHandoff,
    WorkTask,
)
from app.schemas.command_center import (
    CommandCenterActivity,
    CommandCenterMetric,
    CommandCenterSnapshot,
)


router = APIRouter(prefix="/workspaces/{workspace}/command-center", tags=["command-center"])


def scalar_count(db: DbSession, statement) -> int:
    return int(db.scalar(statement) or 0)


@router.get("", response_model=CommandCenterSnapshot)
def get_command_center(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> CommandCenterSnapshot:
    tenant_id = access.membership.tenant_id
    since = datetime.now(UTC) - timedelta(hours=24)

    pending_approvals = scalar_count(
        db,
        select(func.count(ApprovalRequest.id)).where(
            ApprovalRequest.tenant_id == tenant_id,
            ApprovalRequest.status == "pending",
        ),
    )
    critical_approvals = scalar_count(
        db,
        select(func.count(ApprovalRequest.id)).where(
            ApprovalRequest.tenant_id == tenant_id,
            ApprovalRequest.status == "pending",
            ApprovalRequest.risk_level == "P1",
        ),
    )
    running_jobs = scalar_count(
        db,
        select(func.count(JobRun.id)).where(
            JobRun.tenant_id == tenant_id,
            JobRun.status == "running",
        ),
    )
    queued_jobs = scalar_count(
        db,
        select(func.count(JobRun.id)).where(
            JobRun.tenant_id == tenant_id,
            JobRun.status == "queued",
        ),
    )
    failed_jobs = scalar_count(
        db,
        select(func.count(JobRun.id)).where(
            JobRun.tenant_id == tenant_id,
            JobRun.status == "failed",
        ),
    )
    audit_events_24h = scalar_count(
        db,
        select(func.count(AuditEvent.id)).where(
            AuditEvent.tenant_id == tenant_id,
            AuditEvent.created_at >= since,
        ),
    )
    active_agents = scalar_count(
        db,
        select(func.count(AIEmployee.id)).where(
            AIEmployee.tenant_id == tenant_id,
            AIEmployee.is_active.is_(True),
            AIEmployee.status.in_(["working", "review"]),
        ),
    )
    open_tasks = scalar_count(
        db,
        select(func.count(WorkTask.id)).where(
            WorkTask.tenant_id == tenant_id,
            WorkTask.status.not_in(["done"]),
        ),
    )
    knowledge_sources = scalar_count(
        db,
        select(func.count(KnowledgeSource.id)).where(
            KnowledgeSource.tenant_id == tenant_id,
            KnowledgeSource.status != "archived",
        ),
    )
    indexed_documents = scalar_count(
        db,
        select(func.count(KnowledgeDocument.id)).where(
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeDocument.status == "ready",
        ),
    )
    retrieval_chunks = scalar_count(
        db,
        select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.tenant_id == tenant_id),
    )
    departments = scalar_count(
        db,
        select(func.count(Department.id)).where(
            Department.tenant_id == tenant_id,
            Department.is_active.is_(True),
        ),
    )
    active_humans = scalar_count(
        db,
        select(func.count(HumanEmployee.id)).where(
            HumanEmployee.tenant_id == tenant_id,
            HumanEmployee.is_active.is_(True),
            HumanEmployee.status.not_in(["offline", "leave"]),
        ),
    )
    open_handoffs = scalar_count(
        db,
        select(func.count(WorkHandoff.id)).where(
            WorkHandoff.tenant_id == tenant_id,
            WorkHandoff.status.in_(["pending", "accepted", "in_progress"]),
        ),
    )
    qualified_leads = scalar_count(
        db,
        select(func.count(RevenueLead.id)).where(
            RevenueLead.tenant_id == tenant_id,
            RevenueLead.status.in_(["qualified", "human_review"]),
        ),
    )
    open_opportunities = scalar_count(
        db,
        select(func.count(RevenueOpportunity.id)).where(
            RevenueOpportunity.tenant_id == tenant_id,
            RevenueOpportunity.stage.not_in(["won", "lost"]),
        ),
    )
    pipeline_value_cents = int(
        db.scalar(
            select(func.coalesce(func.sum(RevenueOpportunity.value_cents), 0)).where(
                RevenueOpportunity.tenant_id == tenant_id,
                RevenueOpportunity.stage.not_in(["won", "lost"]),
            )
        )
        or 0
    )
    sales_actions_due = scalar_count(
        db,
        select(func.count(RevenueFollowUp.id)).where(
            RevenueFollowUp.tenant_id == tenant_id,
            RevenueFollowUp.status.in_(["scheduled", "due"]),
            RevenueFollowUp.scheduled_at <= datetime.now(UTC),
        ),
    )
    upcoming_sales_meetings = scalar_count(
        db,
        select(func.count(RevenueMeeting.id)).where(
            RevenueMeeting.tenant_id == tenant_id,
            RevenueMeeting.status.in_(["scheduled", "preparing"]),
            RevenueMeeting.starts_at >= datetime.now(UTC),
        ),
    )
    proposals_in_review = scalar_count(
        db,
        select(func.count(RevenueProposal.id)).where(
            RevenueProposal.tenant_id == tenant_id,
            RevenueProposal.status == "review",
        ),
    )
    open_customer_conversations = scalar_count(
        db,
        select(func.count(CustomerConversation.id)).where(
            CustomerConversation.tenant_id == tenant_id,
            CustomerConversation.status.in_(["open", "pending_customer", "pending_human"]),
        ),
    )
    unread_customer_messages = int(
        db.scalar(
            select(func.coalesce(func.sum(CustomerConversation.unread_count), 0)).where(
                CustomerConversation.tenant_id == tenant_id
            )
        )
        or 0
    )
    critical_customer_cases = scalar_count(
        db,
        select(func.count(SupportCase.id)).where(
            SupportCase.tenant_id == tenant_id,
            SupportCase.status.in_(["new", "open", "in_progress", "waiting_customer", "waiting_approval"]),
            SupportCase.priority == "P1",
        ),
    )
    open_customer_escalations = scalar_count(
        db,
        select(func.count(CustomerEscalation.id)).where(
            CustomerEscalation.tenant_id == tenant_id,
            CustomerEscalation.status.in_(["open", "acknowledged"]),
        ),
    )

    activity_stmt = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == tenant_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(8)
    )
    recent_activity = [
        CommandCenterActivity(
            id=item.id,
            action=item.action,
            resource_type=item.resource_type,
            resource_id=item.resource_id,
            outcome=item.outcome,
            metadata=item.event_metadata,
            created_at=item.created_at,
        )
        for item in db.scalars(activity_stmt).all()
    ]

    system_status = "attention" if critical_approvals or failed_jobs or critical_customer_cases else "healthy"
    metrics = [
        CommandCenterMetric(
            key="pending_approvals",
            label="Pending approvals",
            value=pending_approvals,
            status="critical" if critical_approvals else "normal",
        ),
        CommandCenterMetric(
            key="running_jobs",
            label="Running jobs",
            value=running_jobs,
            status="normal",
        ),
        CommandCenterMetric(
            key="queued_jobs",
            label="Queued jobs",
            value=queued_jobs,
            status="normal",
        ),
        CommandCenterMetric(
            key="audit_events_24h",
            label="Audit events (24h)",
            value=audit_events_24h,
            status="normal",
        ),
        CommandCenterMetric(
            key="active_agents",
            label="Active AI employees",
            value=active_agents,
            status="normal",
        ),
        CommandCenterMetric(
            key="open_tasks",
            label="Open tasks",
            value=open_tasks,
            status="attention" if open_tasks else "normal",
        ),
        CommandCenterMetric(
            key="knowledge_sources",
            label="Company Brain sources",
            value=knowledge_sources,
            status="normal",
        ),
        CommandCenterMetric(
            key="indexed_documents",
            label="Indexed Brain documents",
            value=indexed_documents,
            status="normal",
        ),
        CommandCenterMetric(
            key="retrieval_chunks",
            label="Retrieval-ready chunks",
            value=retrieval_chunks,
            status="normal",
        ),
        CommandCenterMetric(
            key="departments",
            label="Active departments",
            value=departments,
            status="normal",
        ),
        CommandCenterMetric(
            key="active_humans",
            label="Available human workforce",
            value=active_humans,
            status="normal",
        ),
        CommandCenterMetric(
            key="open_handoffs",
            label="Open work handoffs",
            value=open_handoffs,
            status="attention" if open_handoffs else "normal",
        ),
        CommandCenterMetric(
            key="qualified_leads",
            label="Qualified revenue leads",
            value=qualified_leads,
            status="attention" if qualified_leads else "normal",
        ),
        CommandCenterMetric(
            key="open_opportunities",
            label="Open sales opportunities",
            value=open_opportunities,
            status="normal",
        ),
        CommandCenterMetric(
            key="pipeline_value",
            label="Pipeline value (cents)",
            value=pipeline_value_cents,
            status="normal",
        ),
        CommandCenterMetric(
            key="sales_actions_due",
            label="Sales follow-ups due",
            value=sales_actions_due,
            status="attention" if sales_actions_due else "normal",
        ),
        CommandCenterMetric(
            key="upcoming_sales_meetings",
            label="Upcoming sales meetings",
            value=upcoming_sales_meetings,
            status="normal",
        ),
        CommandCenterMetric(
            key="proposals_in_review",
            label="Proposals awaiting approval",
            value=proposals_in_review,
            status="attention" if proposals_in_review else "normal",
        ),
        CommandCenterMetric(
            key="open_customer_conversations",
            label="Open customer conversations",
            value=open_customer_conversations,
            status="attention" if unread_customer_messages else "normal",
        ),
        CommandCenterMetric(
            key="unread_customer_messages",
            label="Unread customer messages",
            value=unread_customer_messages,
            status="attention" if unread_customer_messages else "normal",
        ),
        CommandCenterMetric(
            key="critical_customer_cases",
            label="Critical customer cases",
            value=critical_customer_cases,
            status="critical" if critical_customer_cases else "normal",
        ),
        CommandCenterMetric(
            key="open_customer_escalations",
            label="Open customer escalations",
            value=open_customer_escalations,
            status="attention" if open_customer_escalations else "normal",
        ),
    ]

    tenant = access.membership.tenant
    return CommandCenterSnapshot(
        workspace_id=tenant.id,
        workspace_slug=tenant.slug,
        workspace_name=tenant.name,
        tenant_number=tenant.tenant_number,
        role=access.membership.role.code,
        system_status=system_status,
        pending_approvals=pending_approvals,
        critical_approvals=critical_approvals,
        running_jobs=running_jobs,
        queued_jobs=queued_jobs,
        failed_jobs=failed_jobs,
        audit_events_24h=audit_events_24h,
        metrics=metrics,
        recent_activity=recent_activity,
    )
