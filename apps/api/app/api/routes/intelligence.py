from __future__ import annotations

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    AIWorkspaceConversation,
    AIWorkspaceMessage,
    ExecutiveObservation,
    ExecutivePlan,
    JobRun,
    ResearchCitation,
    ResearchSession,
    ResearchSource,
)
from app.schemas.intelligence import (
    AIWorkspaceConversationCreate,
    AIWorkspaceConversationRead,
    AIWorkspaceMessageCreate,
    AIWorkspaceMessageRead,
    AIWorkspaceTurnRead,
    AstraRunRead,
    AstraVoiceTranscriptCreate,
    ExecutiveCycleCreate,
    ExecutiveObservationRead,
    ExecutivePlanRead,
    ResearchCitationRead,
    ResearchRunRequest,
    ResearchSessionCreate,
    ResearchSessionRead,
    ResearchSourceCreate,
    ResearchSourceRead,
)
from app.services.ai_gateway import AIGatewayError
from app.services.audit import record_audit_event
from app.services.entitlements import tenant_has_module
from app.services.job_runtime import append_job_event
from app.services.knowledge_retrieval import RetrievalActor
from app.services.research_intelligence import (
    AstraGenerationCancelled,
    ResearchIntelligenceError,
    add_company_brain_sources,
    add_research_source,
    create_conversation,
    execute_workspace_turn,
    research_counts,
)
from app.services.astra_attachments import current_plan_code
from app.services.astra_commercial_policy import (
    AstraPlanLimitError,
    classify_usage_category,
    detect_language,
    ensure_request_available,
    free_service_tier,
    is_heavy_free_request,
    localized_message,
)
from app.services.astra_runs import AstraRunStateError, begin_run, finish_run, read_run, request_cancel
from app.services.astra_quality import should_auto_route_company_brain
from app.services.astra_image_generation import is_explicit_image_generation_request
from app.services.astra_project_memory import (
    bind_project_metadata,
    free_project_decision,
    free_project_gate_message,
    project_for_conversation,
)

router = APIRouter(prefix="/workspaces/{workspace}/intelligence", tags=["intelligence-workspace"])


def _live_web_search_ready() -> bool:
    settings = get_settings()
    return (
        settings.linkup_search_enabled
        or settings.tavily_search_enabled
        or settings.openai_web_search_enabled
    )


def _live_web_search_provider() -> str | None:
    settings = get_settings()
    if settings.linkup_search_enabled:
        return "linkup"
    if settings.tavily_search_enabled:
        return "tavily"
    if settings.openai_web_search_enabled:
        return "openai_web_search"
    return None


