from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIExecution,
    AIModelCatalog,
    AIProvider,
    AIReplyDraft,
    ApprovalRequest,
    CompanyActionRequest,
    CompanyOperatingCycle,
    CoreCommunicationRequest,
    CoreRuntimeArtifact,
    CustomerConversation,
    FinancePaymentRequest,
    FinanceRecord,
    JobRun,
    Project,
    RevenueAccount,
)
from app.models.access import utc_now
from app.services.ai_gateway import execute_safe_text_analysis
from app.services.audit import record_audit_event
from app.services.brain_storage import get_brain_storage, normalize_key
from app.services.executive_intelligence import collect_executive_evidence

CORE_RUNTIME_GENERATION_MODE = "remaining_core_v1"


class CoreRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class CoreGenerationResult:
    resource_id: str
    artifact_id: str | None
    ai_execution_id: str
    provider_key: str
    model_key: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_microusd: int
    artifact_bytes: int
    artifact_checksum: str


def _extract_json_object(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    candidates = [stripped]
    candidates.extend(re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.I | re.S))
    first, last = stripped.find("{"), stripped.rfind("}")
    if first >= 0 and last > first:
        candidates.append(stripped[first:last + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, dict):
            return value
    return None


def core_artifact_object_key(*, tenant_id: str, domain: str, resource_id: str, artifact_id: str, filename: str) -> str:
    raw_name = Path(filename.replace("\\", "/")).name
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw_name).lstrip(".-")[:180] or "artifact.json"
    safe_domain = re.sub(r"[^a-zA-Z0-9_-]+", "-", domain)[:60] or "core"
    return normalize_key(
        f"core-runtime-artifacts/tenants/{tenant_id}/{safe_domain}/{resource_id}/{artifact_id}/{safe_name}"
    )


def communication_boundary() -> dict[str, bool]:
    return {
        "email_sent": False,
        "message_sent": False,
        "sms_sent": False,
        "whatsapp_message_sent": False,
        "connector_credentials_accessed": False,
        "webhook_triggered": False,
        "outbound_execution_started": False,
        "human_approval_required_before_delivery": True,
    }


def finance_boundary() -> dict[str, bool]:
    return {
        "payment_created": False,
        "payment_captured": False,
        "refund_created": False,
        "subscription_changed": False,
        "provider_credentials_accessed": False,
        "webhook_triggered": False,
        "external_financial_action_started": False,
        "human_approval_required_before_financial_action": True,
    }


def company_boundary() -> dict[str, bool]:
    return {
        "external_action_executed": False,
        "outbound_message_sent": False,
        "payment_action_started": False,
        "connector_write_performed": False,
        "deployment_started": False,
        "command_executed": False,
        "web_search_used": False,
        "human_approval_required_before_execution": True,
    }


def ensure_communication_runtime_enabled() -> None:
    if not get_settings().customer_communication_runtime_enabled:
        raise CoreRuntimeError("Customer Communication runtime is disabled")


def ensure_communication_ai_enabled() -> None:
    settings = get_settings()
    ensure_communication_runtime_enabled()
    if not settings.customer_communication_ai_drafting_enabled:
        raise CoreRuntimeError("Customer Communication AI drafting is disabled")


def ensure_finance_runtime_enabled() -> None:
    if not get_settings().finance_runtime_enabled:
        raise CoreRuntimeError("Finance runtime is disabled")


def ensure_finance_ai_enabled() -> None:
    settings = get_settings()
    ensure_finance_runtime_enabled()
    if not settings.finance_ai_summary_enabled:
        raise CoreRuntimeError("Finance AI summary is disabled")


def ensure_company_runtime_enabled() -> None:
    if not get_settings().autonomous_company_runtime_enabled:
        raise CoreRuntimeError("Autonomous Company runtime is disabled")


def ensure_company_ai_enabled() -> None:
    settings = get_settings()
    ensure_company_runtime_enabled()
    if not settings.autonomous_company_ai_planning_enabled:
        raise CoreRuntimeError("Autonomous Company AI planning is disabled")


