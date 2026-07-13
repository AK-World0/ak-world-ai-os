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
            )
        )
    ranked.sort(key=lambda item: (-item.score, item.source.name.lower(), item.chunk.ordinal))
    return ranked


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
    ranked = _rank_bm25(allowed_rows, query_terms)[:limit]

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
            retrieval_method=settings.brain_retrieval_method,
            retrieval_metadata={
                "role": actor.role_code,
                "source_filter_count": len(source_ids or []),
                "domain": domain,
                "permission_filtered": True,
                "full_query_persisted": False,
                "embedding_status": "disabled" if not settings.brain_embeddings_enabled else "configured",
                "scoring": "bm25+title+coverage+phrase",
                "candidate_count": len(candidate_rows),
                "allowed_candidate_count": len(allowed_rows),
                "candidate_limit": settings.brain_retrieval_candidate_limit,
            },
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
                        "retrieval_method": settings.brain_retrieval_method,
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
