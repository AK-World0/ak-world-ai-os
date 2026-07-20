from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    AIWorkspaceConversation,
    AIWorkspaceMessage,
    KnowledgeCitation,
    ResearchCitation,
    ResearchSession,
    ResearchSource,
)
from app.services.ai_gateway import execute_safe_text_analysis
from app.services.audit import record_audit_event
from app.services.knowledge_retrieval import RetrievalActor, citation_dict, retrieve_chunks


class ResearchIntelligenceError(RuntimeError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def _content_hash(*parts: str) -> str:
    normalized = "\n".join(part.strip() for part in parts if part).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    return parsed.netloc.lower() or None


def create_conversation(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    title: str,
    mode: str,
    metadata: dict[str, Any] | None = None,
) -> AIWorkspaceConversation:
    stamp = utc_now().strftime("%Y%m%d%H%M%S%f")
    item = AIWorkspaceConversation(
        tenant_id=tenant_id,
        created_by_user_id=user_id,
        conversation_key=f"conversation-{stamp}",
        title=title.strip(),
        mode=mode,
        status="active",
        conversation_metadata={
            **(metadata or {}),
            "external_actions": False,
            "persistent_history": True,
        },
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="ai_workspace.conversation.created",
        resource_type="ai_workspace_conversation",
        resource_id=item.id,
        metadata={"mode": mode, "external_actions": False},
    )
    db.commit()
    db.refresh(item)
    return item


def _conversation_history(db: Session, *, tenant_id: str, conversation_id: str, limit: int = 8) -> str:
    rows = list(
        db.scalars(
            select(AIWorkspaceMessage)
            .where(
                AIWorkspaceMessage.tenant_id == tenant_id,
                AIWorkspaceMessage.conversation_id == conversation_id,
            )
            .order_by(AIWorkspaceMessage.created_at.desc())
            .limit(limit)
        ).all()
    )
    rows.reverse()
    rendered = []
    for item in rows:
        role = "USER" if item.role == "user" else "ASSISTANT"
        rendered.append(f"{role}: {item.content}")
    combined = "\n\n".join(rendered)
    return combined[-4000:]


def execute_workspace_turn(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation: AIWorkspaceConversation,
    content: str,
    actor: RetrievalActor,
    use_company_brain: bool,
    brain_limit: int,
    idempotency_key: str | None,
    metadata: dict[str, Any] | None = None,
) -> tuple[AIWorkspaceMessage, AIWorkspaceMessage, Any, Any, Any]:
    if conversation.tenant_id != tenant_id:
        raise ResearchIntelligenceError("Conversation does not belong to this tenant")
    if conversation.status != "active":
        raise ResearchIntelligenceError("Conversation is not active")

    history = _conversation_history(db, tenant_id=tenant_id, conversation_id=conversation.id)
    user_message = AIWorkspaceMessage(
        tenant_id=tenant_id,
        conversation_id=conversation.id,
        role="user",
        content=content.strip(),
        message_metadata={**(metadata or {}), "company_brain_requested": use_company_brain},
    )
    db.add(user_message)
    db.flush()

    input_text = (
        "Continue this governed AK World Intelligence conversation. Use the conversation history only as context, "
        "and do not claim any external action occurred.\n\n"
        f"CONVERSATION HISTORY:\n{history}\n\nCURRENT USER REQUEST:\n{content.strip()}"
    )

    context_text: str | None = None
    context_metadata: dict[str, Any] = {}
    context_output_data: dict[str, Any] = {}
    task_type = "text.safe_analysis"
    if use_company_brain:
        retrieval, ranked = retrieve_chunks(
            db,
            tenant_id=tenant_id,
            actor=actor,
            query=content.strip(),
            purpose="ai_workspace_conversation",
            limit=brain_limit,
            persist=True,
        )
        if retrieval is not None and ranked:
            persisted = db.scalars(
                select(KnowledgeCitation)
                .where(KnowledgeCitation.retrieval_id == retrieval.id)
                .order_by(KnowledgeCitation.rank)
            ).all()
            citation_by_rank = {item.rank: item for item in persisted}
            citations = [
                citation_dict(rank, item, citation_by_rank[rank].id)
                for rank, item in enumerate(ranked, start=1)
                if rank in citation_by_rank
            ]
            context_text = "\n\n".join(
                f"[{item['rank']}] {item['source_name']} — {item['filename']}\n{item['excerpt']}"
                for item in citations
            )
            context_metadata = {
                "brain_retrieval_id": retrieval.id,
                "brain_citation_count": len(citations),
                "brain_retrieval_method": retrieval.retrieval_method,
            }
            context_output_data = {
                "brain_retrieval_id": retrieval.id,
                "brain_citations": citations,
            }
            task_type = "text.company_brain_analysis"

    execution, model, provider = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        task_type=task_type,
        input_text=input_text,
        instruction=(
            "Answer the current request directly in the user's language. Preserve continuity with prior messages. "
            "When Company Brain evidence is supplied, ground factual business claims in that evidence. "
            "Do not send messages, browse, publish, purchase, delete, deploy, or perform any external action."
        ),
        idempotency_key=idempotency_key,
        max_output_tokens=1000,
        request_metadata={
            **(metadata or {}),
            "surface": "persistent-ai-workspace",
            "conversation_id": conversation.id,
            "external_actions": False,
        },
        context_text=context_text,
        context_metadata=context_metadata,
        context_output_data=context_output_data,
    )

    assistant_message = AIWorkspaceMessage(
        tenant_id=tenant_id,
        conversation_id=conversation.id,
        role="assistant",
        content=execution.output_text or "Analysis completed without a text response.",
        execution_id=execution.id,
        message_metadata={
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "cost_microusd": execution.cost_microusd,
            "total_tokens": execution.total_tokens,
            "external_actions": False,
        },
    )
    db.add(assistant_message)
    conversation.last_execution_id = execution.id
    conversation.updated_at = utc_now()
    db.add(conversation)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="ai_workspace.turn.completed",
        resource_type="ai_workspace_conversation",
        resource_id=conversation.id,
        metadata={
            "execution_id": execution.id,
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "company_brain_used": bool(context_text),
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    db.refresh(conversation)
    return user_message, assistant_message, execution, model, provider


def add_research_source(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    source_type: str,
    title: str,
    url: str | None,
    domain: str | None,
    snippet: str,
    trust_score: int,
    published_at: datetime | None,
    metadata: dict[str, Any] | None = None,
) -> ResearchSource:
    item = ResearchSource(
        tenant_id=tenant_id,
        research_session_id=session_id,
        source_type=source_type,
        title=title.strip(),
        url=url,
        domain=(domain or _domain_from_url(url)),
        snippet=snippet.strip(),
        content_hash=_content_hash(title, url or "", snippet),
        trust_score=trust_score,
        published_at=published_at,
        source_metadata=metadata or {},
    )
    db.add(item)
    db.flush()
    return item


def add_company_brain_sources(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    actor: RetrievalActor,
    query: str,
    limit: int,
) -> int:
    retrieval, ranked = retrieve_chunks(
        db,
        tenant_id=tenant_id,
        actor=actor,
        query=query,
        purpose="deep_research_source_packet",
        limit=limit,
        persist=True,
    )
    if retrieval is None:
        return 0
    count = 0
    for rank, item in enumerate(ranked, start=1):
        add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            source_type="company_brain",
            title=f"{item.source.name} — {item.document.original_filename}",
            url=None,
            domain=item.source.domain,
            snippet=item.excerpt,
            trust_score=min(100, max(50, int(item.score * 10))),
            published_at=None,
            metadata={
                "knowledge_source_id": item.source.id,
                "knowledge_document_id": item.document.id,
                "knowledge_chunk_id": item.chunk.id,
                "page_number": item.chunk.page_number,
                "section_title": item.chunk.section_title,
                "retrieval_id": retrieval.id,
                "retrieval_rank": rank,
            },
        )
        count += 1
    return count


