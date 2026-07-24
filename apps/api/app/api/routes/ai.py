from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import AIExecution, AIModelCatalog, AIProvider, AIRoutePolicy, KnowledgeCitation
from app.schemas.ai import AIExecutionCreate, AIExecutionRead, AIGatewayStatus, AIModelRead, AIProviderRead, AIRoutePolicyRead, AIUsageSummary
from app.services.ai_gateway import AIGatewayError, execute_safe_text_analysis, external_provider_execution_enabled, usage_summary
from app.services.audit import record_audit_event
from app.services.knowledge_retrieval import RetrievalActor, citation_dict, retrieve_chunks

router = APIRouter(prefix="/workspaces/{workspace}/ai", tags=["ai-gateway"])


def serialize_provider(item: AIProvider) -> AIProviderRead:
    return AIProviderRead(id=item.id, provider_key=item.provider_key, display_name=item.display_name, adapter_type=item.adapter_type, status=item.status, external_execution=item.external_execution, metadata=item.provider_metadata)


def serialize_model(item: AIModelCatalog, provider: AIProvider) -> AIModelRead:
    return AIModelRead(id=item.id, provider_id=item.provider_id, provider_key=provider.provider_key, model_key=item.model_key, display_name=item.display_name, capability_class=item.capability_class, status=item.status, context_window=item.context_window, max_output_tokens=item.max_output_tokens, input_cost_microusd_per_1k=item.input_cost_microusd_per_1k, output_cost_microusd_per_1k=item.output_cost_microusd_per_1k, supports_json=item.supports_json, supports_tools=item.supports_tools, metadata=item.model_metadata)


def serialize_route(item: AIRoutePolicy, model: AIModelCatalog) -> AIRoutePolicyRead:
    return AIRoutePolicyRead(id=item.id, task_type=item.task_type, capability_class=item.capability_class, primary_model_id=item.primary_model_id, primary_model_key=model.model_key, fallback_model_ids=item.fallback_model_ids, max_input_chars=item.max_input_chars, max_output_tokens=item.max_output_tokens, max_cost_microusd=item.max_cost_microusd, enabled=item.enabled, metadata=item.policy_metadata)


def serialize_execution(db: Session, item: AIExecution) -> AIExecutionRead:
    provider = db.get(AIProvider, item.provider_id) if item.provider_id else None
    model = db.get(AIModelCatalog, item.model_id) if item.model_id else None
    return AIExecutionRead(id=item.id, task_type=item.task_type, status=item.status, provider_key=provider.provider_key if provider else None, provider_name=provider.display_name if provider else None, model_key=model.model_key if model else None, model_name=model.display_name if model else None, idempotency_key=item.idempotency_key, input_preview=item.input_preview, input_characters=item.input_characters, output_text=item.output_text, output_data=item.output_data, input_tokens=item.input_tokens, output_tokens=item.output_tokens, total_tokens=item.total_tokens, cost_microusd=item.cost_microusd, latency_ms=item.latency_ms, safety_classification=item.safety_classification, external_actions_allowed=item.external_actions_allowed, error_message=item.error_message, metadata=item.execution_metadata, created_at=item.created_at, started_at=item.started_at, completed_at=item.completed_at)


@router.get("/status", response_model=AIGatewayStatus)
def gateway_status(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))]) -> AIGatewayStatus:
    external_enabled = external_provider_execution_enabled(db)
    return AIGatewayStatus(
        gateway_status="external_text_ready" if external_enabled else "safe_internal_only",
        safe_task_types=[
            "text.safe_analysis",
            "text.company_brain_analysis",
            "text.agent_operational_review",
            "text.deep_research",
            "text.executive_analysis",
        ],
        external_provider_execution_enabled=external_enabled,
        provider_count=int(db.scalar(select(func.count()).select_from(AIProvider)) or 0),
        active_provider_count=int(db.scalar(select(func.count()).select_from(AIProvider).where(AIProvider.status == "active")) or 0),
        model_count=int(db.scalar(select(func.count()).select_from(AIModelCatalog)) or 0),
        active_model_count=int(db.scalar(select(func.count()).select_from(AIModelCatalog).where(AIModelCatalog.status == "active")) or 0),
        routing_policy_count=int(db.scalar(select(func.count()).select_from(AIRoutePolicy).where(AIRoutePolicy.tenant_id == access.membership.tenant_id, AIRoutePolicy.enabled.is_(True))) or 0),
        safety_rules=[
            "External model calls are allowed only when the global provider gate and a fully configured primary text provider are both enabled." if external_enabled else "No external provider network call is enabled.",
            "Permission-aware Company Brain retrieval is available only from approved, indexed sources with citations.",
            "Model providers receive text context only; browser actions, messaging, publishing, purchases and destructive tools remain unavailable.",
            "Inputs are stored as a hash and short preview; full prompt persistence is disabled.",
            "Successful executions create provider/model usage ledger records and an audit event. Monetary cost remains unpriced until current provider rates are explicitly configured.",
        ],
    )


@router.get("/providers", response_model=list[AIProviderRead])
def list_providers(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))]) -> list[AIProviderRead]:
    del access
    return [serialize_provider(item) for item in db.scalars(select(AIProvider).order_by(AIProvider.display_name)).all()]


@router.get("/models", response_model=list[AIModelRead])
def list_models(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))]) -> list[AIModelRead]:
    del access
    return [serialize_model(model, provider) for model, provider in db.execute(select(AIModelCatalog, AIProvider).join(AIProvider, AIProvider.id == AIModelCatalog.provider_id).order_by(AIProvider.display_name, AIModelCatalog.display_name)).all()]


