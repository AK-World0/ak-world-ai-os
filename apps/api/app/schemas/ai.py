from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AIProviderRead(BaseModel):
    id: str
    provider_key: str
    display_name: str
    adapter_type: str
    status: str
    external_execution: bool
    metadata: dict[str, Any]


class AIModelRead(BaseModel):
    id: str
    provider_id: str
    provider_key: str
    model_key: str
    display_name: str
    capability_class: str
    status: str
    context_window: int
    max_output_tokens: int
    input_cost_microusd_per_1k: int
    output_cost_microusd_per_1k: int
    supports_json: bool
    supports_tools: bool
    metadata: dict[str, Any]


class AIRoutePolicyRead(BaseModel):
    id: str
    task_type: str
    capability_class: str
    primary_model_id: str
    primary_model_key: str
    fallback_model_ids: list[str]
    max_input_chars: int
    max_output_tokens: int
    max_cost_microusd: int
    enabled: bool
    metadata: dict[str, Any]


class AIExecutionCreate(BaseModel):
    task_type: Literal["text.safe_analysis", "text.company_brain_analysis"] = "text.safe_analysis"
    input_text: str = Field(min_length=1, max_length=12000)
    instruction: str | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=180)
    max_output_tokens: int | None = Field(default=None, ge=64, le=1200)
    metadata: dict[str, Any] = Field(default_factory=dict)
    brain_query: str | None = Field(default=None, min_length=2, max_length=1200)
    brain_limit: int = Field(default=5, ge=1, le=10)
    brain_source_ids: list[str] = Field(default_factory=list, max_length=50)


class AIExecutionRead(BaseModel):
    id: str
    task_type: str
    status: str
    provider_key: str | None
    provider_name: str | None
    model_key: str | None
    model_name: str | None
    idempotency_key: str | None
    input_preview: str
    input_characters: int
    output_text: str | None
    output_data: dict[str, Any]
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_microusd: int
    latency_ms: int
    safety_classification: str
    external_actions_allowed: bool
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class AIUsageSummary(BaseModel):
    period_days: int
    execution_count: int
    successful_count: int
    failed_count: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_microusd: int
    cost_usd: float
    by_model: list[dict[str, Any]]


class AIGatewayStatus(BaseModel):
    gateway_status: str
    safe_task_types: list[str]
    external_provider_execution_enabled: bool
    provider_count: int
    active_provider_count: int
    model_count: int
    active_model_count: int
    routing_policy_count: int
    safety_rules: list[str]