def create_customer_reply_job(db: Session, *, tenant_id: str, conversation_id: str, draft_id: str, actor_user_id: str, idempotency_key: str | None = None) -> JobRun:
    ensure_communication_ai_enabled()
    conversation = db.scalar(select(CustomerConversation).where(CustomerConversation.id == conversation_id, CustomerConversation.tenant_id == tenant_id))
    draft = db.scalar(select(AIReplyDraft).where(AIReplyDraft.id == draft_id, AIReplyDraft.tenant_id == tenant_id, AIReplyDraft.conversation_id == conversation_id))
    if conversation is None or draft is None:
        raise CoreRuntimeError("Conversation or reply draft not found")
    if draft.status not in {"draft", "failed"}:
        raise CoreRuntimeError("Reply draft is not eligible for AI drafting")
    job = JobRun(
        tenant_id=tenant_id,
        job_key="communication.reply_draft",
        handler_key="communication.generate_reply_draft",
        name="Generate governed customer reply draft",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="communication",
        idempotency_key=(f"communication:{conversation_id}:{idempotency_key}" if idempotency_key else f"communication-reply:{draft_id}"),
        requires_approval=False,
        max_attempts=1,
        run_metadata={"conversation_id": conversation_id, "reply_draft_id": draft_id, "external_execution": True, "outbound_enabled": False},
    )
    db.add(job)
    db.flush()
    return job


def generate_customer_reply_draft(db: Session, *, tenant_id: str, conversation_id: str, draft_id: str, actor_user_id: str) -> CoreGenerationResult:
    ensure_communication_ai_enabled()
    settings = get_settings()
    conversation = db.scalar(select(CustomerConversation).where(CustomerConversation.id == conversation_id, CustomerConversation.tenant_id == tenant_id))
    draft = db.scalar(select(AIReplyDraft).where(AIReplyDraft.id == draft_id, AIReplyDraft.tenant_id == tenant_id, AIReplyDraft.conversation_id == conversation_id))
    if conversation is None or draft is None:
        raise CoreRuntimeError("Conversation or reply draft not found")
    prompt = "\n".join([
        f"SUBJECT: {conversation.subject}",
        f"INTENT: {conversation.intent}",
        f"SENTIMENT: {conversation.sentiment}",
        f"PRIORITY: {conversation.priority}",
        f"CURRENT DRAFT: {draft.draft_text}",
    ])
    execution, model, provider = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=actor_user_id,
        task_type="text.customer_reply_draft",
        input_text=prompt,
        instruction=(
            "Return a concise professional reply draft only. Do not send email or messages, access connectors, "
            "trigger webhooks, or claim delivery. Human approval is required before any outbound communication."
        ),
        idempotency_key=f"customer-reply-draft:{draft.id}",
        max_output_tokens=settings.customer_communication_max_output_tokens,
        request_metadata={"conversation_id": conversation.id, "reply_draft_id": draft.id, **communication_boundary()},
        request_cost_ceiling_microusd=settings.customer_communication_max_request_cost_microusd,
    )
    draft.draft_text = (execution.output_text or draft.draft_text).strip()[:20000]
    draft.status = "ready"
    draft.draft_metadata = {**(draft.draft_metadata or {}), "ai_execution_id": execution.id, "provider_key": provider.provider_key, "model_key": model.model_key, "cost_microusd": execution.cost_microusd, "delivery_boundary": communication_boundary()}
    db.commit()
    return CoreGenerationResult(draft.id, None, execution.id, provider.provider_key, model.model_key, execution.input_tokens, execution.output_tokens, execution.total_tokens, execution.cost_microusd, 0, "")


def create_finance_summary_job(db: Session, *, record: FinanceRecord, actor_user_id: str, instruction: str, idempotency_key: str | None = None) -> JobRun:
    ensure_finance_ai_enabled()
    if record.data_classification not in {"public", "internal"}:
        raise CoreRuntimeError("Sensitive finance data is not allowed")
    job = JobRun(
        tenant_id=record.tenant_id,
        job_key="finance.operating_summary",
        handler_key="finance.generate_operating_summary",
        name=f"Generate finance summary: {record.title}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="finance",
        idempotency_key=(f"finance:{record.id}:{idempotency_key}" if idempotency_key else f"finance-summary:{record.id}"),
        requires_approval=False,
        max_attempts=1,
        run_metadata={"finance_record_id": record.id, "instruction": instruction, "external_execution": True, "payment_execution": False},
    )
    db.add(job)
    db.flush()
    return job