@router.get("/routes", response_model=list[AIRoutePolicyRead])
def list_routes(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))]) -> list[AIRoutePolicyRead]:
    return [serialize_route(policy, model) for policy, model in db.execute(select(AIRoutePolicy, AIModelCatalog).join(AIModelCatalog, AIModelCatalog.id == AIRoutePolicy.primary_model_id).where(AIRoutePolicy.tenant_id == access.membership.tenant_id).order_by(AIRoutePolicy.task_type)).all()]


@router.post("/execute", response_model=AIExecutionRead, status_code=status.HTTP_201_CREATED)
def execute(payload: AIExecutionCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))]) -> AIExecutionRead:
    context_text = None
    context_metadata: dict[str, object] = {}
    context_output_data: dict[str, object] = {}
    if payload.task_type == "text.company_brain_analysis":
        if "brain.retrieve" not in access.permission_codes and not access.user.is_platform_admin:
            raise HTTPException(status_code=403, detail="Missing required permission: brain.retrieve")
        query = (payload.brain_query or payload.input_text).strip()
        actor = RetrievalActor(
            user_id=access.user.id,
            role_code=access.membership.role.code,
            permission_codes=frozenset(access.permission_codes),
            is_platform_admin=access.user.is_platform_admin,
        )
        retrieval, ranked = retrieve_chunks(
            db,
            tenant_id=access.membership.tenant_id,
            actor=actor,
            query=query,
            purpose="ai_gateway_context",
            limit=payload.brain_limit,
            source_ids=payload.brain_source_ids,
            persist=True,
        )
        if retrieval is None:
            raise HTTPException(status_code=500, detail="Company Brain retrieval evidence was not created")
        persisted = db.scalars(
            select(KnowledgeCitation)
            .where(KnowledgeCitation.retrieval_id == retrieval.id)
            .order_by(KnowledgeCitation.rank)
        ).all()
        citation_by_rank = {item.rank: item for item in persisted}
        citations = [citation_dict(rank, item, citation_by_rank[rank].id) for rank, item in enumerate(ranked, start=1)]
        if not citations:
            raise HTTPException(status_code=422, detail="No permitted indexed Company Brain evidence matched this request")
        context_text = "\n\n".join(
            f"[{item['rank']}] {item['source_name']} — {item['filename']}"
            + (f" — page {item['page_number']}" if item["page_number"] else "")
            + f"\n{item['excerpt']}"
            for item in citations
        )
        retrieval_metadata = dict(retrieval.retrieval_metadata or {})
        context_metadata = {
            "brain_retrieval_id": retrieval.id,
            "brain_citation_count": len(citations),
            "brain_retrieval_method": retrieval.retrieval_method,
            "brain_full_query_persisted": False,
            "brain_query_embedding_request_count": int(
                retrieval_metadata.get("query_embedding_request_count") or 0
            ),
            "brain_query_embedding_cost_microusd": int(
                retrieval_metadata.get("query_embedding_cost_microusd") or 0
            ),
        }
        context_output_data = {
            "brain_retrieval_id": retrieval.id,
            "brain_citations": citations,
            "brain_retrieval_method": retrieval.retrieval_method,
            "brain_query_embedding_request_count": int(
                retrieval_metadata.get("query_embedding_request_count") or 0
            ),
            "brain_query_embedding_cost_microusd": int(
                retrieval_metadata.get("query_embedding_cost_microusd") or 0
            ),
        }
        record_audit_event(
            db,
            tenant_id=access.membership.tenant_id,
            actor_user_id=access.user.id,
            action="brain.retrieval.injected",
            resource_type="knowledge_retrieval",
            resource_id=retrieval.id,
            metadata={"citation_count": len(citations), "ai_task_type": payload.task_type, "full_query_in_audit": False},
        )
        db.commit()
    try:
        execution, _, _ = execute_safe_text_analysis(
            db,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            task_type=payload.task_type,
            input_text=payload.input_text,
            instruction=payload.instruction,
            idempotency_key=payload.idempotency_key,
            max_output_tokens=payload.max_output_tokens,
            request_metadata={**payload.metadata, "gateway": "provider-neutral-v1", "requested_via": "workspace_api"},
            context_text=context_text,
            context_metadata=context_metadata,
            context_output_data=context_output_data,
        )
    except AIGatewayError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return serialize_execution(db, execution)


@router.get("/executions", response_model=list[AIExecutionRead])
def list_executions(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))], limit: int = Query(default=25, ge=1, le=100), status_filter: str | None = Query(default=None, alias="status")) -> list[AIExecutionRead]:
    statement = select(AIExecution).where(AIExecution.tenant_id == access.membership.tenant_id)
    if status_filter:
        statement = statement.where(AIExecution.status == status_filter)
    return [serialize_execution(db, item) for item in db.scalars(statement.order_by(AIExecution.created_at.desc()).limit(limit)).all()]


@router.get("/executions/{execution_id}", response_model=AIExecutionRead)
def get_execution(execution_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))]) -> AIExecutionRead:
    item = db.scalar(select(AIExecution).where(AIExecution.id == execution_id, AIExecution.tenant_id == access.membership.tenant_id))
    if item is None:
        raise HTTPException(status_code=404, detail="AI execution not found")
    return serialize_execution(db, item)


@router.get("/usage", response_model=AIUsageSummary)
def get_usage(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))], period_days: int = Query(default=30, ge=1, le=366)) -> AIUsageSummary:
    return AIUsageSummary(**usage_summary(db, tenant_id=access.membership.tenant_id, period_days=period_days))
