from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

Priority = Literal["P1", "P2", "P3", "P4"]
ConversationStatus = Literal["open", "pending_customer", "pending_human", "resolved", "closed"]
CaseStatus = Literal["new", "open", "in_progress", "waiting_customer", "waiting_approval", "resolved", "closed"]


class CustomerOverview(BaseModel):
    customers: int
    active_channels: int
    open_conversations: int
    unread_messages: int
    ai_handling: int
    human_assigned: int
    open_cases: int
    critical_cases: int
    sla_breaches: int
    open_escalations: int
    reply_drafts_held: int
    average_health_score: int
    median_first_response_seconds: int | None
    conversation_status_counts: dict[str, int]
    case_status_counts: dict[str, int]
    channel_counts: dict[str, int]
    intent_counts: dict[str, int]


class CustomerCreate(BaseModel):
    customer_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str | None = None
    display_name: str = Field(min_length=2, max_length=220)
    customer_type: Literal["organization", "person"] = "organization"
    company_name: str = Field(default="", max_length=220)
    primary_contact_name: str = Field(default="", max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=80)
    industry: str = Field(default="", max_length=160)
    plan_name: str = Field(default="", max_length=120)
    lifecycle_status: str = Field(default="active", max_length=40)
    health_score: int = Field(default=80, ge=0, le=100)
    preferred_channel: str = Field(default="email", max_length=60)
    owner_user_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CustomerUpdate(BaseModel):
    account_id: str | None = None
    display_name: str | None = Field(default=None, min_length=2, max_length=220)
    company_name: str | None = Field(default=None, max_length=220)
    primary_contact_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=80)
    industry: str | None = Field(default=None, max_length=160)
    plan_name: str | None = Field(default=None, max_length=120)
    lifecycle_status: str | None = Field(default=None, max_length=40)
    health_score: int | None = Field(default=None, ge=0, le=100)
    preferred_channel: str | None = Field(default=None, max_length=60)
    owner_user_id: str | None = None
    metadata: dict[str, Any] | None = None
    is_active: bool | None = None


class CustomerRead(BaseModel):
    id: str
    account_id: str | None
    account_name: str | None
    customer_key: str
    display_name: str
    customer_type: str
    company_name: str
    primary_contact_name: str
    email: str | None
    phone: str | None
    industry: str
    plan_name: str
    lifecycle_status: str
    health_score: int
    preferred_channel: str
    owner_user_id: str | None
    metadata: dict[str, Any]
    is_active: bool
    conversation_count: int
    open_case_count: int
    created_at: datetime
    updated_at: datetime


class ChannelCreate(BaseModel):
    channel_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    channel_type: str = Field(min_length=2, max_length=60)
    provider: str = Field(default="internal", max_length=120)
    display_name: str = Field(min_length=2, max_length=180)
    external_identifier: str | None = Field(default=None, max_length=320)
    status: Literal["disconnected", "connected", "degraded", "disabled"] = "disconnected"
    inbound_enabled: bool = False
    outbound_enabled: bool = False
    scopes: list[str] = Field(default_factory=list, max_length=50)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChannelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=180)
    status: Literal["disconnected", "connected", "degraded", "disabled"] | None = None
    inbound_enabled: bool | None = None
    outbound_enabled: bool | None = None
    scopes: list[str] | None = None
    last_error: str | None = Field(default=None, max_length=4000)
    metadata: dict[str, Any] | None = None


class ChannelRead(BaseModel):
    id: str
    channel_key: str
    channel_type: str
    provider: str
    display_name: str
    external_identifier: str | None
    status: str
    inbound_enabled: bool
    outbound_enabled: bool
    scopes: list[str]
    last_sync_at: datetime | None
    last_error: str
    metadata: dict[str, Any]
    open_conversation_count: int
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    conversation_key: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    customer_id: str
    channel_id: str
    account_id: str | None = None
    subject: str = Field(default="", max_length=260)
    status: ConversationStatus = "open"
    priority: Priority = "P3"
    intent: str = Field(default="unknown", max_length=120)
    sentiment: str = Field(default="neutral", max_length=40)
    ai_handling_state: str = Field(default="unassigned", max_length=40)
    assigned_user_id: str | None = None
    assigned_agent_id: str | None = None
    first_response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversationUpdate(BaseModel):
    subject: str | None = Field(default=None, max_length=260)
    status: ConversationStatus | None = None
    priority: Priority | None = None
    intent: str | None = Field(default=None, max_length=120)
    sentiment: str | None = Field(default=None, max_length=40)
    ai_handling_state: str | None = Field(default=None, max_length=40)
    assigned_user_id: str | None = None
    assigned_agent_id: str | None = None
    unread_count: int | None = Field(default=None, ge=0)
    first_response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    metadata: dict[str, Any] | None = None


