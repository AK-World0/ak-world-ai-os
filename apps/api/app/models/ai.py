from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class AIProvider(Base):
    __tablename__ = "ai_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    provider_key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    adapter_type: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(32), default="disabled", index=True)
    external_execution: Mapped[bool] = mapped_column(Boolean, default=False)
    provider_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AIModelCatalog(Base):
    __tablename__ = "ai_model_catalog"
    __table_args__ = (UniqueConstraint("provider_id", "model_key", name="uq_ai_model_provider_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("ai_providers.id", ondelete="CASCADE"), index=True)
    model_key: Mapped[str] = mapped_column(String(120), index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    capability_class: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(32), default="disabled", index=True)
    context_window: Mapped[int] = mapped_column(Integer, default=8192)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=1024)
    input_cost_microusd_per_1k: Mapped[int] = mapped_column(Integer, default=0)
    output_cost_microusd_per_1k: Mapped[int] = mapped_column(Integer, default=0)
    supports_json: Mapped[bool] = mapped_column(Boolean, default=True)
    supports_tools: Mapped[bool] = mapped_column(Boolean, default=False)
    model_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AIRoutePolicy(Base):
    __tablename__ = "ai_route_policies"
    __table_args__ = (UniqueConstraint("tenant_id", "task_type", name="uq_ai_route_tenant_task"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    task_type: Mapped[str] = mapped_column(String(120), index=True)
    capability_class: Mapped[str] = mapped_column(String(80), index=True)
    primary_model_id: Mapped[str] = mapped_column(String(36), ForeignKey("ai_model_catalog.id", ondelete="RESTRICT"), index=True)
    fallback_model_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    max_input_chars: Mapped[int] = mapped_column(Integer, default=12000)
    max_output_tokens: Mapped[int] = mapped_column(Integer, default=700)
    max_cost_microusd: Mapped[int] = mapped_column(Integer, default=5000)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    policy_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AIExecution(Base):
    __tablename__ = "ai_executions"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_ai_execution_tenant_idempotency"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    requested_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    route_policy_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_route_policies.id", ondelete="SET NULL"), index=True)
    provider_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_providers.id", ondelete="SET NULL"), index=True)
    model_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_model_catalog.id", ondelete="SET NULL"), index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(180), index=True)
    task_type: Mapped[str] = mapped_column(String(120), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    input_preview: Mapped[str] = mapped_column(String(320), default="")
    input_characters: Mapped[int] = mapped_column(Integer, default=0)
    output_text: Mapped[str | None] = mapped_column(Text)
    output_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_microusd: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    safety_classification: Mapped[str] = mapped_column(String(80), default="safe_text_only", index=True)
    external_actions_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    execution_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AIUsageLedger(Base):
    __tablename__ = "ai_usage_ledger"
    __table_args__ = (UniqueConstraint("execution_id", name="uq_ai_usage_execution"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("ai_executions.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_providers.id", ondelete="SET NULL"), index=True)
    model_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_model_catalog.id", ondelete="SET NULL"), index=True)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_microusd: Mapped[int] = mapped_column(Integer, default=0)
    cost_type: Mapped[str] = mapped_column(String(32), default="estimated", index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
