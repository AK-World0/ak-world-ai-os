from __future__ import annotations

import socket
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIEmployee,
    ApprovalRequest,
    BuilderProject,
    BuilderRevision,
    MarketingCampaign,
    MarketingContentItem,
    MediaProject,
    MediaProductionPackage,
    AuditEvent,
    CalendarEventMirror,
    CustomerConversation,
    Department,
    HumanEmployee,
    JobRun,
    JobRunEvent,
    JobSchedule,
    KnowledgeSource,
    Project,
    RevenueAccount,
    RevenueFollowUp,
    RevenueLead,
    RevenueOpportunity,
    RevenueProposal,
    RevenueSignal,
    Tenant,
    WorkTask,
    WorkerHeartbeat,
)
from app.services.builder_runtime import BuilderRuntimeError, generate_builder_blueprint
from app.services.marketing_runtime import MarketingRuntimeError, generate_marketing_content_package
from app.services.media_runtime import MediaRuntimeError, generate_media_production_package
from app.services.core_runtime import (
    CoreRuntimeError,
    generate_company_plan,
    generate_customer_reply_draft,
    generate_finance_summary,
)
from app.services.gmail_connector import sync_gmail_connection
from app.services.executive_intelligence import run_executive_cycle
from app.services.google_calendar_connector import sync_google_calendar_connection
from app.services.knowledge_embeddings import KnowledgeEmbeddingError, embed_document_chunks
from app.services.knowledge_ingestion import process_document
from app.services.research_intelligence import ResearchIntelligenceError, run_research_synthesis
from app.services.operating_agent_intelligence import (
    assess_operating_review,
    default_quality_mode,
    update_agent_quality_kpis,
)
from app.services.operating_agent_provider_execution import (
    ProviderAgentExecutionError,
    execute_provider_backed_operating_review,
)

SAFE_HANDLER_KEYS = {
    "companion.reminder",
    "internal.system_snapshot",
    "internal.safe_fail_once",
    "internal.agent_operational_review",
    "internal.workflow_evidence_review",
    "internal.research_synthesis",
    "internal.ai_ceo_review",
    "brain.ingest_document",
    "brain.embed_document",
    "builder.generate_blueprint",
    "marketing.generate_content_package",
    "media.generate_production_package",
    "communication.generate_reply_draft",
    "finance.generate_operating_summary",
    "company.generate_operating_plan",
    "integration.gmail_sync",
    "integration.google_calendar_sync",
}




USER_CONFIGURABLE_HANDLER_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "handler_key": "internal.workflow_evidence_review",
        "display_name": "Governed evidence review",
        "description": "Creates a tenant-scoped operational evidence digest without external actions.",
        "metadata_fields": ["focus"],
        "allowed_focus": ["operations", "revenue", "customer", "executive"],
        "external_execution": False,
    },
    {
        "handler_key": "internal.system_snapshot",
        "display_name": "System snapshot",
        "description": "Captures tenant-scoped workforce, project, task, Company Brain and audit counts.",
        "metadata_fields": [],
        "allowed_focus": [],
        "external_execution": False,
    },
)


class ControlledJobError(RuntimeError):
    pass


@dataclass(frozen=True)
class HandlerResult:
    message: str
    result: dict[str, Any]
    evidence: dict[str, Any]


def utc_now() -> datetime:
    return datetime.now(UTC)


def normalize_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def append_job_event(
    db: Session,
    job: JobRun,
    *,
    event_type: str,
    message: str,
    level: str = "info",
    progress: int | None = None,
    evidence: dict[str, Any] | None = None,
) -> JobRunEvent:
    event = JobRunEvent(
        tenant_id=job.tenant_id,
        job_run_id=job.id,
        event_type=event_type,
        level=level,
        message=message,
        progress=progress,
        evidence=evidence or {},
    )
    db.add(event)
    return event


def ensure_safe_handler(handler_key: str) -> None:
    if handler_key not in SAFE_HANDLER_KEYS:
        raise ValueError(f"Handler '{handler_key}' is not enabled in the controlled worker registry")


def _count(db: Session, model: type[Any], tenant_id: str) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant_id)) or 0)