def run_research_synthesis(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    actor_user_id: str | None,
    idempotency_key: str | None,
) -> dict[str, Any]:
    session = db.scalar(
        select(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.tenant_id == tenant_id,
        )
    )
    if session is None:
        raise ResearchIntelligenceError("Research session not found")

    sources = list(
        db.scalars(
            select(ResearchSource)
            .where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session.id,
            )
            .order_by(ResearchSource.trust_score.desc(), ResearchSource.created_at.asc())
        ).all()
    )
    if not sources:
        session.status = "awaiting_sources"
        session.error_message = "Research synthesis requires at least one governed source"
        db.commit()
        raise ResearchIntelligenceError(session.error_message)

    session.status = "running"
    session.error_message = None
    session.source_count = len(sources)
    db.commit()

    packet_parts: list[str] = []
    for rank, source in enumerate(sources, start=1):
        location = f"\nURL: {source.url}" if source.url else ""
        packet_parts.append(
            f"[S{rank}] {source.title}{location}\n"
            f"Source type: {source.source_type}; trust score: {source.trust_score}/100\n"
            f"Excerpt: {source.snippet or '[No excerpt supplied]'}"
        )
    packet = "\n\n".join(packet_parts)
    packet = packet[:7500]
    prompt = f"RESEARCH QUESTION:\n{session.query}\n\nGOVERNED SOURCE PACKET:\n{packet}"

    try:
        execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=actor_user_id,
            task_type="text.deep_research",
            input_text=prompt,
            instruction=(
                "Act as the AK World Deep Research Analyst. Use only the governed source packet supplied. "
                "Separate sourced facts from inference, flag source gaps or conflicts, cite source labels [S1], [S2] inline, "
                "and return: Executive Summary, Key Findings, Risks/Gaps, Recommended Next Actions, and Source Notes. "
                "Do not claim live web browsing occurred and do not perform any external action."
            ),
            idempotency_key=idempotency_key,
            max_output_tokens=1000,
            request_metadata={
                "surface": "research-engine",
                "research_session_id": session.id,
                "source_count": len(sources),
                "requested_scope": session.requested_scope,
                "live_web_search": False,
                "external_actions": False,
            },
        )
    except Exception as exc:
        session.status = "failed"
        session.error_message = str(exc)
        db.commit()
        raise

    db.execute(delete(ResearchCitation).where(ResearchCitation.research_session_id == session.id))
    for rank, source in enumerate(sources, start=1):
        db.add(
            ResearchCitation(
                tenant_id=tenant_id,
                research_session_id=session.id,
                research_source_id=source.id,
                execution_id=execution.id,
                rank=rank,
                claim_key=f"source_{rank}",
                excerpt=(source.snippet or source.title)[:1200],
                citation_metadata={
                    "source_type": source.source_type,
                    "title": source.title,
                    "url": source.url,
                    "domain": source.domain,
                    "trust_score": source.trust_score,
                },
            )
        )

    session.status = "completed"
    session.final_execution_id = execution.id
    session.result_summary = execution.output_text
    session.source_count = len(sources)
    session.citation_count = len(sources)
    session.completed_at = utc_now()
    session.research_metadata = {
        **(session.research_metadata or {}),
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "cost_microusd": execution.cost_microusd,
        "total_tokens": execution.total_tokens,
        "live_web_search": False,
        "external_actions": False,
    }
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="research.session.completed",
        resource_type="research_session",
        resource_id=session.id,
        metadata={
            "execution_id": execution.id,
            "source_count": len(sources),
            "citation_count": len(sources),
            "cost_microusd": execution.cost_microusd,
            "provider_key": provider.provider_key,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(session)
    return {
        "research_session_id": session.id,
        "execution_id": execution.id,
        "source_count": len(sources),
        "citation_count": len(sources),
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "cost_microusd": execution.cost_microusd,
        "total_tokens": execution.total_tokens,
        "external_ai": provider.external_execution,
        "external_execution": False,
        "web_search_executed": False,
        "outbound_enabled": False,
    }


def research_counts(db: Session, *, tenant_id: str, session_id: str) -> tuple[int, int]:
    source_count = int(
        db.scalar(
            select(func.count()).select_from(ResearchSource).where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session_id,
            )
        )
        or 0
    )
    citation_count = int(
        db.scalar(
            select(func.count()).select_from(ResearchCitation).where(
                ResearchCitation.tenant_id == tenant_id,
                ResearchCitation.research_session_id == session_id,
            )
        )
        or 0
    )
    return source_count, citation_count
