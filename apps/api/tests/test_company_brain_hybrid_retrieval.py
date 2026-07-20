from __future__ import annotations

from app.models import KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.services.knowledge_retrieval import (
    _hybrid_rrf,
    _rank_bm25,
    _rank_semantic,
)


def row(*, chunk_id: str, text: str, vector: list[float]):
    source = KnowledgeSource(
        id=f"source-{chunk_id}",
        tenant_id="tenant-1",
        name=f"Source {chunk_id}",
        source_type="document",
        domain="Operations",
        status="healthy",
        ingestion_status="ready",
        access_scope="workspace",
        access_policy={},
        sensitivity="internal",
        source_metadata={},
    )
    document = KnowledgeDocument(
        id=f"document-{chunk_id}",
        tenant_id="tenant-1",
        source_id=source.id,
        original_filename=f"{chunk_id}.txt",
        stored_filename=f"{chunk_id}.txt",
        media_type="text/plain",
        extension=".txt",
        byte_size=len(text),
        checksum=chunk_id * 8,
        storage_path=f"tenant-1/{chunk_id}.txt",
        status="ready",
        extracted_characters=len(text),
        chunk_count=1,
        document_metadata={},
    )
    chunk = KnowledgeChunk(
        id=chunk_id,
        tenant_id="tenant-1",
        source_id=source.id,
        document_id=document.id,
        ordinal=0,
        content=text,
        content_hash=chunk_id * 8,
        token_estimate=10,
        chunk_metadata={},
        embedding_status="ready",
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        embedding_dimensions=2,
        embedding_vector=vector,
    )
    return chunk, source, document


def test_weighted_rrf_combines_lexical_and_semantic_evidence() -> None:
    rows = [
        row(
            chunk_id="a",
            text="Production deployment needs owner approval and rollback evidence.",
            vector=[1.0, 0.0],
        ),
        row(
            chunk_id="b",
            text="Release governance requires final authorization before launch.",
            vector=[0.95, 0.05],
        ),
    ]

    lexical = _rank_bm25(rows, ["production", "deployment", "approval"])
    semantic = _rank_semantic(rows, [1.0, 0.0], ["production", "deployment", "approval"])
    hybrid = _hybrid_rrf(
        lexical,
        semantic,
        limit=2,
        k=60,
        lexical_weight=0.55,
        semantic_weight=0.45,
    )

    assert len(hybrid) == 2
    assert hybrid[0].chunk.id == "a"
    assert hybrid[0].lexical_rank is not None
    assert hybrid[0].semantic_rank is not None
    assert 0 < hybrid[0].score <= 1.0