def _conversation_read(db: DbSession, item: AIWorkspaceConversation) -> AIWorkspaceConversationRead:
    count = int(
        db.scalar(
            select(func.count()).select_from(AIWorkspaceMessage).where(
                AIWorkspaceMessage.tenant_id == item.tenant_id,
                AIWorkspaceMessage.conversation_id == item.id,
            )
        )
        or 0
    )
    return AIWorkspaceConversationRead(
        id=item.id,
        conversation_key=item.conversation_key,
        title=item.title,
        mode=item.mode,
        status=item.status,
        last_execution_id=item.last_execution_id,
        metadata=dict(item.conversation_metadata or {}),
        message_count=count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _message_read(item: AIWorkspaceMessage) -> AIWorkspaceMessageRead:
    return AIWorkspaceMessageRead(
        id=item.id,
        conversation_id=item.conversation_id,
        role=item.role,
        content=item.content,
        execution_id=item.execution_id,
        metadata=dict(item.message_metadata or {}),
        created_at=item.created_at,
    )


def _research_read(db: DbSession, item: ResearchSession) -> ResearchSessionRead:
    source_count, citation_count = research_counts(db, tenant_id=item.tenant_id, session_id=item.id)
    return ResearchSessionRead(
        id=item.id,
        session_key=item.session_key,
        title=item.title,
        query=item.query,
        status=item.status,
        requested_scope=item.requested_scope,
        job_run_id=item.job_run_id,
        final_execution_id=item.final_execution_id,
        result_summary=item.result_summary,
        source_count=source_count,
        citation_count=citation_count,
        error_message=item.error_message,
        metadata=dict(item.research_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
        completed_at=item.completed_at,
    )


def _source_read(item: ResearchSource) -> ResearchSourceRead:
    return ResearchSourceRead(
        id=item.id,
        research_session_id=item.research_session_id,
        source_type=item.source_type,
        title=item.title,
        url=item.url,
        domain=item.domain,
        snippet=item.snippet,
        trust_score=item.trust_score,
        published_at=item.published_at,
        retrieved_at=item.retrieved_at,
        metadata=dict(item.source_metadata or {}),
        created_at=item.created_at,
    )


def _citation_read(item: ResearchCitation) -> ResearchCitationRead:
    return ResearchCitationRead(
        id=item.id,
        research_session_id=item.research_session_id,
        research_source_id=item.research_source_id,
        execution_id=item.execution_id,
        rank=item.rank,
        claim_key=item.claim_key,
        excerpt=item.excerpt,
        metadata=dict(item.citation_metadata or {}),
        created_at=item.created_at,
    )


def _plan_read(item: ExecutivePlan) -> ExecutivePlanRead:
    return ExecutivePlanRead(
        id=item.id,
        plan_key=item.plan_key,
        title=item.title,
        horizon=item.horizon,
        status=item.status,
        objective=item.objective,
        summary=item.summary,
        priorities=list(item.priorities or []),
        risks=list(item.risks or []),
        decisions=list(item.decisions or []),
        execution_id=item.execution_id,
        metadata=dict(item.plan_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _observation_read(item: ExecutiveObservation) -> ExecutiveObservationRead:
    return ExecutiveObservationRead(
        id=item.id,
        observation_key=item.observation_key,
        observation_type=item.observation_type,
        title=item.title,
        summary=item.summary,
        severity=item.severity,
        status=item.status,
        evidence=dict(item.evidence or {}),
        created_at=item.created_at,
        resolved_at=item.resolved_at,
    )


def _require_research_session(db: DbSession, *, tenant_id: str, session_id: str) -> ResearchSession:
    item = db.scalar(
        select(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.tenant_id == tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Research session not found")
    return item


def _queue_research_job(
    db: DbSession,
    *,
    access: WorkspaceAccess,
    session: ResearchSession,
    idempotency_key: str | None,
) -> JobRun:
    if session.status in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="Research session already has an active run")
    source_count, _ = research_counts(db, tenant_id=session.tenant_id, session_id=session.id)
    if source_count < 1:
        raise HTTPException(status_code=409, detail="Research synthesis requires at least one governed source")
    key = idempotency_key or f"research-synthesis:{session.id}:{uuid4()}"
    existing = db.scalar(
        select(JobRun).where(JobRun.tenant_id == session.tenant_id, JobRun.idempotency_key == key)
    )
    if existing is not None:
        return existing
    job = JobRun(
        tenant_id=session.tenant_id,
        job_key=f"research-synthesis:{session.session_key}",
        handler_key="internal.research_synthesis",
        name=f"Deep research synthesis — {session.title}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=access.user.id,
        queue_name="default",
        idempotency_key=key,
        requires_approval=False,
        max_attempts=1,
        run_metadata={
            "research_session_id": session.id,
            "external_execution": False,
            "web_search_executed": False,
            "outbound_enabled": False,
        },
    )
    db.add(job)
    db.flush()
    append_job_event(
        db,
        job,
        event_type="created",
        message="Governed deep-research synthesis queued from persisted sources.",
        evidence={"research_session_id": session.id, "web_search_executed": False, "outbound_enabled": False},
    )
    session.job_run_id = job.id
    session.status = "queued"
    session.error_message = None
    record_audit_event(
        db,
        tenant_id=session.tenant_id,
        actor_user_id=access.user.id,
        action="research.session.queued",
        resource_type="research_session",
        resource_id=session.id,
        metadata={"job_run_id": job.id, "source_count": source_count, "live_web_search": False},
    )
    db.commit()
    db.refresh(job)
    db.refresh(session)
    return job


@router.get("/capabilities")
def intelligence_capabilities(
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> dict[str, object]:
    del access
    settings = get_settings()
    return {
        "persistent_ai_workspace": True,
        "company_brain_grounding": True,
        "deep_research_synthesis": True,
        "research_source_registry": True,
        "research_citations": True,
        "ai_ceo_internal_orchestration": True,
        "live_web_search": (
            settings.linkup_search_enabled
            or settings.tavily_search_enabled
            or settings.openai_web_search_enabled
        ),
        "live_web_search_status": (
            "active"
            if (
                settings.linkup_search_enabled
                or settings.tavily_search_enabled
                or settings.openai_web_search_enabled
            )
            else "disabled_by_configuration"
        ),
        "live_web_search_provider": _live_web_search_provider(),
        "external_actions": False,
    }


@router.get("/workspace/conversations", response_model=list[AIWorkspaceConversationRead])
def list_conversations(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
    limit: int = Query(default=50, ge=1, le=100),
) -> list[AIWorkspaceConversationRead]:
    items = db.scalars(
        select(AIWorkspaceConversation)
        .where(AIWorkspaceConversation.tenant_id == access.membership.tenant_id)
        .order_by(AIWorkspaceConversation.updated_at.desc())
        .limit(limit)
    ).all()
    return [_conversation_read(db, item) for item in items]


@router.post("/workspace/conversations", response_model=AIWorkspaceConversationRead, status_code=status.HTTP_201_CREATED)
def create_workspace_conversation(
    payload: AIWorkspaceConversationCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> AIWorkspaceConversationRead:
    try:
        conversation_metadata = bind_project_metadata(
            db,
            tenant_id=access.membership.tenant_id,
            project_id=payload.project_id,
            metadata=payload.metadata,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc
    item = create_conversation(
        db,
        tenant_id=access.membership.tenant_id,
        user_id=access.user.id,
        title=payload.title,
        mode=payload.mode,
        metadata=conversation_metadata,
    )
    return _conversation_read(db, item)


@router.get("/workspace/conversations/{conversation_id}/messages", response_model=list[AIWorkspaceMessageRead])
def list_conversation_messages(
    conversation_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
    limit: int = Query(default=100, ge=1, le=300),
) -> list[AIWorkspaceMessageRead]:
    conversation = db.scalar(
        select(AIWorkspaceConversation).where(
            AIWorkspaceConversation.id == conversation_id,
            AIWorkspaceConversation.tenant_id == access.membership.tenant_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    items = db.scalars(
        select(AIWorkspaceMessage)
        .where(
            AIWorkspaceMessage.tenant_id == access.membership.tenant_id,
            AIWorkspaceMessage.conversation_id == conversation.id,
        )
        .order_by(AIWorkspaceMessage.created_at.asc())
        .limit(limit)
    ).all()
    return [_message_read(item) for item in items]


@router.get("/workspace/runs/{run_id}", response_model=AstraRunRead)
def get_workspace_run(
    run_id: str,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> AstraRunRead:
    try:
        state = read_run(
            run_id=run_id,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
        )
    except AstraRunStateError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if state is None:
        raise HTTPException(status_code=404, detail="Astra generation run not found")
    return AstraRunRead.model_validate(state)


@router.post("/workspace/runs/{run_id}/cancel", response_model=AstraRunRead, status_code=status.HTTP_202_ACCEPTED)
def cancel_workspace_run(
    run_id: str,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> AstraRunRead:
    try:
        state = request_cancel(
            run_id=run_id,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
        )
    except AstraRunStateError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if state is None:
        raise HTTPException(status_code=404, detail="Astra generation run not found")
    return AstraRunRead.model_validate(state)


@router.post("/workspace/conversations/{conversation_id}/messages", response_model=AIWorkspaceTurnRead)
def create_conversation_message(
    conversation_id: str,
    payload: AIWorkspaceMessageCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> AIWorkspaceTurnRead:
    conversation = db.scalar(
        select(AIWorkspaceConversation).where(
            AIWorkspaceConversation.id == conversation_id,
            AIWorkspaceConversation.tenant_id == access.membership.tenant_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    auto_company_brain = bool(
        not payload.use_company_brain
        and should_auto_route_company_brain(payload.content)
        and (
            access.user.is_platform_admin
            or (
                tenant_has_module(db, tenant_id=access.membership.tenant_id, module_key="company_brain")
                and "brain.retrieve" in access.permission_codes
            )
        )
    )
    effective_company_brain = bool(payload.use_company_brain or auto_company_brain)
    if effective_company_brain and not access.user.is_platform_admin:
        if not tenant_has_module(db, tenant_id=access.membership.tenant_id, module_key="company_brain"):
            raise HTTPException(status_code=403, detail="Company Brain requires an eligible paid Astra or Business OS plan")
        if "brain.retrieve" not in access.permission_codes:
            raise HTTPException(status_code=403, detail="Missing required permission: brain.retrieve")
    actor = RetrievalActor(
        user_id=access.user.id,
        role_code=access.membership.role.code,
        permission_codes=frozenset(access.permission_codes),
        is_platform_admin=access.user.is_platform_admin,
    )
    language = detect_language(payload.content)

    requested_agent_mode = str(
        payload.metadata.get("agent_mode")
        or "smart"
    ).strip().lower()

    coding_specialist_selected = requested_agent_mode in {
        "coding",
        "coding_quick_fix",
        "coding_build",
        "coding_debug",
        "coding_architect",
        "quick_fix",
        "quickfix",
        "build",
        "debug",
        "review",
        "architect",
    }

    image_generation_requested = bool(
        not coding_specialist_selected
        and (
            payload.metadata.get("image_generation_requested")
            or is_explicit_image_generation_request(
                payload.content
            )
        )
    )
    category = classify_usage_category(
        content=payload.content,
        attachment_ids=payload.attachment_ids,
        image_requested=image_generation_requested,
    )
    try:
        free_snapshot = ensure_request_available(
            db,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            category=category,
            language=language,
        )
    except AstraPlanLimitError as exc:
        raise HTTPException(
            status_code=429,
            detail={
                "code": exc.code,
                "message": exc.message,
                "reset_at": exc.reset_at.isoformat(),
                "usage": exc.snapshot.public_dict(),
            },
        ) from exc
    heavy_free_request = bool(
        (not image_generation_requested)
        and is_heavy_free_request(
            content=payload.content,
            mode=str(payload.metadata.get("agent_mode") or "smart"),
            attachment_count=len(payload.attachment_ids),
            use_company_brain=effective_company_brain,
        )
        and free_snapshot.plan_code == "astra_free"
    )
    project = project_for_conversation(
        db,
        tenant_id=access.membership.tenant_id,
        conversation=conversation,
    )
    project_decision = free_project_decision(
        conversation=conversation,
        project=project,
        free_plan=free_snapshot.plan_code == "astra_free" and not image_generation_requested,
        heavy_request=heavy_free_request,
    )
    if project_decision.gated:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ASTRA_FREE_PROJECT_COMPLETION_REQUIRES_UPGRADE",
                "message": free_project_gate_message(language),
                "usage": free_snapshot.public_dict(),
                "project_id": project_decision.project_id,
            },
        )
    request_metadata = {
        **dict(payload.metadata or {}),
        "astra_language": language,
        "astra_usage_category": category,
        "astra_free_usage_before": free_snapshot.public_dict(),
        "astra_free_service_tier": free_service_tier(free_snapshot),
        "image_generation_requested": image_generation_requested,
        "free_blueprint_only": False,
        "free_project_milestone": project_decision.milestone,
        "free_project_milestone_persisted": project_decision.persisted,
        "astra_project_id": project.id if project is not None else None,
        "company_brain_auto_selected": auto_company_brain,
    }
    run_id = str(request_metadata.get("astra_run_id") or "").strip()
    run_stream_token: str | None = None
    client_turn_id = str(request_metadata.get("client_turn_id") or "").strip() or None
    if client_turn_id and (
        len(client_turn_id) > 120
        or not all(character.isalnum() or character in "-_" for character in client_turn_id)
    ):
        raise HTTPException(status_code=422, detail="Invalid Astra client turn id")
    if run_id:
        if len(run_id) > 120 or not all(character.isalnum() or character in "-_" for character in run_id):
            raise HTTPException(status_code=422, detail="Invalid Astra run id")
        try:
            run_state = begin_run(
                run_id=run_id,
                tenant_id=access.membership.tenant_id,
                user_id=access.user.id,
                plan_code=current_plan_code(db, access.membership.tenant_id),
                mode=str(payload.metadata.get("agent_mode") or "smart"),
                conversation_id=conversation.id,
                client_turn_id=client_turn_id,
            )
            run_stream_token = str(run_state.get("stream_token") or "") or None
            if run_stream_token:
                request_metadata["astra_stream_token"] = run_stream_token
        except AstraRunStateError as exc:
            raise HTTPException(status_code=409, detail={"code": "ASTRA_RUN_ID_COLLISION", "message": str(exc)}) from exc
    try:
        user_message, assistant_message, execution, model, provider = execute_workspace_turn(
            db,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            conversation=conversation,
            content=payload.content,
            actor=actor,
            use_company_brain=effective_company_brain,
            brain_limit=payload.brain_limit,
            idempotency_key=payload.idempotency_key,
            metadata=request_metadata,
            attachment_ids=payload.attachment_ids,
        )
    except AstraGenerationCancelled as exc:
        finish_run(run_id or None, status="cancelled", detail=str(exc), stream_token=run_stream_token)
        raise HTTPException(status_code=409, detail={"code": "ASTRA_RUN_CANCELLED", "message": str(exc)}) from exc
    except ResearchIntelligenceError as exc:
        finish_run(run_id or None, status="failed", detail=str(exc), stream_token=run_stream_token)
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AIGatewayError as exc:
        if free_snapshot.plan_code == "astra_free":
            safe_detail = localized_message(
                language, "capacity_unavailable", reset_at=free_snapshot.reset_at
            )
        else:
            safe_detail = "Astra could not complete this response. No premium usage was deducted; please retry."
        finish_run(run_id or None, status="failed", detail=safe_detail, stream_token=run_stream_token)
        raise HTTPException(status_code=503, detail=safe_detail) from exc
    except Exception as exc:
        finish_run(run_id or None, status="failed", detail="Astra could not complete this run", stream_token=run_stream_token)
        raise
    finish_run(run_id or None, status="completed", stream_token=run_stream_token)
    return AIWorkspaceTurnRead(
        conversation=_conversation_read(db, conversation),
        user_message=_message_read(user_message),
        assistant_message=_message_read(assistant_message),
        execution_id=execution.id,
        provider_key=provider.provider_key,
        model_key=model.model_key,
        cost_microusd=execution.cost_microusd,
        total_tokens=execution.total_tokens,
    )


@router.post("/workspace/conversations/{conversation_id}/voice-transcript", response_model=list[AIWorkspaceMessageRead], status_code=status.HTTP_201_CREATED)
def persist_voice_transcript(
    conversation_id: str,
    payload: AstraVoiceTranscriptCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> list[AIWorkspaceMessageRead]:
    conversation = db.scalar(
        select(AIWorkspaceConversation).where(
            AIWorkspaceConversation.id == conversation_id,
            AIWorkspaceConversation.tenant_id == access.membership.tenant_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    common = {
        "surface": "astra-live-voice",
        "realtime": True,
        "raw_audio_persisted": False,
        **dict(payload.metadata or {}),
    }
    user_message = AIWorkspaceMessage(
        tenant_id=access.membership.tenant_id,
        conversation_id=conversation.id,
        role="user",
        content=payload.user_text.strip(),
        message_metadata=common,
    )
    assistant_message = AIWorkspaceMessage(
        tenant_id=access.membership.tenant_id,
        conversation_id=conversation.id,
        role="assistant",
        content=payload.assistant_text.strip(),
        message_metadata=common,
    )
    db.add_all([user_message, assistant_message])
    conversation.updated_at = func.now()
    db.add(conversation)
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    return [_message_read(user_message), _message_read(assistant_message)]


@router.get("/research/sessions", response_model=list[ResearchSessionRead])
def list_research_sessions(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
    limit: int = Query(default=50, ge=1, le=100),
) -> list[ResearchSessionRead]:
    items = db.scalars(
        select(ResearchSession)
        .where(ResearchSession.tenant_id == access.membership.tenant_id)
        .order_by(ResearchSession.created_at.desc())
        .limit(limit)
    ).all()
    return [_research_read(db, item) for item in items]


@router.post("/research/sessions", response_model=ResearchSessionRead, status_code=status.HTTP_201_CREATED)
def create_research_session(
    payload: ResearchSessionCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> ResearchSessionRead:
    tenant_id = access.membership.tenant_id
    session = ResearchSession(
        tenant_id=tenant_id,
        created_by_user_id=access.user.id,
        session_key=f"research-{uuid4()}",
        title=payload.title.strip(),
        query=payload.query.strip(),
        status="awaiting_sources",
        requested_scope=payload.requested_scope,
        research_metadata={
            **payload.metadata,
            "live_web_search": payload.requested_scope in {"web", "mixed"} and _live_web_search_ready(),
            "live_web_search_status": (
                "queued" if payload.requested_scope in {"web", "mixed"} and _live_web_search_ready()
                else "not_requested" if payload.requested_scope not in {"web", "mixed"}
                else "disabled_by_configuration"
            ),
            "external_actions": False,
        },
    )
    db.add(session)
    db.flush()

    for source in payload.sources:
        if source.source_type != "manual":
            raise HTTPException(status_code=409, detail="Only manual source registration is enabled until a live research provider is activated")
        add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session.id,
            source_type="manual",
            title=source.title,
            url=source.url,
            domain=source.domain,
            snippet=source.snippet,
            trust_score=source.trust_score,
            published_at=source.published_at,
            metadata=source.metadata,
        )

    if payload.include_company_brain:
        if "brain.retrieve" not in access.permission_codes and not access.user.is_platform_admin:
            raise HTTPException(status_code=403, detail="Missing required permission: brain.retrieve")
        actor = RetrievalActor(
            user_id=access.user.id,
            role_code=access.membership.role.code,
            permission_codes=frozenset(access.permission_codes),
            is_platform_admin=access.user.is_platform_admin,
        )
        add_company_brain_sources(
            db,
            tenant_id=tenant_id,
            session_id=session.id,
            actor=actor,
            query=session.query,
            limit=payload.brain_limit,
        )

    source_count, _ = research_counts(db, tenant_id=tenant_id, session_id=session.id)
    session.source_count = source_count
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="research.session.created",
        resource_type="research_session",
        resource_id=session.id,
        metadata={
            "requested_scope": session.requested_scope,
            "source_count": source_count,
            "company_brain_requested": payload.include_company_brain,
            "live_web_search": payload.requested_scope in {"web", "mixed"} and _live_web_search_ready(),
        },
    )
    db.commit()
    db.refresh(session)
    web_ready = payload.requested_scope in {"web", "mixed"} and _live_web_search_ready()
    if payload.queue_when_ready and (source_count > 0 or web_ready):
        _queue_research_job(db, access=access, session=session, idempotency_key=None)
    return _research_read(db, session)


@router.get("/research/sessions/{session_id}", response_model=ResearchSessionRead)
def get_research_session(
    session_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
) -> ResearchSessionRead:
    return _research_read(db, _require_research_session(db, tenant_id=access.membership.tenant_id, session_id=session_id))


@router.get("/research/sessions/{session_id}/sources", response_model=list[ResearchSourceRead])
def list_research_sources(
    session_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
) -> list[ResearchSourceRead]:
    _require_research_session(db, tenant_id=access.membership.tenant_id, session_id=session_id)
    items = db.scalars(
        select(ResearchSource)
        .where(
            ResearchSource.tenant_id == access.membership.tenant_id,
            ResearchSource.research_session_id == session_id,
        )
        .order_by(ResearchSource.trust_score.desc(), ResearchSource.created_at.asc())
    ).all()
    return [_source_read(item) for item in items]


@router.post("/research/sessions/{session_id}/sources", response_model=ResearchSourceRead, status_code=status.HTTP_201_CREATED)
def create_research_source(
    session_id: str,
    payload: ResearchSourceCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> ResearchSourceRead:
    session = _require_research_session(db, tenant_id=access.membership.tenant_id, session_id=session_id)
    if payload.source_type != "manual":
        raise HTTPException(status_code=409, detail="Only manual source registration is enabled until a live research provider is activated")
    item = add_research_source(
        db,
        tenant_id=access.membership.tenant_id,
        session_id=session.id,
        source_type="manual",
        title=payload.title,
        url=payload.url,
        domain=payload.domain,
        snippet=payload.snippet,
        trust_score=payload.trust_score,
        published_at=payload.published_at,
        metadata=payload.metadata,
    )
    source_count, _ = research_counts(db, tenant_id=session.tenant_id, session_id=session.id)
    session.source_count = source_count
    if session.status in {"failed", "completed"}:
        session.status = "awaiting_sources"
    record_audit_event(
        db,
        tenant_id=session.tenant_id,
        actor_user_id=access.user.id,
        action="research.source.created",
        resource_type="research_source",
        resource_id=item.id,
        metadata={"research_session_id": session.id, "source_type": item.source_type, "live_web_search": False},
    )
    db.commit()
    db.refresh(item)
    return _source_read(item)


@router.get("/research/sessions/{session_id}/citations", response_model=list[ResearchCitationRead])
def list_research_citations(
    session_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.usage.view"))],
) -> list[ResearchCitationRead]:
    _require_research_session(db, tenant_id=access.membership.tenant_id, session_id=session_id)
    items = db.scalars(
        select(ResearchCitation)
        .where(
            ResearchCitation.tenant_id == access.membership.tenant_id,
            ResearchCitation.research_session_id == session_id,
        )
        .order_by(ResearchCitation.rank.asc())
    ).all()
    return [_citation_read(item) for item in items]


@router.post("/research/sessions/{session_id}/run", response_model=ResearchSessionRead)
def run_research_session(
    session_id: str,
    payload: ResearchRunRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> ResearchSessionRead:
    session = _require_research_session(db, tenant_id=access.membership.tenant_id, session_id=session_id)
    _queue_research_job(db, access=access, session=session, idempotency_key=payload.idempotency_key)
    return _research_read(db, session)


@router.get("/executive/plans", response_model=list[ExecutivePlanRead])
def list_executive_plans(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
    limit: int = Query(default=30, ge=1, le=100),
) -> list[ExecutivePlanRead]:
    items = db.scalars(
        select(ExecutivePlan)
        .where(ExecutivePlan.tenant_id == access.membership.tenant_id)
        .order_by(ExecutivePlan.created_at.desc())
        .limit(limit)
    ).all()
    return [_plan_read(item) for item in items]


@router.get("/executive/observations", response_model=list[ExecutiveObservationRead])
def list_executive_observations(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ExecutiveObservationRead]:
    items = db.scalars(
        select(ExecutiveObservation)
        .where(ExecutiveObservation.tenant_id == access.membership.tenant_id)
        .order_by(ExecutiveObservation.created_at.desc())
        .limit(limit)
    ).all()
    return [_observation_read(item) for item in items]


@router.post("/executive/cycles", status_code=status.HTTP_202_ACCEPTED)
def queue_executive_cycle(
    payload: ExecutiveCycleCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("ai.execute"))],
) -> dict[str, object]:
    key = payload.idempotency_key or f"ai-ceo-cycle:{payload.horizon}:{uuid4()}"
    existing = db.scalar(
        select(JobRun).where(
            JobRun.tenant_id == access.membership.tenant_id,
            JobRun.idempotency_key == key,
        )
    )
    if existing is not None:
        return {"job_run_id": existing.id, "status": existing.status, "idempotent_reuse": True}
    job = JobRun(
        tenant_id=access.membership.tenant_id,
        job_key=f"ai-ceo-cycle:{payload.horizon}",
        handler_key="internal.ai_ceo_review",
        name=f"AI CEO {payload.horizon} governed company review",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=access.user.id,
        queue_name="default",
        idempotency_key=key,
        requires_approval=False,
        max_attempts=1,
        run_metadata={
            "horizon": payload.horizon,
            "objective": payload.objective,
            "external_execution": False,
            "outbound_enabled": False,
            "owner_final_authority": True,
        },
    )
    db.add(job)
    db.flush()
    append_job_event(
        db,
        job,
        event_type="created",
        message="Governed AI CEO internal review queued. No external action is authorized.",
        evidence={"horizon": payload.horizon, "outbound_enabled": False, "owner_final_authority": True},
    )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="executive.ai_ceo_cycle.queued",
        resource_type="job_run",
        resource_id=job.id,
        metadata={"horizon": payload.horizon, "external_actions": False, "owner_final_authority": True},
    )
    db.commit()
    db.refresh(job)
    return {"job_run_id": job.id, "status": job.status, "idempotent_reuse": False}
