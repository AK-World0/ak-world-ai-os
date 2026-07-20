from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SourceStatus = Literal["healthy", "review_due", "indexing", "archived"]
IngestionStatus = Literal["pending", "processing", "ready", "failed"]
Sensitivity = Literal["public", "internal", "restricted", "confidential"]
DocumentStatus = Literal["uploaded", "queued", "processing", "ready", "failed", "quarantined", "archived"]


class KnowledgeAccessPolicy(BaseModel):
    allow_roles: list[str] = Field(default_factory=list, max_length=50)
    allow_users: list[str] = Field(default_factory=list, max_length=200)
    deny_roles: list[str] = Field(default_factory=list, max_length=50)
    deny_users: list[str] = Field(default_factory=list, max_length=200)
    require_permission_codes: list[str] = Field(default_factory=list, max_length=100)



class KnowledgeSourceCreate(BaseModel):
    name: str = Field(min_length=3, max_length=220)
    source_type: str = Field(min_length=2, max_length=80)
    domain: str = Field(min_length=2, max_length=120)
    status: SourceStatus = "healthy"
    ingestion_status: IngestionStatus = "ready"
    access_scope: str = Field(default="workspace", min_length=2, max_length=160)
    access_policy: KnowledgeAccessPolicy = Field(default_factory=KnowledgeAccessPolicy)
    sensitivity: Sensitivity = "internal"
    source_uri: str | None = Field(default=None, max_length=2000)
    external_id: str | None = Field(default=None, max_length=180)
    checksum: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    last_synced_at: datetime | None = None


class KnowledgeSourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=220)
    source_type: str | None = Field(default=None, min_length=2, max_length=80)
    domain: str | None = Field(default=None, min_length=2, max_length=120)
    status: SourceStatus | None = None
    ingestion_status: IngestionStatus | None = None
    access_scope: str | None = Field(default=None, min_length=2, max_length=160)
    access_policy: KnowledgeAccessPolicy | None = None
    sensitivity: Sensitivity | None = None
    source_uri: str | None = Field(default=None, max_length=2000)
    external_id: str | None = Field(default=None, max_length=180)
    checksum: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] | None = None
    last_synced_at: datetime | None = None


class KnowledgeSourceAction(BaseModel):
    action: Literal["sync", "mark_review_due", "archive", "restore"]
    note: str | None = Field(default=None, max_length=1000)


class KnowledgeSourceRead(BaseModel):
    id: str
    name: str
    source_type: str
    domain: str
    status: str
    ingestion_status: str
    access_scope: str
    access_policy: dict[str, Any]
    sensitivity: str
    source_uri: str | None
    external_id: str | None
    checksum: str | None
    metadata: dict[str, Any]
    last_synced_at: datetime | None
    document_count: int = 0
    ready_document_count: int = 0
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentRead(BaseModel):
    id: str
    source_id: str
    source_name: str
    original_filename: str
    media_type: str
    extension: str
    byte_size: int
    checksum: str
    status: str
    extraction_method: str | None
    extracted_characters: int
    chunk_count: int
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    processed_at: datetime | None
    updated_at: datetime
    ingestion_job_id: str | None = None




class KnowledgeEmbeddingJobRead(BaseModel):
    job_id: str
    document_id: str
    status: str
    force: bool
    provider: str
    model: str
    dimensions: int


class KnowledgeChunkRead(BaseModel):
    id: str
    source_id: str
    document_id: str
    ordinal: int
    content: str
    token_estimate: int
    page_number: int | None
    section_title: str | None
    metadata: dict[str, Any]
    embedding_status: str
    embedding_provider: str | None
    embedding_model: str | None
    embedding_dimensions: int | None
    created_at: datetime


class KnowledgeCitationRead(BaseModel):
    citation_id: str
    rank: int
    score: float
    source_id: str
    source_name: str
    source_domain: str
    source_sensitivity: str
    document_id: str
    filename: str
    chunk_id: str
    page_number: int | None
    section_title: str | None
    excerpt: str


class KnowledgeRetrieveRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1200)
    purpose: str = Field(default="workspace_retrieval", min_length=2, max_length=180)
    limit: int = Field(default=5, ge=1, le=10)
    source_ids: list[str] = Field(default_factory=list, max_length=50)
    domain: str | None = Field(default=None, max_length=120)


class KnowledgeRetrievalRead(BaseModel):
    retrieval_id: str
    query_preview: str
    purpose: str
    method: str
    result_count: int
    citations: list[KnowledgeCitationRead]
    created_at: datetime


class KnowledgeRetrievalHistoryRead(BaseModel):
    id: str
    query_preview: str
    purpose: str
    result_count: int
    retrieval_method: str
    metadata: dict[str, Any]
    created_at: datetime


class CompanyBrainStatusRead(BaseModel):
    storage: dict[str, Any]
    malware: dict[str, Any]
    embeddings: dict[str, Any]
    retrieval_method: str
    candidate_limit: int
    evaluation_case_count: int
    latest_evaluation: dict[str, Any] | None = None


class KnowledgeEvaluationCaseCreate(BaseModel):
    name: str = Field(min_length=3, max_length=220)
    query: str = Field(min_length=2, max_length=1200)
    expected_source_id: str | None = None
    expected_document_id: str | None = None
    expected_terms: list[str] = Field(default_factory=list, max_length=20)
    role_code: str = Field(default="owner", min_length=2, max_length=80)
    permission_codes: list[str] = Field(default_factory=lambda: ["brain.retrieve"], max_length=100)
    top_k: int = Field(default=5, ge=1, le=10)
    enabled: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeEvaluationCaseRead(BaseModel):
    id: str
    name: str
    query: str
    expected_source_id: str | None
    expected_document_id: str | None
    expected_terms: list[str]
    role_code: str
    permission_codes: list[str]
    top_k: int
    enabled: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class KnowledgeEvaluationRunRead(BaseModel):
    id: str
    retrieval_method: str
    case_count: int
    passed_count: int
    pass_rate: float
    recall_at_k: float
    mrr: float
    results: list[dict[str, Any]]
    metadata: dict[str, Any]
    created_at: datetime
