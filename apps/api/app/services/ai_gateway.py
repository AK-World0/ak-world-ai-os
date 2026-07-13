from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AIExecution, AIModelCatalog, AIProvider, AIRoutePolicy, AIUsageLedger, Tenant
from app.services.audit import record_audit_event

SAFE_TASK_TYPES = {"text.safe_analysis", "text.company_brain_analysis"}
ACTIVE_ADAPTERS = {"mock_safe_text"}


class AIGatewayError(RuntimeError):
    pass


@dataclass(frozen=True)
class AdapterResult:
    text: str
    data: dict[str, Any]
    input_tokens: int
    output_tokens: int
    latency_ms: int
    safety_classification: str = "safe_text_only"


class AIAdapter(Protocol):
    def execute(self, *, input_text: str, instruction: str | None, max_output_tokens: int) -> AdapterResult: ...


def utc_now() -> datetime:
    return datetime.now(UTC)


def estimate_tokens(text: str) -> int:
    stripped = text.strip()
    return max(1, (len(stripped) + 3) // 4) if stripped else 0


def calculate_cost_microusd(*, input_tokens: int, output_tokens: int, input_rate_per_1k: int, output_rate_per_1k: int) -> int:
    return int((input_tokens * input_rate_per_1k + 999) // 1000 + (output_tokens * output_rate_per_1k + 999) // 1000)


def _sentences(text: str) -> list[str]:
    return [chunk.strip() for chunk in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if chunk.strip()]


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", text.lower())
    stop = {"the", "and", "for", "with", "this", "that", "from", "have", "will", "your", "into", "about", "are", "was", "were", "been", "has", "had", "but", "not", "you", "our", "their", "they", "them", "can", "could", "should", "would", "what", "when", "where", "which", "who", "how", "then", "than"}
    counts: dict[str, int] = {}
    for word in words:
        if word not in stop:
            counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8]]


class MockSafeTextAdapter:
    def execute(self, *, input_text: str, instruction: str | None, max_output_tokens: int) -> AdapterResult:
        start = time.perf_counter()
        sentences = _sentences(input_text)
        points = sentences[:4] or [input_text.strip()]
        summary = " ".join(sentences[:2] or [input_text.strip()])
        if len(summary) > 700:
            summary = summary[:697].rstrip() + "..."
        lower = input_text.lower()
        flags_map = {
            "urgent": "Urgency language detected",
            "deadline": "Deadline or timing dependency detected",
            "payment": "Financial subject detected; no payment action is allowed",
            "delete": "Destructive-action language detected; execution remains disabled",
            "publish": "Publishing intent detected; approval would be required",
            "password": "Credential-related content detected; avoid storing secrets in prompts",
            "api key": "Credential-related content detected; avoid storing secrets in prompts",
            "client": "Customer/client context detected",
            "risk": "Risk language detected",
        }
        flags = [message for term, message in flags_map.items() if term in lower]
        focus = instruction.strip() if instruction else "Summarize the text and identify attention points."
        lines = ["Safe text analysis", "", f"Summary: {summary}", "", "Key points:"]
        lines.extend(f"- {point[:280]}" for point in points)
        lines.extend(["", "Attention / governance:"])
        lines.extend([f"- {flag}" for flag in flags] or ["- No obvious high-risk action language detected."])
        lines.extend(["", f"Requested analysis focus: {focus}", "", "Execution boundary: analysis only; no external action, message, purchase, publication, deletion or tool call was performed."])
        output = "\n".join(lines)
        max_chars = max_output_tokens * 4
        if len(output) > max_chars:
            output = output[: max(1, max_chars - 3)].rstrip() + "..."
        return AdapterResult(
            text=output,
            data={"summary": summary, "key_points": points, "attention_flags": flags, "keywords": _keywords(input_text), "adapter_mode": "deterministic_internal_validation"},
            input_tokens=estimate_tokens(input_text + (instruction or "")),
            output_tokens=estimate_tokens(output),
            latency_ms=max(1, int((time.perf_counter() - start) * 1000)),
        )


ADAPTERS: dict[str, AIAdapter] = {"mock_safe_text": MockSafeTextAdapter()}