class ConversationRead(BaseModel):
    id: str
    conversation_key: str
    customer_id: str
    customer_name: str
    customer_health_score: int
    channel_id: str
    channel_type: str
    channel_name: str
    account_id: str | None
    account_name: str | None
    subject: str
    status: str
    priority: str
    intent: str
    sentiment: str
    ai_handling_state: str
    assigned_user_id: str | None
    assigned_user_name: str | None
    assigned_agent_id: str | None
    assigned_agent_name: str | None
    unread_count: int
    first_response_due_at: datetime | None
    resolution_due_at: datetime | None
    first_responded_at: datetime | None
    resolved_at: datetime | None
    last_message_at: datetime | None
    last_message_preview: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    message_key: str = Field(min_length=2, max_length=180, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    channel_message_id: str | None = Field(default=None, max_length=320)
    direction: Literal["inbound", "outbound", "internal"] = "inbound"
    sender_type: Literal["customer", "human", "agent", "system"] = "customer"
    sender_id: str | None = Field(default=None, max_length=120)
    sender_name: str = Field(default="", max_length=200)
    body_text: str = Field(min_length=1, max_length=30000)
    status: Literal["received", "draft", "held", "internal", "approved"] = "received"
    intent: str = Field(default="unknown", max_length=120)
    sentiment: str = Field(default="neutral", max_length=40)
    contains_sensitive_data: bool = False
    external_action: bool = False
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_external_boundary(self) -> "MessageCreate":
        if self.external_action:
            raise ValueError("External message delivery is disabled in this sprint")
        if self.direction == "outbound" and self.status not in {"draft", "held", "approved"}:
            raise ValueError("Outbound messages may only be stored as draft, held or approved internal records")
        return self


class MessageRead(BaseModel):
    id: str
    conversation_id: str
    message_key: str
    channel_message_id: str | None
    direction: str
    sender_type: str
    sender_id: str | None
    sender_name: str
    body_text: str
    status: str
    intent: str
    sentiment: str
    contains_sensitive_data: bool
    external_action: bool
    attachments: list[dict[str, Any]]
    metadata: dict[str, Any]
    created_at: datetime


class CaseCreate(BaseModel):
    case_key: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    customer_id: str
    conversation_id: str | None = None
    title: str = Field(min_length=2, max_length=260)
    description: str = Field(default="", max_length=10000)
    category: str = Field(default="support", max_length=100)
    status: CaseStatus = "open"
    priority: Priority = "P3"
    severity: str = Field(default="medium", max_length=40)
    intent: str = Field(default="support", max_length=120)
    sentiment: str = Field(default="neutral", max_length=40)
    assigned_user_id: str | None = None
    assigned_agent_id: str | None = None
    sla_target_minutes: int = Field(default=480, ge=5, le=43200)
    first_response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    escalation_level: Priority = "P4"
    metadata: dict[str, Any] = Field(default_factory=dict)


class CaseUpdate(BaseModel):
    status: CaseStatus | None = None
    priority: Priority | None = None
    severity: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=100)
    intent: str | None = Field(default=None, max_length=120)
    sentiment: str | None = Field(default=None, max_length=40)
    assigned_user_id: str | None = None
    assigned_agent_id: str | None = None
    first_response_at: datetime | None = None
    first_response_due_at: datetime | None = None
    resolution_due_at: datetime | None = None
    escalation_level: Priority | None = None
    resolution_summary: str | None = Field(default=None, max_length=10000)
    metadata: dict[str, Any] | None = None


class CaseRead(BaseModel):
    id: str
    case_key: str
    customer_id: str
    customer_name: str
    conversation_id: str | None
    conversation_subject: str | None
    title: str
    description: str
    category: str
    status: str
    priority: str
    severity: str
    intent: str
    sentiment: str
    assigned_user_id: str | None
    assigned_user_name: str | None
    assigned_agent_id: str | None
    assigned_agent_name: str | None
    sla_target_minutes: int
    first_response_due_at: datetime | None
    resolution_due_at: datetime | None
    first_response_at: datetime | None
    resolved_at: datetime | None
    escalation_level: str
    resolution_summary: str
    sla_state: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ReplyDraftCreate(BaseModel):
    conversation_id: str
    support_case_id: str | None = None
    draft_text: str = Field(min_length=1, max_length=30000)
    risk_level: Priority = "P3"
    created_by_agent_id: str | None = None
    source_context: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReplyDraftReview(BaseModel):
    decision: Literal["approve", "reject", "use"]
    note: str | None = Field(default=None, max_length=4000)


class ReplyDraftRead(BaseModel):
    id: str
    conversation_id: str
    customer_name: str
    support_case_id: str | None
    approval_request_id: str | None
    draft_text: str
    status: str
    risk_level: str
    created_by_agent_id: str | None
    reviewed_by_user_id: str | None
    source_context: list[dict[str, Any]]
    warnings: list[str]
    metadata: dict[str, Any]
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EscalationCreate(BaseModel):
    customer_id: str
    conversation_id: str | None = None
    support_case_id: str | None = None
    priority: Priority = "P2"
    reason: str = Field(min_length=2, max_length=10000)
    summary: str = Field(default="", max_length=10000)
    required_action: str = Field(default="", max_length=10000)
    assigned_user_id: str | None = None
    escalation_channel: Literal["app", "internal", "whatsapp", "call"] = "app"
    due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class EscalationUpdate(BaseModel):
    action: Literal["acknowledge", "resolve", "cancel", "reopen"]
    note: str | None = Field(default=None, max_length=4000)


class EscalationRead(BaseModel):
    id: str
    customer_id: str
    customer_name: str
    conversation_id: str | None
    support_case_id: str | None
    priority: str
    status: str
    reason: str
    summary: str
    required_action: str
    assigned_user_id: str | None
    assigned_user_name: str | None
    escalation_channel: str
    external_triggered: bool
    due_at: datetime | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CustomerActivityRead(BaseModel):
    id: str
    customer_id: str
    conversation_id: str | None
    support_case_id: str | None
    event_type: str
    title: str
    summary: str
    actor_type: str
    actor_id: str | None
    evidence: dict[str, Any]
    created_at: datetime
