from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class CoreCommunicationRequest(Base):
    __tablename__ = "core_communication_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_key", name="uq_core_communication_request_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="CASCADE"), index=True)
    reply_draft_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_reply_drafts.id", ondelete="SET NULL"), index=True)
    requested_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True)
    request_key: Mapped[str] = mapped_column(String(180))
    channel: Mapped[str] = mapped_column(String(60), default="email", index=True)
    recipient: Mapped[str] = mapped_column(String(320), default="")
    subject: Mapped[str] = mapped_column(String(300), default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="waiting_approval", index=True)
    delivery_mode: Mapped[str] = mapped_column(String(40), default="approval_only")
    outbound_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class FinanceRecord(Base):
    __tablename__ = "finance_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "record_key", name="uq_finance_record_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    linked_account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    record_key: Mapped[str] = mapped_column(String(180))
    record_type: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    currency: Mapped[str] = mapped_column(String(12), default="USD")
    amount_microunits: Mapped[int] = mapped_column(BigInteger, default=0)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    data_classification: Mapped[str] = mapped_column(String(32), default="internal", index=True)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    record_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class FinancePaymentRequest(Base):
    __tablename__ = "finance_payment_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_key", name="uq_finance_payment_request_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    finance_record_id: Mapped[str] = mapped_column(String(36), ForeignKey("finance_records.id", ondelete="CASCADE"), index=True)
    requested_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True)
    request_key: Mapped[str] = mapped_column(String(180))
    provider: Mapped[str] = mapped_column(String(80), default="manual")
    payment_action: Mapped[str] = mapped_column(String(40), default="collect")
    amount_microunits: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(12), default="USD")
    status: Mapped[str] = mapped_column(String(40), default="waiting_approval", index=True)
    execution_mode: Mapped[str] = mapped_column(String(40), default="approval_only")
    execution_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CompanyOperatingCycle(Base):
    __tablename__ = "company_operating_cycles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "cycle_key", name="uq_company_operating_cycle_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    created_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    cycle_key: Mapped[str] = mapped_column(String(180))
    horizon: Mapped[str] = mapped_column(String(40), default="weekly", index=True)
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    data_classification: Mapped[str] = mapped_column(String(32), default="internal", index=True)
    evidence_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    operating_plan: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ai_execution_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_executions.id", ondelete="SET NULL"), index=True)
    cycle_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CompanyActionRequest(Base):
    __tablename__ = "company_action_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_key", name="uq_company_action_request_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    operating_cycle_id: Mapped[str] = mapped_column(String(36), ForeignKey("company_operating_cycles.id", ondelete="CASCADE"), index=True)
    requested_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True)
    request_key: Mapped[str] = mapped_column(String(180))
    action_type: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    risk_level: Mapped[str] = mapped_column(String(16), default="P2", index=True)
    status: Mapped[str] = mapped_column(String(40), default="waiting_approval", index=True)
    execution_mode: Mapped[str] = mapped_column(String(40), default="approval_only")
    execution_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CoreRuntimeArtifact(Base):
    __tablename__ = "core_runtime_artifacts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "artifact_key", name="uq_core_runtime_artifact_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    finance_record_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("finance_records.id", ondelete="CASCADE"), index=True)
    operating_cycle_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("company_operating_cycles.id", ondelete="CASCADE"), index=True)
    ai_execution_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_executions.id", ondelete="SET NULL"), index=True)
    artifact_key: Mapped[str] = mapped_column(String(220))
    artifact_type: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(300))
    storage_path: Mapped[str] = mapped_column(String(900))
    content_type: Mapped[str] = mapped_column(String(160), default="application/json")
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(String(40), default="ready", index=True)
    artifact_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