def ensure_ai_catalog(db: Session, tenant: Tenant) -> None:
    specs = [
        ("ak-internal-mock", "AK Internal Safe Text Provider", "mock_safe_text", "active", False, {"purpose": "routing-and-metering-validation", "credentials_required": False}),
        ("openai-adapter", "OpenAI Adapter", "external_http", "disabled", True, {"credentials_required": True, "enabled_in_this_sprint": False}),
        ("anthropic-adapter", "Anthropic Adapter", "external_http", "disabled", True, {"credentials_required": True, "enabled_in_this_sprint": False}),
        ("google-ai-adapter", "Google AI Adapter", "external_http", "disabled", True, {"credentials_required": True, "enabled_in_this_sprint": False}),
    ]
    providers: dict[str, AIProvider] = {}
    for key, name, adapter, status, external, metadata in specs:
        item = db.scalar(select(AIProvider).where(AIProvider.provider_key == key))
        if item is None:
            item = AIProvider(provider_key=key, display_name=name, adapter_type=adapter, status=status, external_execution=external, provider_metadata=metadata)
            db.add(item); db.flush()
        providers[key] = item
    provider = providers["ak-internal-mock"]
    model = db.scalar(select(AIModelCatalog).where(AIModelCatalog.provider_id == provider.id, AIModelCatalog.model_key == "safe-business-text-v1"))
    if model is None:
        model = AIModelCatalog(provider_id=provider.id, model_key="safe-business-text-v1", display_name="Safe Business Text v1", capability_class="fast_low_cost_text", status="active", context_window=16000, max_output_tokens=1200, input_cost_microusd_per_1k=50, output_cost_microusd_per_1k=200, supports_json=True, supports_tools=False, model_metadata={"external_provider": False, "pricing_type": "estimated_internal_compute", "production_quality_model": False})
        db.add(model); db.flush()
    policies = [
        ("text.safe_analysis", False, "safe gateway validation"),
        ("text.company_brain_analysis", True, "permission-aware Company Brain analysis with citations"),
    ]
    for task_type, brain_retrieval, purpose in policies:
        policy = db.scalar(select(AIRoutePolicy).where(AIRoutePolicy.tenant_id == tenant.id, AIRoutePolicy.task_type == task_type))
        if policy is None:
            db.add(AIRoutePolicy(tenant_id=tenant.id, task_type=task_type, capability_class="fast_low_cost_text", primary_model_id=model.id, fallback_model_ids=[], max_input_chars=12000, max_output_tokens=700, max_cost_microusd=5000, enabled=True, policy_metadata={"external_actions": False, "tools": False, "company_brain_retrieval": brain_retrieval, "purpose": purpose}))
        else:
            policy.policy_metadata = {**(policy.policy_metadata or {}), "company_brain_retrieval": brain_retrieval, "purpose": purpose}
    db.flush()


def select_route(db: Session, *, tenant_id: str, task_type: str) -> tuple[AIRoutePolicy, AIModelCatalog, AIProvider]:
    if task_type not in SAFE_TASK_TYPES:
        raise AIGatewayError("Task type is not enabled in the governed AI gateway")
    policy = db.scalar(select(AIRoutePolicy).where(AIRoutePolicy.tenant_id == tenant_id, AIRoutePolicy.task_type == task_type, AIRoutePolicy.enabled.is_(True)))
    if policy is None:
        raise AIGatewayError("No enabled routing policy exists for this task type")
    model = db.scalar(select(AIModelCatalog).where(AIModelCatalog.id == policy.primary_model_id, AIModelCatalog.status == "active"))
    if model is None:
        raise AIGatewayError("The routed model is unavailable")
    provider = db.scalar(select(AIProvider).where(AIProvider.id == model.provider_id, AIProvider.status == "active"))
    if provider is None:
        raise AIGatewayError("The routed provider is unavailable")
    if provider.adapter_type not in ACTIVE_ADAPTERS or provider.adapter_type not in ADAPTERS:
        raise AIGatewayError("The provider adapter is not enabled in this environment")
    if provider.external_execution:
        raise AIGatewayError("External provider execution is disabled in this sprint")
    return policy, model, provider


