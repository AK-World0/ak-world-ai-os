from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.services.embeddings import (
    EmbeddingGovernanceError,
    EmbeddingProviderError,
    calculate_embedding_cost_microusd,
    estimate_tokens,
    get_embedding_provider,
)


class KnowledgeEmbeddingError(RuntimeError):
    pass


@dataclass(frozen=True)
class KnowledgeEmbeddingResult:
    document_id: str
    provider: str
    model: str
    dimensions: int
    chunk_count: int
    embedded_count: int
    skipped_count: int
    input_tokens: int
    request_count: int
    cost_microusd: int
    embedding_status: str


def utc_now() -> datetime:
    return datetime.now(UTC)


def source_embedding_allowed(source: KnowledgeSource, settings: Settings) -> bool:
    sensitivity = (source.sensitivity or "internal").strip().lower()
    if sensitivity in {"restricted", "confidential"}:
        return settings.brain_embedding_allow_sensitive_sources
    return True


def embedding_is_current(chunk: KnowledgeChunk, settings: Settings) -> bool:
    metadata = dict(chunk.chunk_metadata or {})
    return bool(
        chunk.embedding_status == "ready"
        and chunk.embedding_provider == settings.brain_embedding_provider
        and chunk.embedding_model == settings.brain_embedding_model
        and chunk.embedding_dimensions == settings.brain_embedding_dimensions
        and isinstance(chunk.embedding_vector, list)
        and len(chunk.embedding_vector) == settings.brain_embedding_dimensions
        and metadata.get("embedding_content_hash") == chunk.content_hash
    )


def _record_embedding_failure(
    db: Session,
    *,
    document: KnowledgeDocument,
    source: KnowledgeSource,
    chunks: list[KnowledgeChunk],
    settings: Settings,
    error: Exception,
) -> None:
    now = utc_now()
    failure = {
        "at": now.isoformat(),
        "provider": settings.brain_embedding_provider,
        "model": settings.brain_embedding_model,
        "dimensions": settings.brain_embedding_dimensions,
        "error_type": type(error).__name__,
        "message": str(error)[:500],
        "input_tokens": int(getattr(error, "input_tokens", 0) or 0),
        "request_count": int(getattr(error, "request_count", 0) or 0),
        "cost_microusd": int(getattr(error, "cost_microusd", 0) or 0),
        "content_persisted_in_failure_metadata": False,
    }
    document.document_metadata = {
        **(document.document_metadata or {}),
        "embedding_status": "failed",
        "embedding_last_failure": failure,
    }
    source.source_metadata = {
        **(source.source_metadata or {}),
        "embedding_status": "failed",
        "embedding_last_failure": failure,
    }
    for chunk in chunks:
        if not embedding_is_current(chunk, settings):
            chunk.embedding_status = "failed"
            chunk.chunk_metadata = {
                **(chunk.chunk_metadata or {}),
                "embedding_status": "failed",
                "embedding_last_failure_at": now.isoformat(),
            }
    db.commit()