def run_handler(db: Session, job: JobRun) -> HandlerResult:
    ensure_safe_handler(job.handler_key)
    if job.handler_key == "companion.reminder":
        from app.services.companion_reminders import deliver_reminder
        result=deliver_reminder(db,job)
        return HandlerResult(message="Reminder notification prepared; actual task and device delivery remain separate.",result=result,evidence=result)

    if job.handler_key == "internal.safe_fail_once":
        fail_until_attempt = int(job.run_metadata.get("fail_until_attempt", 1))
        if job.attempt <= fail_until_attempt:
            raise ControlledJobError(f"Controlled validation failure on attempt {job.attempt}")
        return HandlerResult(
            message="Controlled retry validation completed safely.",
            result={"attempt": job.attempt, "external_execution": False, "retry_verified": True},
            evidence={"handler": job.handler_key, "retry_verified": True},
        )


    if job.handler_key == "internal.workflow_evidence_review":
        focus = str(job.run_metadata.get("focus") or "operations").strip().lower()
        allowed_focus = {"operations", "revenue", "customer", "executive"}
        if focus not in allowed_focus:
            raise ControlledJobError(f"Unsupported workflow evidence focus: {focus}")

        def count_status(model: type[Any], field: Any, values: set[str]) -> int:
            return int(
                db.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == job.tenant_id, field.in_(values))
                )
                or 0
            )

        evidence: dict[str, Any] = {
            "focus": focus,
            "generated_at": utc_now().isoformat(),
            "external_execution": False,
            "outbound_enabled": False,
        }
        if focus in {"operations", "executive"}:
            evidence.update({
                "projects": _count(db, Project, job.tenant_id),
                "tasks": _count(db, WorkTask, job.tenant_id),
                "pending_approvals": count_status(ApprovalRequest, ApprovalRequest.status, {"pending"}),
                "active_jobs": count_status(JobRun, JobRun.status, {"queued", "scheduled", "running", "waiting_approval"}),
            })
        if focus in {"revenue", "executive"}:
            evidence.update({
                "revenue_signals": _count(db, RevenueSignal, job.tenant_id),
                "leads": _count(db, RevenueLead, job.tenant_id),
                "accounts": _count(db, RevenueAccount, job.tenant_id),
                "opportunities": _count(db, RevenueOpportunity, job.tenant_id),
                "followups": _count(db, RevenueFollowUp, job.tenant_id),
            })
        if focus in {"customer", "executive"}:
            evidence.update({
                "conversations": _count(db, CustomerConversation, job.tenant_id),
                "upcoming_calendar_events": int(
                    db.scalar(
                        select(func.count())
                        .select_from(CalendarEventMirror)
                        .where(
                            CalendarEventMirror.tenant_id == job.tenant_id,
                            CalendarEventMirror.start_at >= utc_now(),
                        )
                    )
                    or 0
                ),
            })

        return HandlerResult(
            message=f"Governed {focus} workflow evidence review completed.",
            result={"focus": focus, "evidence": evidence, "external_execution": False, "outbound_enabled": False},
            evidence=evidence,
        )

    if job.handler_key == "internal.research_synthesis":
        session_id = str(job.run_metadata.get("research_session_id") or "").strip()
        if not session_id:
            raise ControlledJobError("Research synthesis job is missing research_session_id")
        try:
            result = run_research_synthesis(
                db,
                tenant_id=job.tenant_id,
                session_id=session_id,
                actor_user_id=job.owner_id if job.owner_type == "user" else None,
                idempotency_key=f"{job.idempotency_key}:ai" if job.idempotency_key else f"research-job:{job.id}:ai",
            )
        except ResearchIntelligenceError as exc:
            raise ControlledJobError(f"Research synthesis failed safely: {exc}") from exc
        return HandlerResult(
            message=(
                "Governed live web research and synthesis completed."
                if result.get("web_search_executed")
                else "Governed deep-research synthesis completed from persisted sources."
            ),
            result={**result, "external_execution": False, "outbound_enabled": False},
            evidence={
                "handler": job.handler_key,
                "research_session_id": session_id,
                "source_count": result.get("source_count", 0),
                "citation_count": result.get("citation_count", 0),
                "web_search_executed": bool(result.get("web_search_executed")),
                "web_search_call_count": int(result.get("web_search_call_count") or 0),
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "internal.ai_ceo_review":
        horizon = str(job.run_metadata.get("horizon") or "daily").strip().lower()
        objective = str(
            job.run_metadata.get("objective")
            or "Review company state, identify risks, and prioritize governed next actions."
        ).strip()
        if horizon not in {"daily", "weekly", "monthly", "quarterly"}:
            raise ControlledJobError(f"Unsupported AI CEO planning horizon: {horizon}")
        result = run_executive_cycle(
            db,
            tenant_id=job.tenant_id,
            actor_user_id=job.owner_id if job.owner_type == "user" else None,
            job_id=job.id,
            horizon=horizon,
            objective=objective,
            idempotency_key=f"{job.idempotency_key}:ai" if job.idempotency_key else f"ai-ceo-job:{job.id}:ai",
        )
        return HandlerResult(
            message="AI CEO governed internal company review completed with owner final authority preserved.",
            result={**result, "external_execution": False, "outbound_enabled": False},
            evidence={
                "handler": job.handler_key,
                "executive_plan_id": result.get("executive_plan_id"),
                "observation_count": result.get("observation_count", 0),
                "owner_final_authority": True,
                "external_execution": False,
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "internal.agent_operational_review":
        agent_key = str(job.run_metadata.get("agent_key") or "").strip()
        review_type = str(job.run_metadata.get("review_type") or "").strip()
        if not agent_key or not review_type:
            raise ControlledJobError("Operational review job is missing agent_key or review_type")

        agent = db.scalar(
            select(AIEmployee).where(
                AIEmployee.tenant_id == job.tenant_id,
                AIEmployee.agent_key == agent_key,
                AIEmployee.is_active.is_(True),
            )
        )
        if agent is None:
            raise ControlledJobError("Configured operating agent was not found in this tenant")

        def count_status(model: type[Any], field: Any, values: set[str]) -> int:
            return int(
                db.scalar(
                    select(func.count())
                    .select_from(model)
                    .where(model.tenant_id == job.tenant_id, field.in_(values))
                )
                or 0
            )

        evidence: dict[str, Any] = {
            "agent_key": agent_key,
            "review_type": review_type,
            "external_execution": False,
            "external_ai": False,
            "outbound_enabled": False,
            "generated_at": utc_now().isoformat(),
        }

        if job.run_metadata.get("companion_plan_id"):
            evidence["owner_objective"]=str(job.run_metadata.get("owner_objective") or "")[:2000]
            evidence["project_context"]=[{"name":p.name,"status":p.status,"priority":p.priority,"progress":p.progress}
                for p in db.scalars(select(Project).where(Project.tenant_id==job.tenant_id).order_by(Project.updated_at.desc()).limit(10)).all()]
        if review_type == "operations":
            evidence["projects"] = _count(db, Project, job.tenant_id)
            evidence["tasks"] = _count(db, WorkTask, job.tenant_id)
            evidence["pending_approvals"] = count_status(ApprovalRequest, ApprovalRequest.status, {"pending"})
            evidence["active_jobs"] = count_status(JobRun, JobRun.status, {"queued", "scheduled", "running", "waiting_approval"})
            message = "Internal operations review completed from tenant-scoped project, task, approval and job evidence."
        elif review_type == "lead_research":
            evidence["revenue_signals"] = _count(db, RevenueSignal, job.tenant_id)
            evidence["leads"] = _count(db, RevenueLead, job.tenant_id)
            evidence["brain_sources"] = _count(db, KnowledgeSource, job.tenant_id)
            message = "Internal lead pipeline review completed from existing governed revenue and Company Brain records."
        elif review_type == "sales_crm":
            evidence["accounts"] = _count(db, RevenueAccount, job.tenant_id)
            evidence["opportunities"] = _count(db, RevenueOpportunity, job.tenant_id)
            evidence["followups"] = _count(db, RevenueFollowUp, job.tenant_id)
            evidence["proposals"] = _count(db, RevenueProposal, job.tenant_id)
            message = "Internal sales and CRM review completed from persistent account, opportunity, follow-up and proposal records."
        elif review_type == "email_calendar":
            evidence["conversations"] = _count(db, CustomerConversation, job.tenant_id)
            evidence["upcoming_calendar_events"] = int(
                db.scalar(
                    select(func.count())
                    .select_from(CalendarEventMirror)
                    .where(
                        CalendarEventMirror.tenant_id == job.tenant_id,
                        CalendarEventMirror.start_at >= utc_now(),
                    )
                )
                or 0
            )
            message = "Internal inbox and calendar review completed from read-only synchronized records."
        elif review_type == "daily_reporting":
            evidence["ai_employees"] = _count(db, AIEmployee, job.tenant_id)
            evidence["projects"] = _count(db, Project, job.tenant_id)
            evidence["tasks"] = _count(db, WorkTask, job.tenant_id)
            evidence["leads"] = _count(db, RevenueLead, job.tenant_id)
            evidence["opportunities"] = _count(db, RevenueOpportunity, job.tenant_id)
            evidence["pending_approvals"] = count_status(ApprovalRequest, ApprovalRequest.status, {"pending"})
            evidence["audit_events"] = _count(db, AuditEvent, job.tenant_id)
            message = "Daily internal company evidence report completed without external AI or outbound execution."
        else:
            raise ControlledJobError(f"Unsupported operating review type: {review_type}")

        quality_mode = str(
            job.run_metadata.get("quality_mode")
            or default_quality_mode(review_type)
        ).strip().lower()
        assessment = assess_operating_review(
            review_type=review_type,
            evidence=evidence,
            quality_mode=quality_mode,
        )
        if not assessment.passed:
            failed_checks = [key for key, passed in assessment.checks.items() if not passed]
            raise ControlledJobError(
                "Operational intelligence quality gate failed: "
                + ", ".join(failed_checks)
            )

        tenant = db.get(Tenant, job.tenant_id)
        if tenant is None:
            raise ControlledJobError("Operating review tenant was not found")

        try:
            provider_result = execute_provider_backed_operating_review(
                db,
                tenant=tenant,
                actor_user_id=job.owner_id if job.owner_type == "user" else job.run_metadata.get("requested_by_user_id"),
                job_id=job.id,
                job_attempt=job.attempt,
                agent_key=agent_key,
                review_type=review_type,
                evidence=evidence,
                assessment=assessment,
            )
        except ProviderAgentExecutionError as exc:
            raise ControlledJobError(
                f"Provider-backed Agent Intelligence execution failed: {exc}"
            ) from exc

        provider_metadata = provider_result.public_metadata()
        updated_kpis, rolling_success_rate = update_agent_quality_kpis(
            current_kpis=dict(agent.kpis or {}),
            current_success_rate=agent.success_rate,
            assessment=assessment,
            provider_execution=provider_metadata,
        )
        agent.tasks_completed = int(agent.tasks_completed or 0) + 1
        agent.success_rate = rolling_success_rate
        agent.kpis = updated_kpis
        agent.current_work = (
            f"Last quality-verified internal {review_type.replace('_', ' ')} review "
            f"completed at {utc_now().isoformat()}."
        )
        agent.status = "idle"

        effective_quality_score = int(
            updated_kpis.get("last_quality_score") or assessment.score
        )
        effective_quality_passed = bool(
            updated_kpis.get("last_quality_passed")
        )
        plan_metadata = {
            **assessment.plan,
            "executed_ai_calls": provider_result.executed_ai_calls,
            "provider_execution": provider_result.provider_execution,
            "external_actions": False,
        }
        intelligence = {
            "capability": assessment.capability,
            "quality_mode": assessment.quality_mode,
            "quality_score": effective_quality_score,
            "quality_passed": effective_quality_passed,
            "quality_checks": assessment.checks,
            "execution_mode": (
                "provider_backed_quality_pipeline"
                if provider_result.provider_execution
                else assessment.execution_mode
            ),
            "plan": plan_metadata,
            "provider": provider_metadata,
            "recommendations": list(assessment.recommendations),
            "rolling_agent_success_rate": rolling_success_rate,
        }
        evidence.update(
            {
                "quality_engine_connected": True,
                "quality_score": effective_quality_score,
                "quality_passed": effective_quality_passed,
                "intelligence_capability": assessment.capability,
                "planned_ai_calls": assessment.plan["planned_ai_calls"],
                "executed_ai_calls": provider_result.executed_ai_calls,
                "external_ai": provider_result.provider_execution,
                "provider_execution": provider_result.provider_execution,
                "provider_execution_status": provider_result.status,
            }
        )

        return HandlerResult(
            message=(
                f"{message} Agent Intelligence + Quality Engine verification passed. "
                f"Provider execution status: {provider_result.status}."
            ),
            result={
                "agent_key": agent_key,
                "review_type": review_type,
                "evidence": evidence,
                "intelligence": intelligence,
                "external_execution": False,
                "external_ai": provider_result.provider_execution,
                "outbound_enabled": False,
            },
            evidence=evidence,
        )

    if job.handler_key == "integration.google_calendar_sync":
        connection_id = str(job.run_metadata.get("connection_id") or "").strip()
        if not connection_id:
            raise ControlledJobError("Calendar sync job is missing connection_id")
        result = sync_google_calendar_connection(db, tenant_id=job.tenant_id, connection_id=connection_id, actor_user_id=job.owner_id)
        return HandlerResult(message="Read-only Google Calendar sync completed.", result={"connection_id": connection_id, "sync_run_id": result.sync_run_id, "imported": result.imported, "skipped": result.skipped, "cursor": result.cursor, "external_execution": False, "outbound_enabled": False}, evidence={"handler": job.handler_key, "read_only": True, "outbound_enabled": False})

    if job.handler_key == "communication.generate_reply_draft":
        conversation_id = str(job.run_metadata.get("conversation_id") or "").strip()
        draft_id = str(job.run_metadata.get("reply_draft_id") or "").strip()
        if not conversation_id or not draft_id:
            raise ControlledJobError("Communication job is missing conversation_id or reply_draft_id")
        try:
            result = generate_customer_reply_draft(db, tenant_id=job.tenant_id, conversation_id=conversation_id, draft_id=draft_id, actor_user_id=job.owner_id)
        except CoreRuntimeError as exc:
            raise ControlledJobError(f"Customer reply drafting failed safely: {exc}") from exc
        return HandlerResult(
            message="Governed customer reply draft generated.",
            result={"reply_draft_id": result.resource_id, "ai_execution_id": result.ai_execution_id, "cost_microusd": result.cost_microusd, "outbound_enabled": False},
            evidence={"handler": job.handler_key, "email_sent": False, "message_sent": False, "connector_credentials_accessed": False},
        )

    if job.handler_key == "finance.generate_operating_summary":
        record_id = str(job.run_metadata.get("finance_record_id") or "").strip()
        instruction = str(job.run_metadata.get("instruction") or "Create a governed finance operating summary.")
        if not record_id:
            raise ControlledJobError("Finance job is missing finance_record_id")
        try:
            result = generate_finance_summary(db, tenant_id=job.tenant_id, finance_record_id=record_id, actor_user_id=job.owner_id, instruction=instruction)
        except CoreRuntimeError as exc:
            raise ControlledJobError(f"Finance summary failed safely: {exc}") from exc
        return HandlerResult(
            message="Governed finance operating summary generated.",
            result={"finance_record_id": result.resource_id, "artifact_id": result.artifact_id, "ai_execution_id": result.ai_execution_id, "cost_microusd": result.cost_microusd, "payment_execution": False},
            evidence={"handler": job.handler_key, "payment_captured": False, "refund_created": False, "provider_credentials_accessed": False},
        )

    if job.handler_key == "company.generate_operating_plan":
        cycle_id = str(job.run_metadata.get("operating_cycle_id") or "").strip()
        instruction = str(job.run_metadata.get("instruction") or "Create a governed cross-company operating plan.")
        if not cycle_id:
            raise ControlledJobError("Company job is missing operating_cycle_id")
        try:
            result = generate_company_plan(db, tenant_id=job.tenant_id, operating_cycle_id=cycle_id, actor_user_id=job.owner_id, instruction=instruction)
        except CoreRuntimeError as exc:
            raise ControlledJobError(f"Company operating plan failed safely: {exc}") from exc
        return HandlerResult(
            message="Governed cross-company operating plan generated.",
            result={"operating_cycle_id": result.resource_id, "artifact_id": result.artifact_id, "ai_execution_id": result.ai_execution_id, "cost_microusd": result.cost_microusd, "external_actions": False},
            evidence={"handler": job.handler_key, "external_action_executed": False, "connector_write_performed": False, "payment_action_started": False},
        )

    if job.handler_key == "integration.gmail_sync":
        connection_id = str(job.run_metadata.get("connection_id") or "").strip()
        if not connection_id:
            raise ControlledJobError("Gmail sync job is missing connection_id")
        result = sync_gmail_connection(
            db,
            tenant_id=job.tenant_id,
            connection_id=connection_id,
            actor_user_id=job.owner_id,
        )
        return HandlerResult(
            message="Read-only Gmail incremental sync completed.",
            result={
                "connection_id": connection_id,
                "sync_run_id": result.sync_run_id,
                "imported": result.imported,
                "skipped": result.skipped,
                "failed": result.failed,
                "attachments": result.attachments,
                "cursor": result.cursor,
                "provider_request_count": result.request_count,
                "token_rotated": result.token_rotated,
                "full_sync_fallback": result.full_sync_fallback,
                "external_execution": False,
                "outbound_enabled": False,
            },
            evidence={
                "handler": job.handler_key,
                "connection_id": connection_id,
                "read_only": True,
                "attachment_downloads": False,
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "builder.generate_blueprint":
        project_id = str(job.run_metadata.get("builder_project_id") or "").strip()
        revision_id = str(job.run_metadata.get("builder_revision_id") or "").strip()
        if not project_id or not revision_id:
            raise ControlledJobError(
                "Builder generation job is missing builder_project_id or builder_revision_id"
            )
        project = db.scalar(
            select(BuilderProject).where(
                BuilderProject.id == project_id,
                BuilderProject.tenant_id == job.tenant_id,
            )
        )
        revision = db.scalar(
            select(BuilderRevision).where(
                BuilderRevision.id == revision_id,
                BuilderRevision.tenant_id == job.tenant_id,
                BuilderRevision.builder_project_id == project_id,
            )
        )
        if project is None or revision is None:
            raise ControlledJobError("Builder project or revision was not found")
        try:
            result = generate_builder_blueprint(
                db,
                tenant_id=job.tenant_id,
                project_id=project_id,
                revision_id=revision_id,
                actor_user_id=job.owner_id if job.owner_type == "user" else None,
            )
        except BuilderRuntimeError as exc:
            raise ControlledJobError(str(exc)) from exc
        return HandlerResult(
            message=(
                f"Governed {project.builder_kind} blueprint generated and stored as a private artifact. "
                "No executable source, repository write, preview runtime or deployment was performed."
            ),
            result={
                "builder_project_id": result.project_id,
                "builder_revision_id": result.revision_id,
                "builder_artifact_id": result.artifact_id,
                "ai_execution_id": result.ai_execution_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_tokens": result.total_tokens,
                "cost_microusd": result.cost_microusd,
                "artifact_bytes": result.artifact_bytes,
                "artifact_checksum": result.artifact_checksum,
                "file_count": result.file_count,
                "source_code_generated": False,
                "repository_write": False,
                "preview_execution": False,
                "deployment": False,
                "external_execution": True,
                "outbound_enabled": False,
            },
            evidence={
                "handler": job.handler_key,
                "builder_project_id": result.project_id,
                "builder_revision_id": result.revision_id,
                "builder_artifact_id": result.artifact_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "cost_microusd": result.cost_microusd,
                "artifact_checksum": result.artifact_checksum,
                "content_persisted_in_job_evidence": False,
                "source_code_generated": False,
                "repository_write": False,
                "preview_execution": False,
                "deployment": False,
                "external_execution": True,
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "marketing.generate_content_package":
        campaign_id = str(job.run_metadata.get("marketing_campaign_id") or "").strip()
        content_item_id = str(job.run_metadata.get("marketing_content_item_id") or "").strip()
        if not campaign_id or not content_item_id:
            raise ControlledJobError(
                "Marketing generation job is missing marketing_campaign_id or marketing_content_item_id"
            )
        campaign = db.scalar(
            select(MarketingCampaign).where(
                MarketingCampaign.id == campaign_id,
                MarketingCampaign.tenant_id == job.tenant_id,
            )
        )
        item = db.scalar(
            select(MarketingContentItem).where(
                MarketingContentItem.id == content_item_id,
                MarketingContentItem.tenant_id == job.tenant_id,
                MarketingContentItem.campaign_id == campaign_id,
            )
        )
        if campaign is None or item is None:
            raise ControlledJobError("Marketing campaign or content item was not found")
        try:
            result = generate_marketing_content_package(
                db,
                tenant_id=job.tenant_id,
                campaign_id=campaign_id,
                content_item_id=content_item_id,
                actor_user_id=job.owner_id if job.owner_type == "user" else None,
            )
        except MarketingRuntimeError as exc:
            raise ControlledJobError(str(exc)) from exc
        return HandlerResult(
            message=(
                "Governed marketing content package generated and stored as a private creative artifact. "
                "No publishing, connector write, image/video generation or ad spend was performed."
            ),
            result={
                "marketing_campaign_id": result.campaign_id,
                "marketing_content_item_id": result.content_item_id,
                "creative_artifact_id": result.artifact_id,
                "ai_execution_id": result.ai_execution_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_tokens": result.total_tokens,
                "cost_microusd": result.cost_microusd,
                "artifact_bytes": result.artifact_bytes,
                "artifact_checksum": result.artifact_checksum,
                "content_variant_count": result.content_variant_count,
                "image_generation": False,
                "video_generation": False,
                "external_publish": False,
                "connector_write": False,
                "ad_spend": False,
                "web_search_calls": 0,
                "external_execution": True,
                "outbound_enabled": False,
            },
            evidence={
                "handler": job.handler_key,
                "marketing_campaign_id": result.campaign_id,
                "marketing_content_item_id": result.content_item_id,
                "creative_artifact_id": result.artifact_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "cost_microusd": result.cost_microusd,
                "artifact_checksum": result.artifact_checksum,
                "content_persisted_in_job_evidence": False,
                "image_generation": False,
                "video_generation": False,
                "external_publish": False,
                "connector_write": False,
                "ad_spend": False,
                "external_execution": True,
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "media.generate_production_package":
        media_project_id = str(job.run_metadata.get("media_project_id") or "").strip()
        production_package_id = str(
            job.run_metadata.get("media_production_package_id") or ""
        ).strip()
        if not media_project_id or not production_package_id:
            raise ControlledJobError(
                "Media generation job is missing media_project_id or media_production_package_id"
            )
        project = db.scalar(
            select(MediaProject).where(
                MediaProject.id == media_project_id,
                MediaProject.tenant_id == job.tenant_id,
            )
        )
        package = db.scalar(
            select(MediaProductionPackage).where(
                MediaProductionPackage.id == production_package_id,
                MediaProductionPackage.tenant_id == job.tenant_id,
                MediaProductionPackage.media_project_id == media_project_id,
            )
        )
        if project is None or package is None:
            raise ControlledJobError("Media project or production package was not found")
        try:
            result = generate_media_production_package(
                db,
                tenant_id=job.tenant_id,
                media_project_id=media_project_id,
                production_package_id=production_package_id,
                actor_user_id=job.owner_id if job.owner_type == "user" else None,
            )
        except MediaRuntimeError as exc:
            raise ControlledJobError(str(exc)) from exc
        return HandlerResult(
            message=(
                "Governed video or voice production planning package generated and stored "
                "as a private JSON artifact. No rendering, audio/video generation, voice "
                "synthesis, transcription, voice cloning, command execution, upload or "
                "publishing was performed."
            ),
            result={
                "media_project_id": result.media_project_id,
                "media_production_package_id": result.production_package_id,
                "media_artifact_id": result.artifact_id,
                "ai_execution_id": result.ai_execution_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "total_tokens": result.total_tokens,
                "cost_microusd": result.cost_microusd,
                "artifact_bytes": result.artifact_bytes,
                "artifact_checksum": result.artifact_checksum,
                "scene_count": result.scene_count,
                "video_generation": False,
                "audio_generation": False,
                "voice_synthesis": False,
                "transcription": False,
                "voice_cloning": False,
                "real_person_impersonation": False,
                "command_execution": False,
                "ffmpeg_execution": False,
                "render_execution": False,
                "external_upload": False,
                "publishing": False,
                "web_search_calls": 0,
                "external_execution": True,
                "outbound_enabled": False,
            },
            evidence={
                "handler": job.handler_key,
                "media_project_id": result.media_project_id,
                "media_production_package_id": result.production_package_id,
                "media_artifact_id": result.artifact_id,
                "provider_key": result.provider_key,
                "model_key": result.model_key,
                "cost_microusd": result.cost_microusd,
                "artifact_checksum": result.artifact_checksum,
                "content_persisted_in_job_evidence": False,
                "video_generation": False,
                "audio_generation": False,
                "voice_synthesis": False,
                "transcription": False,
                "voice_cloning": False,
                "real_person_impersonation": False,
                "command_execution": False,
                "ffmpeg_execution": False,
                "render_execution": False,
                "external_upload": False,
                "publishing": False,
                "external_execution": True,
                "outbound_enabled": False,
            },
        )

    if job.handler_key == "brain.ingest_document":
        document_id = str(job.run_metadata.get("document_id") or "").strip()
        if not document_id:
            raise ControlledJobError("Company Brain ingestion job is missing document_id")
        result = process_document(db, tenant_id=job.tenant_id, document_id=document_id)
        settings = get_settings()
        embedding_status = "pending" if settings.brain_embeddings_enabled else "disabled"
        return HandlerResult(
            message="Company Brain document extracted, chunked and indexed for governed retrieval.",
            result={
                "document_id": document_id,
                "extraction_method": result.extraction_method,
                "extracted_characters": result.extracted_characters,
                "chunk_count": result.chunk_count,
                "page_count": result.page_count,
                "external_execution": False,
                "embedding_status": embedding_status,
            },
            evidence={
                "handler": job.handler_key,
                "document_id": document_id,
                "chunk_count": result.chunk_count,
                "content_persisted_in_job_evidence": False,
                "external_execution": False,
                "embedding_status": embedding_status,
            },
        )

    if job.handler_key == "brain.embed_document":
        document_id = str(job.run_metadata.get("document_id") or "").strip()
        if not document_id:
            raise ControlledJobError("Company Brain embedding job is missing document_id")
        force = bool(job.run_metadata.get("force", False))
        try:
            result = embed_document_chunks(
                db,
                tenant_id=job.tenant_id,
                document_id=document_id,
                force=force,
            )
        except KnowledgeEmbeddingError as exc:
            raise ControlledJobError(str(exc)) from exc
        return HandlerResult(
            message="Company Brain semantic embeddings built under governed cost controls.",
            result={
                "document_id": document_id,
                "provider": result.provider,
                "model": result.model,
                "dimensions": result.dimensions,
                "chunk_count": result.chunk_count,
                "embedded_count": result.embedded_count,
                "skipped_count": result.skipped_count,
                "input_tokens": result.input_tokens,
                "provider_request_count": result.request_count,
                "cost_microusd": result.cost_microusd,
                "embedding_status": result.embedding_status,
                "external_execution": True,
                "outbound_enabled": False,
            },
            evidence={
                "handler": job.handler_key,
                "document_id": document_id,
                "provider": result.provider,
                "model": result.model,
                "dimensions": result.dimensions,
                "embedded_count": result.embedded_count,
                "input_tokens": result.input_tokens,
                "provider_request_count": result.request_count,
                "cost_microusd": result.cost_microusd,
                "content_persisted_in_job_evidence": False,
                "external_execution": True,
                "outbound_enabled": False,
            },
        )

    snapshot = {
        "ai_employees": _count(db, AIEmployee, job.tenant_id),
        "departments": _count(db, Department, job.tenant_id),
        "human_employees": _count(db, HumanEmployee, job.tenant_id),
        "projects": _count(db, Project, job.tenant_id),
        "tasks": _count(db, WorkTask, job.tenant_id),
        "brain_sources": _count(db, KnowledgeSource, job.tenant_id),
        "audit_events": _count(db, AuditEvent, job.tenant_id),
    }
    return HandlerResult(
        message="Tenant-scoped internal system snapshot generated.",
        result={"snapshot": snapshot, "generated_at": utc_now().isoformat()},
        evidence={"handler": job.handler_key, "external_execution": False, "counts": snapshot},
    )


def approval_allows_execution(db: Session, job: JobRun) -> bool:
    if not job.requires_approval:
        return True
    if not job.approval_request_id:
        return False
    approval = db.scalar(select(ApprovalRequest).where(ApprovalRequest.id == job.approval_request_id))
    return approval is not None and approval.status == "approved"


def execute_job_once(db: Session, job_id: str, worker_key: str) -> JobRun:
    job = db.scalar(select(JobRun).where(JobRun.id == job_id))
    if job is None:
        raise LookupError("Job run not found")
    now = utc_now()
    if job.status != "queued":
        return job
    if job.next_run_at and normalize_utc(job.next_run_at) > now:
        return job
    if not approval_allows_execution(db, job):
        job.status = "waiting_approval"
        append_job_event(db, job, event_type="approval_wait", level="warning", message="Execution held for approval.")
        db.commit()
        return job

    claim = db.execute(
        update(JobRun)
        .where(JobRun.id == job_id, JobRun.status == "queued")
        .values(
            status="running",
            locked_by=worker_key,
            locked_at=now,
            heartbeat_at=now,
            started_at=job.started_at or now,
            completed_at=None,
            progress=10,
        )
    )
    if claim.rowcount != 1:
        db.rollback()
        current = db.scalar(select(JobRun).where(JobRun.id == job_id))
        if current is None:
            raise LookupError("Job run not found after claim")
        return current
    db.commit()
    job = db.scalar(select(JobRun).where(JobRun.id == job_id))
    if job is None:
        raise LookupError("Job run not found after claim")
    db.refresh(job)
    append_job_event(db, job, event_type="started", message=f"Worker {worker_key} claimed the job.", progress=10)
    db.commit()

    from app.services.companion_work import companion_job_allowed, sync_plan
    if not companion_job_allowed(db,job):
        job.status="cancelled";job.completed_at=utc_now();job.locked_by=None;job.locked_at=None
        append_job_event(db,job,event_type="cancelled",message="Companion plan or owner authorization revoked.")
        sync_plan(db,job);db.commit();return job
    try:
        job.progress = 50
        job.heartbeat_at = utc_now()
        append_job_event(db, job, event_type="progress", message="Controlled handler is running.", progress=50)
        result = run_handler(db, job)
        job.status = "completed"
        job.progress = 100
        job.result = result.result
        job.error_message = None
        job.completed_at = utc_now()
        job.locked_by = None
        job.locked_at = None
        append_job_event(
            db,
            job,
            event_type="completed",
            message=result.message,
            progress=100,
            evidence=result.evidence,
        )
    except Exception as exc:  # worker boundary intentionally records all failures
        job.error_message = str(exc)
        job.locked_by = None
        job.locked_at = None
        if job.attempt < job.max_attempts:
            backoff_seconds = min(300, 5 * (2 ** (job.attempt - 1)))
            job.attempt += 1
            job.status = "scheduled"
            job.progress = 0
            job.next_run_at = utc_now() + timedelta(seconds=backoff_seconds)
            job.last_enqueued_at = None
            append_job_event(
                db,
                job,
                event_type="retry_scheduled",
                level="warning",
                message=f"Attempt failed; retry {job.attempt}/{job.max_attempts} scheduled in {backoff_seconds}s.",
                evidence={"error": str(exc), "backoff_seconds": backoff_seconds},
            )
        else:
            job.status = "failed"
            job.completed_at = utc_now()
            append_job_event(
                db,
                job,
                event_type="failed",
                level="error",
                message="Maximum attempts reached; job failed safely.",
                evidence={"error": str(exc)},
            )
    if not companion_job_allowed(db,job):
        job.status="cancelled";job.completed_at=utc_now();job.next_run_at=None
        job.locked_by=None;job.locked_at=None
        append_job_event(db,job,event_type="cancelled",message="Owner stopped or revoked work during the last phase; no subsequent phase will run.")
    sync_plan(db,job)
    db.commit()
    db.refresh(job)
    return job


def materialize_due_schedules(db: Session, *, now: datetime | None = None) -> list[JobRun]:
    current = now or utc_now()
    schedules = db.scalars(
        select(JobSchedule).where(JobSchedule.enabled.is_(True), JobSchedule.next_run_at <= current)
    ).all()
    created: list[JobRun] = []
    for schedule in schedules:
        occurrence = normalize_utc(schedule.next_run_at)
        idem = f"schedule:{schedule.id}:{int(occurrence.timestamp())}"
        existing = db.scalar(
            select(JobRun).where(JobRun.tenant_id == schedule.tenant_id, JobRun.idempotency_key == idem)
        )
        if existing is None:
            status = "waiting_approval" if schedule.requires_approval else "queued"
            approval: ApprovalRequest | None = None
            if schedule.requires_approval:
                approval = ApprovalRequest(
                    tenant_id=schedule.tenant_id,
                    action_type="job.execute",
                    risk_level="P3",
                    status="pending",
                    title=f"Approve scheduled job: {schedule.name}",
                    summary="A recurring controlled job requires human approval before execution.",
                    evidence={"schedule_id": schedule.id, "handler_key": schedule.handler_key},
                    required_permission="jobs.manage",
                )
                db.add(approval)
                db.flush()
            job = JobRun(
                tenant_id=schedule.tenant_id,
                job_key=f"{schedule.schedule_key}:{int(occurrence.timestamp())}",
                handler_key=schedule.handler_key,
                name=schedule.name,
                status=status,
                queue_name=schedule.queue_name,
                idempotency_key=idem,
                requires_approval=schedule.requires_approval,
                approval_request_id=approval.id if approval else None,
                max_attempts=schedule.max_attempts,
                next_run_at=occurrence,
                run_metadata={**(schedule.job_payload or {}), "schedule_id": schedule.id},
            )
            db.add(job)
            db.flush()
            append_job_event(db, job, event_type="scheduled", message="Recurring schedule materialized this run.")
            created.append(job)
        schedule.last_run_at = occurrence
        next_run = occurrence
        while next_run <= current:
            next_run = next_run + timedelta(seconds=schedule.interval_seconds)
        schedule.next_run_at = next_run
    db.commit()
    return created


def promote_due_jobs(db: Session, *, now: datetime | None = None) -> int:
    current = now or utc_now()
    jobs = db.scalars(
        select(JobRun).where(JobRun.status == "scheduled", JobRun.next_run_at <= current)
    ).all()
    for job in jobs:
        job.status = "queued"
        job.last_enqueued_at = None
        append_job_event(db, job, event_type="queued", message="Scheduled retry/run is ready for a worker.")
    if jobs:
        db.commit()
    return len(jobs)


def upsert_worker_heartbeat(
    db: Session,
    *,
    worker_key: str,
    queue_name: str,
    status: str,
    current_job_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> WorkerHeartbeat:
    item = db.scalar(select(WorkerHeartbeat).where(WorkerHeartbeat.worker_key == worker_key))
    now = utc_now()
    if item is None:
        item = WorkerHeartbeat(worker_key=worker_key, queue_name=queue_name, started_at=now)
        db.add(item)
    item.queue_name = queue_name
    item.status = status
    item.current_job_id = current_job_id
    item.last_seen_at = now
    item.worker_metadata = metadata or {}
    db.commit()
    db.refresh(item)
    return item