def _store_core_artifact(db: Session, *, tenant_id: str, domain: str, resource_id: str, execution: AIExecution, artifact_type: str, name: str, payload: bytes, finance_record_id: str | None = None, operating_cycle_id: str | None = None, metadata: dict[str, Any] | None = None) -> CoreRuntimeArtifact:
    settings = get_settings()
    if len(payload) > settings.core_runtime_max_artifact_bytes:
        raise CoreRuntimeError("Core runtime artifact exceeds configured size limit")
    artifact = CoreRuntimeArtifact(
        tenant_id=tenant_id,
        finance_record_id=finance_record_id,
        operating_cycle_id=operating_cycle_id,
        ai_execution_id=execution.id,
        artifact_key=f"{domain}:{resource_id}:{artifact_type}",
        artifact_type=artifact_type,
        name=name,
        storage_path="pending",
        content_type="application/json",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        status="storing",
        artifact_metadata={"private": True, "external_actions": False, **(metadata or {})},
    )
    db.add(artifact)
    db.flush()
    storage = get_brain_storage()
    key = core_artifact_object_key(tenant_id=tenant_id, domain=domain, resource_id=resource_id, artifact_id=artifact.id, filename=name)
    stored = storage.put_bytes(key, payload, content_type="application/json")
    artifact.storage_path = stored.key
    artifact.status = "ready"
    artifact.artifact_metadata = {**artifact.artifact_metadata, "storage_backend": stored.backend, "storage_etag": stored.etag, "storage_public": False}
    return artifact


def generate_finance_summary(db: Session, *, tenant_id: str, finance_record_id: str, actor_user_id: str, instruction: str) -> CoreGenerationResult:
    ensure_finance_ai_enabled()
    settings = get_settings()
    record = db.scalar(select(FinanceRecord).where(FinanceRecord.id == finance_record_id, FinanceRecord.tenant_id == tenant_id))
    if record is None:
        raise CoreRuntimeError("Finance record not found")
    prompt = json.dumps({"record_type": record.record_type, "title": record.title, "description": record.description, "currency": record.currency, "amount_microunits": record.amount_microunits, "status": record.status}, ensure_ascii=False)
    execution, model, provider = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=actor_user_id,
        task_type="text.finance_operating_summary",
        input_text=prompt,
        instruction=(instruction + " Return JSON with summary, risks, controls, and recommended_internal_actions. Do not create/capture payments, refunds, subscriptions, or webhooks."),
        idempotency_key=f"finance-summary:{record.id}",
        max_output_tokens=settings.finance_max_output_tokens,
        request_metadata={"finance_record_id": record.id, **finance_boundary()},
        request_cost_ceiling_microusd=settings.finance_max_request_cost_microusd,
    )
    parsed = _extract_json_object(execution.output_text or "") or {"summary": (execution.output_text or "")[:5000], "risks": [], "controls": [], "recommended_internal_actions": []}
    package = {"schema_version": "finance-operating-summary-v1", "generation_mode": CORE_RUNTIME_GENERATION_MODE, "finance_record": {"id": record.id, "record_key": record.record_key, "record_type": record.record_type}, "summary": parsed, "execution_boundary": finance_boundary()}
    payload = json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True).encode()
    artifact = _store_core_artifact(db, tenant_id=tenant_id, domain="finance", resource_id=record.id, execution=execution, artifact_type="finance_operating_summary_json", name=f"{record.record_key}-finance-summary.json", payload=payload, finance_record_id=record.id, metadata={"schema_version": "finance-operating-summary-v1", **finance_boundary()})
    record.status = "ready"
    record.record_metadata = {**(record.record_metadata or {}), "ai_execution_id": execution.id, "artifact_id": artifact.id, "cost_microusd": execution.cost_microusd, "execution_boundary": finance_boundary()}
    db.commit()
    return CoreGenerationResult(record.id, artifact.id, execution.id, provider.provider_key, model.model_key, execution.input_tokens, execution.output_tokens, execution.total_tokens, execution.cost_microusd, artifact.byte_size, artifact.checksum)