def embed_document_chunks(
    db: Session,
    *,
    tenant_id: str,
    document_id: str,
    force: bool = False,
) -> KnowledgeEmbeddingResult:
    settings = get_settings()
    if not settings.brain_embeddings_enabled:
        raise KnowledgeEmbeddingError("Company Brain embeddings are not enabled")

    document = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.tenant_id == tenant_id,
        )
    )
    if document is None:
        raise KnowledgeEmbeddingError("Knowledge document not found")
    if document.status != "ready":
        raise KnowledgeEmbeddingError("Knowledge document must be ready before embeddings can be built")

    source = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.id == document.source_id,
            KnowledgeSource.tenant_id == tenant_id,
        )
    )
    if source is None:
        raise KnowledgeEmbeddingError("Knowledge source not found")
    if not source_embedding_allowed(source, settings):
        raise KnowledgeEmbeddingError(
            "Embedding restricted or confidential Company Brain sources requires explicit policy approval"
        )

    chunks = list(
        db.scalars(
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.document_id == document.id,
                KnowledgeChunk.tenant_id == tenant_id,
            )
            .order_by(KnowledgeChunk.ordinal)
        ).all()
    )
    if not chunks:
        raise KnowledgeEmbeddingError("Knowledge document has no chunks to embed")

    targets = [
        chunk
        for chunk in chunks
        if force or not embedding_is_current(chunk, settings)
    ]
    if not targets:
        return KnowledgeEmbeddingResult(
            document_id=document.id,
            provider=settings.brain_embedding_provider,
            model=settings.brain_embedding_model,
            dimensions=settings.brain_embedding_dimensions,
            chunk_count=len(chunks),
            embedded_count=0,
            skipped_count=len(chunks),
            input_tokens=0,
            request_count=0,
            cost_microusd=0,
            embedding_status="ready",
        )

    estimated_tokens = sum(estimate_tokens(chunk.content) for chunk in targets)
    estimated_cost = calculate_embedding_cost_microusd(
        input_tokens=estimated_tokens,
        input_rate_per_1k=settings.brain_embedding_input_cost_microusd_per_1k,
    )
    if estimated_cost > settings.brain_embedding_max_document_cost_microusd:
        error = EmbeddingGovernanceError(
            "Estimated document embedding cost exceeds the governed document ceiling",
            input_tokens=estimated_tokens,
            request_count=0,
            cost_microusd=estimated_cost,
        )
        _record_embedding_failure(
            db,
            document=document,
            source=source,
            chunks=targets,
            settings=settings,
            error=error,
        )
        raise KnowledgeEmbeddingError(str(error)) from error

    provider = get_embedding_provider(settings)
    prepared: list[tuple[KnowledgeChunk, list[float]]] = []
    total_input_tokens = 0
    total_request_count = 0
    total_cost = 0

    try:
        size = settings.brain_embedding_batch_size
        for offset in range(0, len(targets), size):
            batch_chunks = targets[offset : offset + size]
            batch = provider.embed([chunk.content for chunk in batch_chunks])
            total_input_tokens += batch.input_tokens
            total_request_count += batch.request_count
            total_cost += batch.cost_microusd
            if total_cost > settings.brain_embedding_max_document_cost_microusd:
                raise EmbeddingGovernanceError(
                    "Actual document embedding cost exceeded the governed document ceiling",
                    input_tokens=total_input_tokens,
                    request_count=total_request_count,
                    cost_microusd=total_cost,
                )
            prepared.extend(zip(batch_chunks, batch.vectors, strict=True))
    except (EmbeddingProviderError, EmbeddingGovernanceError) as exc:
        _record_embedding_failure(
            db,
            document=document,
            source=source,
            chunks=targets,
            settings=settings,
            error=exc,
        )
        raise KnowledgeEmbeddingError(str(exc)) from exc

    now = utc_now()
    for chunk, vector in prepared:
        chunk.embedding_status = "ready"
        chunk.embedding_provider = settings.brain_embedding_provider
        chunk.embedding_model = settings.brain_embedding_model
        chunk.embedding_dimensions = settings.brain_embedding_dimensions
        chunk.embedding_vector = vector
        chunk.embedding_updated_at = now
        chunk.chunk_metadata = {
            **(chunk.chunk_metadata or {}),
            "embedding_status": "ready",
            "embedding_content_hash": chunk.content_hash,
            "embedding_provider": settings.brain_embedding_provider,
            "embedding_model": settings.brain_embedding_model,
            "embedding_dimensions": settings.brain_embedding_dimensions,
            "embedding_updated_at": now.isoformat(),
        }

    all_ready = all(embedding_is_current(chunk, settings) for chunk in chunks)
    final_status = "ready" if all_ready else "partial"
    document.document_metadata = {
        **(document.document_metadata or {}),
        "embedding_status": final_status,
        "embedding_provider": settings.brain_embedding_provider,
        "embedding_model": settings.brain_embedding_model,
        "embedding_dimensions": settings.brain_embedding_dimensions,
        "embedding_last_indexed_at": now.isoformat(),
        "embedding_last_input_tokens": total_input_tokens,
        "embedding_last_request_count": total_request_count,
        "embedding_last_cost_microusd": total_cost,
        "embedding_last_failure": None,
    }
    source.source_metadata = {
        **(source.source_metadata or {}),
        "embedding_status": final_status,
        "embedding_provider": settings.brain_embedding_provider,
        "embedding_model": settings.brain_embedding_model,
        "embedding_dimensions": settings.brain_embedding_dimensions,
        "embedding_last_indexed_at": now.isoformat(),
        "embedding_last_cost_microusd": total_cost,
        "embedding_last_failure": None,
    }
    db.commit()

    return KnowledgeEmbeddingResult(
        document_id=document.id,
        provider=settings.brain_embedding_provider,
        model=settings.brain_embedding_model,
        dimensions=settings.brain_embedding_dimensions,
        chunk_count=len(chunks),
        embedded_count=len(prepared),
        skipped_count=len(chunks) - len(prepared),
        input_tokens=total_input_tokens,
        request_count=total_request_count,
        cost_microusd=total_cost,
        embedding_status=final_status,
    )