def execute_safe_text_analysis(db: Session, *, tenant_id: str, user_id: str, task_type: str, input_text: str, instruction: str | None, idempotency_key: str | None, max_output_tokens: int | None, request_metadata: dict[str, Any] | None = None, context_text: str | None = None, context_metadata: dict[str, Any] | None = None, context_output_data: dict[str, Any] | None = None) -> tuple[AIExecution, AIModelCatalog, AIProvider]:
    if idempotency_key:
        existing = db.scalar(select(AIExecution).where(AIExecution.tenant_id == tenant_id, AIExecution.idempotency_key == idempotency_key))
        if existing is not None:
            model = db.get(AIModelCatalog, existing.model_id) if existing.model_id else None
            provider = db.get(AIProvider, existing.provider_id) if existing.provider_id else None
            if model is None or provider is None:
                raise AIGatewayError("Existing idempotent execution is incomplete")
            return existing, model, provider
    policy, model, provider = select_route(db, tenant_id=tenant_id, task_type=task_type)
    normalized = input_text.strip()
    safe_context = (context_text or "").strip()
    adapter_input = normalized
    if safe_context:
        adapter_input = f"USER REQUEST:\n{normalized}\n\nAPPROVED COMPANY BRAIN EVIDENCE:\n{safe_context}"
    if len(adapter_input) > policy.max_input_chars:
        raise AIGatewayError(f"Input plus approved context exceeds routing policy limit of {policy.max_input_chars} characters")
    output_limit = min(max_output_tokens or policy.max_output_tokens, policy.max_output_tokens, model.max_output_tokens)
    estimated_cost = calculate_cost_microusd(input_tokens=estimate_tokens(adapter_input + (instruction or "")), output_tokens=output_limit, input_rate_per_1k=model.input_cost_microusd_per_1k, output_rate_per_1k=model.output_cost_microusd_per_1k)
    if estimated_cost > policy.max_cost_microusd:
        raise AIGatewayError("Estimated request cost exceeds the routing policy ceiling")
    execution = AIExecution(tenant_id=tenant_id, requested_by_user_id=user_id, route_policy_id=policy.id, provider_id=provider.id, model_id=model.id, idempotency_key=idempotency_key, task_type=task_type, status="running", input_hash=hashlib.sha256(normalized.encode("utf-8")).hexdigest(), input_preview=normalized[:317] + ("..." if len(normalized) > 317 else ""), input_characters=len(normalized), safety_classification="safe_text_only", external_actions_allowed=False, execution_metadata={**(request_metadata or {}), "instruction_supplied": bool(instruction), "router_capability_class": policy.capability_class, "external_tools": False, "company_brain_retrieval": bool(safe_context), "company_brain_context_characters": len(safe_context), **(context_metadata or {})}, started_at=utc_now())
    db.add(execution)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback(); raise AIGatewayError("Idempotency key already used") from exc
    try:
        result = ADAPTERS[provider.adapter_type].execute(input_text=adapter_input, instruction=instruction, max_output_tokens=output_limit)
        cost = calculate_cost_microusd(input_tokens=result.input_tokens, output_tokens=result.output_tokens, input_rate_per_1k=model.input_cost_microusd_per_1k, output_rate_per_1k=model.output_cost_microusd_per_1k)
        if cost > policy.max_cost_microusd:
            raise AIGatewayError("Actual metered cost exceeded the route policy ceiling")
        execution.status = "completed"; execution.output_text = result.text; execution.output_data = {**result.data, **(context_output_data or {})}
        execution.input_tokens = result.input_tokens; execution.output_tokens = result.output_tokens; execution.total_tokens = result.input_tokens + result.output_tokens
        execution.cost_microusd = cost; execution.latency_ms = result.latency_ms; execution.safety_classification = result.safety_classification; execution.completed_at = utc_now()
        db.add(AIUsageLedger(tenant_id=tenant_id, execution_id=execution.id, provider_id=provider.id, model_id=model.id, input_tokens=execution.input_tokens, output_tokens=execution.output_tokens, total_tokens=execution.total_tokens, cost_microusd=execution.cost_microusd, cost_type="estimated"))
        record_audit_event(db, tenant_id=tenant_id, actor_user_id=user_id, action="ai.execution.completed", resource_type="ai_execution", resource_id=execution.id, metadata={"task_type": task_type, "provider_key": provider.provider_key, "model_key": model.model_key, "total_tokens": execution.total_tokens, "cost_microusd": execution.cost_microusd, "external_actions": False})
    except Exception as exc:
        execution.status = "failed"; execution.error_message = str(exc); execution.completed_at = utc_now()
        record_audit_event(db, tenant_id=tenant_id, actor_user_id=user_id, action="ai.execution.failed", resource_type="ai_execution", resource_id=execution.id, outcome="failure", metadata={"task_type": task_type, "error": str(exc), "external_actions": False})
        db.commit(); raise
    db.commit(); db.refresh(execution)
    return execution, model, provider


def usage_summary(db: Session, *, tenant_id: str, period_days: int) -> dict[str, Any]:
    since = utc_now() - timedelta(days=period_days)
    row = db.execute(select(func.count(AIExecution.id), func.sum(AIExecution.input_tokens), func.sum(AIExecution.output_tokens), func.sum(AIExecution.total_tokens), func.sum(AIExecution.cost_microusd)).where(AIExecution.tenant_id == tenant_id, AIExecution.created_at >= since)).one()
    successful = int(db.scalar(select(func.count()).select_from(AIExecution).where(AIExecution.tenant_id == tenant_id, AIExecution.created_at >= since, AIExecution.status == "completed")) or 0)
    failed = int(db.scalar(select(func.count()).select_from(AIExecution).where(AIExecution.tenant_id == tenant_id, AIExecution.created_at >= since, AIExecution.status == "failed")) or 0)
    model_rows = db.execute(select(AIModelCatalog.model_key, AIModelCatalog.display_name, func.count(AIUsageLedger.id), func.sum(AIUsageLedger.total_tokens), func.sum(AIUsageLedger.cost_microusd)).join(AIUsageLedger, AIUsageLedger.model_id == AIModelCatalog.id).where(AIUsageLedger.tenant_id == tenant_id, AIUsageLedger.occurred_at >= since).group_by(AIModelCatalog.model_key, AIModelCatalog.display_name).order_by(func.sum(AIUsageLedger.cost_microusd).desc())).all()
    cost = int(row[4] or 0)
    return {"period_days": period_days, "execution_count": int(row[0] or 0), "successful_count": successful, "failed_count": failed, "input_tokens": int(row[1] or 0), "output_tokens": int(row[2] or 0), "total_tokens": int(row[3] or 0), "cost_microusd": cost, "cost_usd": round(cost / 1_000_000, 6), "by_model": [{"model_key": r[0], "model_name": r[1], "execution_count": int(r[2] or 0), "total_tokens": int(r[3] or 0), "cost_microusd": int(r[4] or 0)} for r in model_rows]}