def create_company_plan_job(db: Session, *, cycle: CompanyOperatingCycle, actor_user_id: str, instruction: str, idempotency_key: str | None = None) -> JobRun:
    ensure_company_ai_enabled()
    if cycle.data_classification not in {"public", "internal"}:
        raise CoreRuntimeError("Sensitive company data is not allowed")
    job = JobRun(
        tenant_id=cycle.tenant_id,
        job_key="company.operating_plan",
        handler_key="company.generate_operating_plan",
        name=f"Generate company operating plan: {cycle.cycle_key}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="company",
        idempotency_key=(f"company:{cycle.id}:{idempotency_key}" if idempotency_key else f"company-plan:{cycle.id}"),
        requires_approval=False,
        max_attempts=1,
        run_metadata={"operating_cycle_id": cycle.id, "instruction": instruction, "external_execution": True, "outbound_enabled": False},
    )
    db.add(job)
    db.flush()
    return job


def generate_company_plan(db: Session, *, tenant_id: str, operating_cycle_id: str, actor_user_id: str, instruction: str) -> CoreGenerationResult:
    ensure_company_ai_enabled()
    settings = get_settings()
    cycle = db.scalar(select(CompanyOperatingCycle).where(CompanyOperatingCycle.id == operating_cycle_id, CompanyOperatingCycle.tenant_id == tenant_id))
    if cycle is None:
        raise CoreRuntimeError("Company operating cycle not found")
    evidence = collect_executive_evidence(db, tenant_id=tenant_id)
    prompt = json.dumps({"horizon": cycle.horizon, "objective": cycle.objective, "evidence": evidence}, ensure_ascii=False)
    execution, model, provider = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=actor_user_id,
        task_type="text.company_operating_plan",
        input_text=prompt,
        instruction=(instruction + " Return JSON with priorities, risks, department_actions, agent_handoffs, approvals_required, and success_metrics. Do not execute any external action."),
        idempotency_key=f"company-operating-plan:{cycle.id}",
        max_output_tokens=settings.autonomous_company_max_output_tokens,
        request_metadata={"operating_cycle_id": cycle.id, **company_boundary()},
        request_cost_ceiling_microusd=settings.autonomous_company_max_request_cost_microusd,
    )
    parsed = _extract_json_object(execution.output_text or "") or {"priorities": [], "risks": [], "department_actions": [], "agent_handoffs": [], "approvals_required": [], "success_metrics": []}
    package = {"schema_version": "company-operating-plan-v1", "generation_mode": CORE_RUNTIME_GENERATION_MODE, "operating_cycle": {"id": cycle.id, "cycle_key": cycle.cycle_key, "horizon": cycle.horizon}, "evidence_snapshot": evidence, "operating_plan": parsed, "execution_boundary": company_boundary()}
    payload = json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True).encode()
    artifact = _store_core_artifact(db, tenant_id=tenant_id, domain="company", resource_id=cycle.id, execution=execution, artifact_type="company_operating_plan_json", name=f"{cycle.cycle_key}-operating-plan.json", payload=payload, operating_cycle_id=cycle.id, metadata={"schema_version": "company-operating-plan-v1", **company_boundary()})
    cycle.status = "ready"
    cycle.evidence_snapshot = evidence
    cycle.operating_plan = parsed
    cycle.ai_execution_id = execution.id
    cycle.completed_at = utc_now()
    cycle.cycle_metadata = {**(cycle.cycle_metadata or {}), "artifact_id": artifact.id, "cost_microusd": execution.cost_microusd, "execution_boundary": company_boundary()}
    db.commit()
    return CoreGenerationResult(cycle.id, artifact.id, execution.id, provider.provider_key, model.model_key, execution.input_tokens, execution.output_tokens, execution.total_tokens, execution.cost_microusd, artifact.byte_size, artifact.checksum)


def validate_linked_account(db: Session, *, tenant_id: str, account_id: str | None) -> None:
    if not account_id:
        return
    if db.scalar(select(RevenueAccount.id).where(RevenueAccount.id == account_id, RevenueAccount.tenant_id == tenant_id)) is None:
        raise CoreRuntimeError("Linked revenue account was not found")
