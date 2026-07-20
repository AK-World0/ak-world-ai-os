from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    KnowledgeChunk,
    KnowledgeCitation,
    KnowledgeDocument,
    KnowledgeRetrieval,
    KnowledgeSource,
)
from app.services.embeddings import EmbeddingGovernanceError, EmbeddingProviderError, get_embedding_provider
from app.services.knowledge_embeddings import embedding_is_current, source_embedding_allowed

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have", "how", "in", "is",
    "it", "of", "on", "or", "our", "that", "the", "their", "this", "to", "was", "what", "when", "where",
    "which", "who", "will", "with", "you", "your",
}


@dataclass(frozen=True)
class RetrievalActor:
    user_id: str
    role_code: str
    permission_codes: frozenset[str] = frozenset()
    is_platform_admin: bool = False


@dataclass(frozen=True)
class RankedChunk:
    chunk: KnowledgeChunk
    source: KnowledgeSource
    document: KnowledgeDocument
    score: float
    excerpt: str
    lexical_score: float = 0.0
    semantic_score: float = 0.0
    lexical_rank: int | None = None
    semantic_rank: int | None = None


def tokenize(value: str) -> list[str]:
    return [
        token
        for token in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]{1,}", value.lower())
        if token not in STOP_WORDS
    ]


def _normalized_set(value: object) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {str(item).strip().lower() for item in value if str(item).strip()}


def source_allowed(source: KnowledgeSource, actor: RetrievalActor) -> bool:
    if actor.is_platform_admin:
        return True
    role = actor.role_code.lower()
    user_id = actor.user_id.lower()
    policy = dict(source.access_policy or {})
    deny_roles = _normalized_set(policy.get("deny_roles"))
    deny_users = _normalized_set(policy.get("deny_users"))
    if role in deny_roles or user_id in deny_users:
        return False

    if source.sensitivity == "confidential" and role not in {"owner", "admin"}:
        return False
    if source.sensitivity == "restricted" and role not in {"owner", "admin", "manager"}:
        return False

    required_permissions = _normalized_set(policy.get("require_permission_codes"))
    actor_permissions = {item.lower() for item in actor.permission_codes}
    if required_permissions and not required_permissions.issubset(actor_permissions):
        return False

    allow_roles = _normalized_set(policy.get("allow_roles"))
    allow_users = _normalized_set(policy.get("allow_users"))
    if allow_roles or allow_users:
        return role in allow_roles or user_id in allow_users

    scope = (source.access_scope or "workspace").strip().lower()
    if scope in {"workspace", "all", "tenant"}:
        return True
    allowed = {part.strip() for part in scope.split(",") if part.strip()}
    return f"role:{role}" in allowed or f"user:{user_id}" in allowed


