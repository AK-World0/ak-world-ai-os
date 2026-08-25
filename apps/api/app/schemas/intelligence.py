from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


ConversationMode = Literal["chat", "research", "company_brain", "executive"]
ResearchScope = Literal["internal", "manual_sources", "mixed", "web"]
ExecutiveHorizon = Literal["daily", "weekly", "monthly", "quarterly"]


class AIWorkspaceConversationCreate(BaseModel):
    title: str = Field(default="New intelligence conversation", min_length=2, max_length=220)
    mode: ConversationMode = "chat"
    project_id: str | None = Field(default=None, min_length=1, max_length=36)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIWorkspaceConversationRead(BaseModel):
    id: str
    conversation_key: str
    title: str
    mode: str
    status: str
    last_execution_id: str | None
    metadata: dict[str, Any]
    message_count: int
    created_at: datetime
    updated_at: datetime


class AIWorkspaceMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=6000)
    use_company_brain: bool = False
    brain_limit: int = Field(default=5, ge=1, le=10)
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=180)
    metadata: dict[str, Any] = Field(default_factory=dict)
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)


class AIWorkspaceMessageRead(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    execution_id: str | None
    metadata: dict[str, Any]
    created_at: datetime


class AIWorkspaceTurnRead(BaseModel):
    conversation: AIWorkspaceConversationRead
    user_message: AIWorkspaceMessageRead
    assistant_message: AIWorkspaceMessageRead
    execution_id: str
    provider_key: str
    model_key: str
    cost_microusd: int
    total_tokens: int


class ResearchSourceCreate(BaseModel):
    source_type: Literal["manual", "company_brain", "web_search", "web_page"] = "manual"
    title: str = Field(min_length=2, max_length=300)
    url: str | None = Field(default=None, max_length=2048)
    domain: str | None = Field(default=None, max_length=255)
    snippet: str = Field(default="", max_length=5000)
    trust_score: int = Field(default=50, ge=0, le=100)
    published_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResearchSourceRead(BaseModel):
    id: str
    research_session_id: str
    source_type: str
    title: str
    url: str | None
    domain: str | None
    snippet: str
    trust_score: int
    published_at: datetime | None
    retrieved_at: datetime
    metadata: dict[str, Any]
    created_at: datetime


class ResearchSessionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=220)
    query: str = Field(min_length=3, max_length=3000)
    requested_scope: ResearchScope = "mixed"
    sources: list[ResearchSourceCreate] = Field(default_factory=list, max_length=30)
    include_company_brain: bool = True
    brain_limit: int = Field(default=5, ge=1, le=10)
    queue_when_ready: bool = True
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResearchRunRequest(BaseModel):
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=180)


class ResearchCitationRead(BaseModel):
    id: str
    research_session_id: str
    research_source_id: str
    execution_id: str | None
    rank: int
    claim_key: str
    excerpt: str
    metadata: dict[str, Any]
    created_at: datetime


class ResearchSessionRead(BaseModel):
    id: str
    session_key: str
    title: str
    query: str
    status: str
    requested_scope: str
    job_run_id: str | None
    final_execution_id: str | None
    result_summary: str | None
    source_count: int
    citation_count: int
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class ExecutiveCycleCreate(BaseModel):
    horizon: ExecutiveHorizon = "daily"
    objective: str = Field(default="Review company state, identify risks, and prioritize governed next actions.", max_length=1200)
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=180)


class ExecutiveObservationRead(BaseModel):
    id: str
    observation_key: str
    observation_type: str
    title: str
    summary: str
    severity: str
    status: str
    evidence: dict[str, Any]
    created_at: datetime
    resolved_at: datetime | None


class ExecutivePlanRead(BaseModel):
    id: str
    plan_key: str
    title: str
    horizon: str
    status: str
    objective: str
    summary: str
    priorities: list[dict[str, Any]]
    risks: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    execution_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class AstraRunEventRead(BaseModel):
    code: str
    label: str
    category: str = "system"
    detail: str | None = None
    at: str


class AstraRunRead(BaseModel):
    run_id: str
    status: str
    cancel_requested: bool = False
    plan_code: str | None = None
    mode: str = "smart"
    conversation_id: str | None = None
    client_turn_id: str | None = None
    events: list[AstraRunEventRead] = Field(default_factory=list)
    partial_text: str = ""
    created_at: str | None = None
    updated_at: str | None = None


class AstraVoiceTranscriptCreate(BaseModel):
    user_text: str = Field(min_length=1, max_length=12000)
    assistant_text: str = Field(min_length=1, max_length=24000)
    metadata: dict[str, Any] = Field(default_factory=dict)
