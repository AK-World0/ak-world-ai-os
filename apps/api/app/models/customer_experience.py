from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class CustomerIdentity(Base):
    __tablename__ = "cx_customers"
    __table_args__ = (
        UniqueConstraint("tenant_id", "customer_key", name="uq_cx_customer_tenant_key"),
        UniqueConstraint("tenant_id", "duplicate_key", name="uq_cx_customer_duplicate"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    customer_key: Mapped[str] = mapped_column(String(140))
    duplicate_key: Mapped[str] = mapped_column(String(420))
    display_name: Mapped[str] = mapped_column(String(220), index=True)
    customer_type: Mapped[str] = mapped_column(String(40), default="organization", index=True)
    company_name: Mapped[str] = mapped_column(String(220), default="")
    primary_contact_name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    phone: Mapped[str | None] = mapped_column(String(80), index=True)
    industry: Mapped[str] = mapped_column(String(160), default="")
    plan_name: Mapped[str] = mapped_column(String(120), default="")
    lifecycle_status: Mapped[str] = mapped_column(String(40), default="active", index=True)
    health_score: Mapped[int] = mapped_column(Integer, default=80, index=True)
    preferred_channel: Mapped[str] = mapped_column(String(60), default="email")
    owner_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    customer_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CommunicationChannel(Base):
    __tablename__ = "cx_channels"
    __table_args__ = (UniqueConstraint("tenant_id", "channel_key", name="uq_cx_channel_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    channel_key: Mapped[str] = mapped_column(String(140))
    channel_type: Mapped[str] = mapped_column(String(60), index=True)
    provider: Mapped[str] = mapped_column(String(120), default="internal")
    display_name: Mapped[str] = mapped_column(String(180))
    external_identifier: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(40), default="disconnected", index=True)
    inbound_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    outbound_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    channel_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CustomerConversation(Base):
    __tablename__ = "cx_conversations"
    __table_args__ = (UniqueConstraint("tenant_id", "conversation_key", name="uq_cx_conversation_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_customers.id", ondelete="CASCADE"), index=True)
    channel_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_channels.id", ondelete="RESTRICT"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    conversation_key: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(260), default="")
    status: Mapped[str] = mapped_column(String(40), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(16), default="P3", index=True)
    intent: Mapped[str] = mapped_column(String(120), default="unknown", index=True)
    sentiment: Mapped[str] = mapped_column(String(40), default="neutral", index=True)
    ai_handling_state: Mapped[str] = mapped_column(String(40), default="unassigned", index=True)
    assigned_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_agent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_employees.id", ondelete="SET NULL"), index=True)
    unread_count: Mapped[int] = mapped_column(Integer, default=0)
    first_response_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    resolution_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    first_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    conversation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CustomerMessage(Base):
    __tablename__ = "cx_messages"
    __table_args__ = (
        UniqueConstraint("tenant_id", "message_key", name="uq_cx_message_tenant_key"),
        UniqueConstraint("tenant_id", "channel_message_id", name="uq_cx_message_channel_external"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="CASCADE"), index=True)
    message_key: Mapped[str] = mapped_column(String(180))
    channel_message_id: Mapped[str | None] = mapped_column(String(320), index=True)
    direction: Mapped[str] = mapped_column(String(32), default="inbound", index=True)
    sender_type: Mapped[str] = mapped_column(String(32), default="customer", index=True)
    sender_id: Mapped[str | None] = mapped_column(String(120), index=True)
    sender_name: Mapped[str] = mapped_column(String(200), default="")
    body_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="received", index=True)
    intent: Mapped[str] = mapped_column(String(120), default="unknown", index=True)
    sentiment: Mapped[str] = mapped_column(String(40), default="neutral", index=True)
    contains_sensitive_data: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    external_action: Mapped[bool] = mapped_column(Boolean, default=False)
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    message_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class SupportCase(Base):
    __tablename__ = "cx_cases"
    __table_args__ = (UniqueConstraint("tenant_id", "case_key", name="uq_cx_case_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_customers.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="SET NULL"), index=True)
    case_key: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(260), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="support", index=True)
    status: Mapped[str] = mapped_column(String(40), default="open", index=True)
    priority: Mapped[str] = mapped_column(String(16), default="P3", index=True)
    severity: Mapped[str] = mapped_column(String(40), default="medium", index=True)
    intent: Mapped[str] = mapped_column(String(120), default="support", index=True)
    sentiment: Mapped[str] = mapped_column(String(40), default="neutral", index=True)
    assigned_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_agent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_employees.id", ondelete="SET NULL"), index=True)
    sla_target_minutes: Mapped[int] = mapped_column(Integer, default=480)
    first_response_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    resolution_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    escalation_level: Mapped[str] = mapped_column(String(16), default="P4", index=True)
    resolution_summary: Mapped[str] = mapped_column(Text, default="")
    case_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class AIReplyDraft(Base):
    __tablename__ = "cx_reply_drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="CASCADE"), index=True)
    support_case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_cases.id", ondelete="SET NULL"), index=True)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True)
    draft_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    risk_level: Mapped[str] = mapped_column(String(16), default="P3", index=True)
    created_by_agent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("ai_employees.id", ondelete="SET NULL"), index=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    source_context: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    draft_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CustomerEscalation(Base):
    __tablename__ = "cx_escalations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_customers.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="SET NULL"), index=True)
    support_case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_cases.id", ondelete="SET NULL"), index=True)
    priority: Mapped[str] = mapped_column(String(16), default="P2", index=True)
    status: Mapped[str] = mapped_column(String(40), default="open", index=True)
    reason: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text, default="")
    required_action: Mapped[str] = mapped_column(Text, default="")
    assigned_user_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True)
    escalation_channel: Mapped[str] = mapped_column(String(40), default="app")
    external_triggered: Mapped[bool] = mapped_column(Boolean, default=False)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    escalation_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CustomerActivity(Base):
    __tablename__ = "cx_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_customers.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_conversations.id", ondelete="SET NULL"), index=True)
    support_case_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_cases.id", ondelete="SET NULL"), index=True)
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    title: Mapped[str] = mapped_column(String(260))
    summary: Mapped[str] = mapped_column(Text, default="")
    actor_type: Mapped[str] = mapped_column(String(32), default="system")
    actor_id: Mapped[str | None] = mapped_column(String(120), index=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