def _excerpt(content: str, terms: list[str], max_chars: int = 520) -> str:
    compact = re.sub(r"\s+", " ", content).strip()
    if len(compact) <= max_chars:
        return compact
    lower = compact.lower()
    positions = [lower.find(term) for term in terms if lower.find(term) >= 0]
    center = min(positions) if positions else 0
    start = max(0, center - max_chars // 4)
    end = min(len(compact), start + max_chars)
    result = compact[start:end].strip()
    if start:
        result = "…" + result
    if end < len(compact):
        result += "…"
    return result


def _rank_bm25(
    rows: list[tuple[KnowledgeChunk, KnowledgeSource, KnowledgeDocument]],
    query_terms: list[str],
) -> list[RankedChunk]:
    if not rows or not query_terms:
        return []
    tokenized: list[list[str]] = [tokenize(chunk.content) for chunk, _, _ in rows]
    lengths = [len(tokens) for tokens in tokenized]
    average_length = sum(lengths) / max(1, len(lengths))
    document_frequency: Counter[str] = Counter()
    for tokens in tokenized:
        document_frequency.update(set(tokens))

    query_unique = list(dict.fromkeys(query_terms))
    phrase = " ".join(query_terms[:6])
    total_documents = len(rows)
    k1 = 1.5
    b = 0.75
    ranked: list[RankedChunk] = []
    for (chunk, source, document), tokens, doc_length in zip(rows, tokenized, lengths, strict=True):
        if not tokens:
            continue
        counts = Counter(tokens)
        bm25 = 0.0
        for term in query_unique:
            frequency = counts.get(term, 0)
            if not frequency:
                continue
            df = document_frequency.get(term, 0)
            inverse_document_frequency = math.log(1 + ((total_documents - df + 0.5) / (df + 0.5)))
            denominator = frequency + k1 * (1 - b + b * (doc_length / max(1.0, average_length)))
            bm25 += inverse_document_frequency * ((frequency * (k1 + 1)) / denominator)

        title_text = f"{source.name} {source.domain} {document.original_filename} {chunk.section_title or ''}"
        title_terms = set(tokenize(title_text))
        title_bonus = 0.45 * len(set(query_unique) & title_terms)
        coverage = sum(1 for term in query_unique if term in counts) / max(1, len(query_unique))
        phrase_bonus = 0.9 if phrase and phrase in chunk.content.lower() else 0.0
        score = round(bm25 + title_bonus + (coverage * 1.4) + phrase_bonus, 6)
        if score <= 0:
            continue
        ranked.append(
            RankedChunk(
                chunk=chunk,
                source=source,
                document=document,
                score=score,
                excerpt=_excerpt(chunk.content, query_unique),
                lexical_score=score,
            )
        )
    ranked.sort(key=lambda item: (-item.score, item.source.name.lower(), item.chunk.ordinal))
    return ranked


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm <= 0 or right_norm <= 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _rank_semantic(
    rows: list[tuple[KnowledgeChunk, KnowledgeSource, KnowledgeDocument]],
    query_vector: list[float],
    query_terms: list[str],
) -> list[RankedChunk]:
    ranked: list[RankedChunk] = []
    for chunk, source, document in rows:
        vector = chunk.embedding_vector
        if not isinstance(vector, list):
            continue
        try:
            similarity = _cosine_similarity(
                query_vector,
                [float(value) for value in vector],
            )
        except (TypeError, ValueError):
            continue
        if similarity <= 0:
            continue
        ranked.append(
            RankedChunk(
                chunk=chunk,
                source=source,
                document=document,
                score=round(similarity, 6),
                excerpt=_excerpt(chunk.content, query_terms),
                semantic_score=round(similarity, 6),
            )
        )
    ranked.sort(key=lambda item: (-item.semantic_score, item.source.name.lower(), item.chunk.ordinal))
    return ranked


def _hybrid_rrf(
    lexical: list[RankedChunk],
    semantic: list[RankedChunk],
    *,
    limit: int,
    k: int,
    lexical_weight: float,
    semantic_weight: float,
) -> list[RankedChunk]:
    lexical_by_id = {item.chunk.id: (rank, item) for rank, item in enumerate(lexical, start=1)}
    semantic_by_id = {item.chunk.id: (rank, item) for rank, item in enumerate(semantic, start=1)}
    chunk_ids = set(lexical_by_id) | set(semantic_by_id)
    maximum = (lexical_weight + semantic_weight) / (k + 1)
    combined: list[RankedChunk] = []

    for chunk_id in chunk_ids:
        lexical_entry = lexical_by_id.get(chunk_id)
        semantic_entry = semantic_by_id.get(chunk_id)
        base = lexical_entry[1] if lexical_entry else semantic_entry[1]
        lexical_rank = lexical_entry[0] if lexical_entry else None
        semantic_rank = semantic_entry[0] if semantic_entry else None
        lexical_score = lexical_entry[1].lexical_score if lexical_entry else 0.0
        semantic_score = semantic_entry[1].semantic_score if semantic_entry else 0.0
        raw = 0.0
        if lexical_rank is not None:
            raw += lexical_weight / (k + lexical_rank)
        if semantic_rank is not None:
            raw += semantic_weight / (k + semantic_rank)
        normalized = raw / maximum if maximum > 0 else 0.0
        combined.append(
            RankedChunk(
                chunk=base.chunk,
                source=base.source,
                document=base.document,
                score=round(normalized, 6),
                excerpt=base.excerpt,
                lexical_score=lexical_score,
                semantic_score=semantic_score,
                lexical_rank=lexical_rank,
                semantic_rank=semantic_rank,
            )
        )

    combined.sort(
        key=lambda item: (
            -item.score,
            item.source.name.lower(),
            item.chunk.ordinal,
        )
    )
    return combined[:limit]


def retrieve_chunks(
    db: Session,
    *,
    tenant_id: str,
    actor: RetrievalActor,
    query: str,
    purpose: str,
    limit: int,
    source_ids: list[str] | None = None,
    domain: str | None = None,
    persist: bool = True,
    diagnostics: dict[str, Any] | None = None,
) -> tuple[KnowledgeRetrieval | None, list[RankedChunk]]:
    settings = get_settings()
    query_terms = tokenize(query)
    statement = (
        select(KnowledgeChunk, KnowledgeSource, KnowledgeDocument)
        .join(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.source_id)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(
            KnowledgeChunk.tenant_id == tenant_id,
            KnowledgeSource.tenant_id == tenant_id,
            KnowledgeDocument.tenant_id == tenant_id,
            KnowledgeSource.status != "archived",
            KnowledgeSource.ingestion_status == "ready",
            KnowledgeDocument.status == "ready",
        )
        .order_by(KnowledgeChunk.created_at.desc())
        .limit(settings.brain_retrieval_candidate_limit)
    )
    if source_ids:
        statement = statement.where(KnowledgeSource.id.in_(source_ids))
    if domain:
        statement = statement.where(KnowledgeSource.domain == domain)

    candidate_rows = db.execute(statement).all()
    allowed_rows = [row for row in candidate_rows if source_allowed(row[1], actor)]
    lexical_ranked = _rank_bm25(allowed_rows, query_terms)
    ranked = lexical_ranked[:limit]
    actual_method = "lexical_v2_bm25"
    semantic_status = "disabled"
    semantic_candidate_count = 0
    query_embedding_input_tokens = 0
    query_embedding_request_count = 0
    query_embedding_cost_microusd = 0
    semantic_error: str | None = None

    if (
        settings.brain_retrieval_method == "hybrid_v1_rrf"
        and settings.brain_embeddings_enabled
    ):
        semantic_rows = [
            row
            for row in allowed_rows
            if source_embedding_allowed(row[1], settings)
            and embedding_is_current(row[0], settings)
        ]
        semantic_candidate_count = len(semantic_rows)
        if semantic_rows:
            try:
                batch = get_embedding_provider(settings).embed([query])
                query_embedding_input_tokens = batch.input_tokens
                query_embedding_request_count = batch.request_count
                query_embedding_cost_microusd = batch.cost_microusd
                semantic_ranked = _rank_semantic(
                    semantic_rows,
                    batch.vectors[0],
                    query_terms,
                )
                if semantic_ranked:
                    ranked = _hybrid_rrf(
                        lexical_ranked,
                        semantic_ranked,
                        limit=limit,
                        k=settings.brain_hybrid_rrf_k,
                        lexical_weight=settings.brain_hybrid_lexical_weight,
                        semantic_weight=settings.brain_hybrid_semantic_weight,
                    )
                    actual_method = "hybrid_v1_rrf"
                    semantic_status = "ready"
                else:
                    semantic_status = "no_semantic_matches"
            except EmbeddingGovernanceError as exc:
                semantic_status = "degraded_to_lexical"
                semantic_error = type(exc).__name__
                query_embedding_input_tokens = exc.input_tokens
                query_embedding_request_count = exc.request_count
                query_embedding_cost_microusd = exc.cost_microusd
            except EmbeddingProviderError as exc:
                semantic_status = "degraded_to_lexical"
                semantic_error = type(exc).__name__
        else:
            semantic_status = "no_current_embeddings"

    retrieval_metadata = {
        "role": actor.role_code,
        "source_filter_count": len(source_ids or []),
        "domain": domain,
        "permission_filtered": True,
        "permission_filter_applied_before_semantic_scoring": True,
        "full_query_persisted": False,
        "embedding_status": semantic_status,
        "configured_retrieval_method": settings.brain_retrieval_method,
        "actual_retrieval_method": actual_method,
        "scoring": (
            "weighted_rrf(bm25+semantic_cosine)"
            if actual_method == "hybrid_v1_rrf"
            else "bm25+title+coverage+phrase"
        ),
        "candidate_count": len(candidate_rows),
        "allowed_candidate_count": len(allowed_rows),
        "semantic_candidate_count": semantic_candidate_count,
        "candidate_limit": settings.brain_retrieval_candidate_limit,
        "query_embedding_provider": (
            settings.brain_embedding_provider
            if query_embedding_request_count
            else None
        ),
        "query_embedding_model": (
            settings.brain_embedding_model
            if query_embedding_request_count
            else None
        ),
        "query_embedding_dimensions": (
            settings.brain_embedding_dimensions
            if query_embedding_request_count
            else None
        ),
        "query_embedding_input_tokens": query_embedding_input_tokens,
        "query_embedding_request_count": query_embedding_request_count,
        "query_embedding_cost_microusd": query_embedding_cost_microusd,
        "semantic_error_type": semantic_error,
        "external_embedding_call": bool(query_embedding_request_count),
        "sensitive_source_embeddings_allowed": settings.brain_embedding_allow_sensitive_sources,
    }
    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update(retrieval_metadata)

    retrieval: KnowledgeRetrieval | None = None
    if persist:
        normalized = query.strip()
        retrieval = KnowledgeRetrieval(
            tenant_id=tenant_id,
            requested_by_user_id=actor.user_id,
            query_hash=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
            query_preview=normalized[:257] + ("..." if len(normalized) > 257 else ""),
            purpose=purpose,
            result_count=len(ranked),
            retrieval_method=actual_method,
            retrieval_metadata=retrieval_metadata,
        )
        db.add(retrieval)
        db.flush()
        for rank, item in enumerate(ranked, start=1):
            db.add(
                KnowledgeCitation(
                    tenant_id=tenant_id,
                    retrieval_id=retrieval.id,
                    source_id=item.source.id,
                    document_id=item.document.id,
                    chunk_id=item.chunk.id,
                    rank=rank,
                    score_millis=max(0, int(item.score * 1000)),
                    excerpt=item.excerpt,
                    citation_metadata={
                        "page_number": item.chunk.page_number,
                        "section_title": item.chunk.section_title,
                        "source_sensitivity": item.source.sensitivity,
                        "retrieval_method": actual_method,
                        "lexical_score": item.lexical_score,
                        "semantic_score": item.semantic_score,
                        "lexical_rank": item.lexical_rank,
                        "semantic_rank": item.semantic_rank,
                    },
                )
            )
        db.commit()
        db.refresh(retrieval)
    return retrieval, ranked


def citation_dict(rank: int, item: RankedChunk, citation_id: str) -> dict[str, Any]:
    return {
        "citation_id": citation_id,
        "rank": rank,
        "score": item.score,
        "source_id": item.source.id,
        "source_name": item.source.name,
        "source_domain": item.source.domain,
        "source_sensitivity": item.source.sensitivity,
        "document_id": item.document.id,
        "filename": item.document.original_filename,
        "chunk_id": item.chunk.id,
        "page_number": item.chunk.page_number,
        "section_title": item.chunk.section_title,
        "excerpt": item.excerpt,
    }
