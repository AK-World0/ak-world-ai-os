from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Priority = Literal["P1", "P2", "P3", "P4"]
OwnerType = Literal["human", "agent", "system"]
LeadStatus = Literal["discovered", "researching", "enriched", "qualified", "human_review", "rejected", "converted"]
OpportunityStage = Literal["qualified", "contacted", "meeting", "proposal", "negotiation", "won", "lost"]
SignalStatus = Literal["new", "reviewed", "converted", "dismissed"]


def clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class RevenueAccountCreate(BaseModel):
    account_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    website: str | None = Field(default=None, max_length=500)
    industry: str = Field(default="", max_length=160)
    country: str = Field(default="", max_length=120)
    city: str = Field(default="", max_length=120)
    employee_band: str = Field(default="", max_length=80)
    source: str = Field(default="manual", max_length=160)
    lifecycle_status: str = Field(default="prospect", max_length=40)
    account_health: str = Field(default="unknown", max_length=40)
    icp_score: int = Field(default=0, ge=0, le=100)
    owner_type: OwnerType = "human"
    owner_id: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)

    _domain = field_validator("domain", mode="before")(clean_optional_text)
    _website = field_validator("website", mode="before")(clean_optional_text)


class RevenueAccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    website: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=160)
    country: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=120)
    employee_band: str | None = Field(default=None, max_length=80)
    source: str | None = Field(default=None, max_length=160)
    lifecycle_status: str | None = Field(default=None, max_length=40)
    account_health: str | None = Field(default=None, max_length=40)
    icp_score: int | None = Field(default=None, ge=0, le=100)
    owner_type: OwnerType | None = None
    owner_id: str | None = Field(default=None, max_length=120)
    metadata: dict[str, Any] | None = None
    is_active: bool | None = None


class RevenueAccountRead(BaseModel):
    id: str
    account_key: str
    name: str
    domain: str | None
    website: str | None
    industry: str
    country: str
    city: str
    employee_band: str
    source: str
    lifecycle_status: str
    account_health: str
    icp_score: int
    owner_type: str
    owner_id: str | None
    metadata: dict[str, Any]
    is_active: bool
    contact_count: int = 0
    opportunity_count: int = 0
    open_pipeline_cents: int = 0
    created_at: datetime
    updated_at: datetime


class RevenueContactCreate(BaseModel):
    contact_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str | None = None
    full_name: str = Field(min_length=2, max_length=200)
    job_title: str = Field(default="", max_length=180)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=80)
    relationship_role: str = Field(default="stakeholder", max_length=80)
    verification_status: str = Field(default="unverified", max_length=40)
    source: str = Field(default="manual", max_length=160)
    is_primary: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    _email = field_validator("email", mode="before")(clean_optional_text)
    _phone = field_validator("phone", mode="before")(clean_optional_text)


class RevenueContactUpdate(BaseModel):
    account_id: str | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    job_title: str | None = Field(default=None, max_length=180)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=80)
    relationship_role: str | None = Field(default=None, max_length=80)
    verification_status: str | None = Field(default=None, max_length=40)
    source: str | None = Field(default=None, max_length=160)
    is_primary: bool | None = None
    metadata: dict[str, Any] | None = None


class RevenueContactRead(BaseModel):
    id: str
    account_id: str | None
    account_name: str | None = None
    contact_key: str
    full_name: str
    job_title: str
    email: str | None
    phone: str | None
    relationship_role: str
    verification_status: str
    source: str
    is_primary: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueSignalCreate(BaseModel):
    signal_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str | None = None
    signal_type: str = Field(min_length=2, max_length=80)
    title: str = Field(min_length=3, max_length=240)
    market: str = Field(default="", max_length=160)
    summary: str = Field(default="", max_length=6000)
    score: int = Field(default=0, ge=0, le=100)
    confidence: int = Field(default=0, ge=0, le=100)
    source_label: str = Field(default="", max_length=180)
    source_url: str | None = Field(default=None, max_length=800)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    status: SignalStatus = "new"
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueSignalUpdate(BaseModel):
    account_id: str | None = None
    signal_type: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, min_length=3, max_length=240)
    market: str | None = Field(default=None, max_length=160)
    summary: str | None = Field(default=None, max_length=6000)
    score: int | None = Field(default=None, ge=0, le=100)
    confidence: int | None = Field(default=None, ge=0, le=100)
    source_label: str | None = Field(default=None, max_length=180)
    source_url: str | None = Field(default=None, max_length=800)
    evidence: list[dict[str, Any]] | None = None
    status: SignalStatus | None = None
    metadata: dict[str, Any] | None = None


class RevenueSignalRead(BaseModel):
    id: str
    signal_key: str
    account_id: str | None
    account_name: str | None = None
    lead_id: str | None
    signal_type: str
    title: str
    market: str
    summary: str
    score: int
    confidence: int
    source_label: str
    source_url: str | None
    evidence: list[dict[str, Any]]
    status: str
    metadata: dict[str, Any]
    detected_at: datetime
    updated_at: datetime


class RevenueLeadCreate(BaseModel):
    lead_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str | None = None
    contact_id: str | None = None
    company_name: str = Field(min_length=2, max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    market: str = Field(default="", max_length=160)
    source: str = Field(default="manual", max_length=160)
    source_url: str | None = Field(default=None, max_length=800)
    status: LeadStatus = "discovered"
    fit_score: int = Field(default=0, ge=0, le=100)
    confidence: int = Field(default=0, ge=0, le=100)
    buying_signals: list[str] = Field(default_factory=list)
    qualification_summary: str = Field(default="", max_length=8000)
    qualification_evidence: list[dict[str, Any]] = Field(default_factory=list)
    owner_type: OwnerType = "agent"
    owner_id: str | None = Field(default=None, max_length=120)
    next_action: str = Field(default="", max_length=4000)
    due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    _domain = field_validator("domain", mode="before")(clean_optional_text)


class RevenueLeadUpdate(BaseModel):
    account_id: str | None = None
    contact_id: str | None = None
    company_name: str | None = Field(default=None, min_length=2, max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    market: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, max_length=160)
    source_url: str | None = Field(default=None, max_length=800)
    status: LeadStatus | None = None
    fit_score: int | None = Field(default=None, ge=0, le=100)
    confidence: int | None = Field(default=None, ge=0, le=100)
    buying_signals: list[str] | None = None
    qualification_summary: str | None = Field(default=None, max_length=8000)
    qualification_evidence: list[dict[str, Any]] | None = None
    owner_type: OwnerType | None = None
    owner_id: str | None = Field(default=None, max_length=120)
    next_action: str | None = Field(default=None, max_length=4000)
    due_at: datetime | None = None
    metadata: dict[str, Any] | None = None


class RevenueLeadRead(BaseModel):
    id: str
    lead_key: str
    account_id: str | None
    contact_id: str | None
    company_name: str
    domain: str | None
    market: str
    source: str
    source_url: str | None
    status: str
    fit_score: int
    confidence: int
    buying_signals: list[str]
    qualification_summary: str
    qualification_evidence: list[dict[str, Any]]
    duplicate_status: str
    owner_type: str
    owner_id: str | None
    next_action: str
    due_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueOpportunityCreate(BaseModel):
    opportunity_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str
    primary_contact_id: str | None = None
    source_lead_id: str | None = None
    name: str = Field(min_length=3, max_length=240)
    stage: OpportunityStage = "qualified"
    value_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    probability: int = Field(default=10, ge=0, le=100)
    service_scope: list[str] = Field(default_factory=list)
    owner_type: OwnerType = "human"
    owner_id: str | None = Field(default=None, max_length=120)
    next_action: str = Field(default="", max_length=4000)
    expected_close_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueOpportunityUpdate(BaseModel):
    primary_contact_id: str | None = None
    name: str | None = Field(default=None, min_length=3, max_length=240)
    stage: OpportunityStage | None = None
    value_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    probability: int | None = Field(default=None, ge=0, le=100)
    service_scope: list[str] | None = None
    owner_type: OwnerType | None = None
    owner_id: str | None = Field(default=None, max_length=120)
    next_action: str | None = Field(default=None, max_length=4000)
    expected_close_at: datetime | None = None
    loss_reason: str | None = Field(default=None, max_length=4000)
    metadata: dict[str, Any] | None = None


class RevenueOpportunityRead(BaseModel):
    id: str
    opportunity_key: str
    account_id: str
    account_name: str
    primary_contact_id: str | None
    primary_contact_name: str | None = None
    source_lead_id: str | None
    name: str
    stage: str
    value_cents: int
    currency: str
    probability: int
    service_scope: list[str]
    owner_type: str
    owner_id: str | None
    next_action: str
    expected_close_at: datetime | None
    closed_at: datetime | None
    loss_reason: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueActivityCreate(BaseModel):
    account_id: str | None = None
    contact_id: str | None = None
    lead_id: str | None = None
    opportunity_id: str | None = None
    activity_type: str = Field(min_length=2, max_length=80)
    channel: str = Field(default="internal", max_length=80)
    direction: str = Field(default="internal", max_length=32)
    status: str = Field(default="completed", max_length=40)
    subject: str = Field(default="", max_length=240)
    summary: str = Field(default="", max_length=8000)
    actor_type: OwnerType = "human"
    actor_id: str | None = Field(default=None, max_length=120)
    due_at: datetime | None = None
    completed_at: datetime | None = None
    external_id: str | None = Field(default=None, max_length=220)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueActivityRead(BaseModel):
    id: str
    account_id: str | None
    account_name: str | None = None
    contact_id: str | None
    lead_id: str | None
    opportunity_id: str | None
    activity_type: str
    channel: str
    direction: str
    status: str
    subject: str
    summary: str
    actor_type: str
    actor_id: str | None
    due_at: datetime | None
    completed_at: datetime | None
    external_id: str | None
    metadata: dict[str, Any]
    created_at: datetime


class RevenueFollowUpCreate(BaseModel):
    account_id: str | None = None
    contact_id: str | None = None
    opportunity_id: str | None = None
    channel: str = Field(default="email", max_length=80)
    purpose: str = Field(min_length=3, max_length=240)
    owner_type: OwnerType = "human"
    owner_id: str | None = Field(default=None, max_length=120)
    scheduled_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueFollowUpUpdate(BaseModel):
    status: Literal["scheduled", "due", "completed", "cancelled"] | None = None
    channel: str | None = Field(default=None, max_length=80)
    purpose: str | None = Field(default=None, min_length=3, max_length=240)
    owner_type: OwnerType | None = None
    owner_id: str | None = Field(default=None, max_length=120)
    scheduled_at: datetime | None = None
    outcome: str | None = Field(default=None, max_length=8000)
    metadata: dict[str, Any] | None = None


class RevenueFollowUpRead(BaseModel):
    id: str
    account_id: str | None
    account_name: str | None = None
    contact_id: str | None
    contact_name: str | None = None
    opportunity_id: str | None
    opportunity_name: str | None = None
    channel: str
    status: str
    purpose: str
    owner_type: str
    owner_id: str | None
    scheduled_at: datetime
    completed_at: datetime | None
    outcome: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueMeetingCreate(BaseModel):
    meeting_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    account_id: str | None = None
    opportunity_id: str | None = None
    title: str = Field(min_length=3, max_length=240)
    status: Literal["scheduled", "preparing", "completed", "cancelled", "no_show"] = "scheduled"
    starts_at: datetime
    ends_at: datetime | None = None
    attendees: list[dict[str, Any]] = Field(default_factory=list)
    agenda: str = Field(default="", max_length=8000)
    prep_brief: str = Field(default="", max_length=12000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueMeetingUpdate(BaseModel):
    status: Literal["scheduled", "preparing", "completed", "cancelled", "no_show"] | None = None
    title: str | None = Field(default=None, min_length=3, max_length=240)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    attendees: list[dict[str, Any]] | None = None
    agenda: str | None = Field(default=None, max_length=8000)
    prep_brief: str | None = Field(default=None, max_length=12000)
    outcome: str | None = Field(default=None, max_length=12000)
    follow_up_summary: str | None = Field(default=None, max_length=12000)
    metadata: dict[str, Any] | None = None


class RevenueMeetingRead(BaseModel):
    id: str
    meeting_key: str
    account_id: str | None
    account_name: str | None = None
    opportunity_id: str | None
    opportunity_name: str | None = None
    title: str
    status: str
    starts_at: datetime
    ends_at: datetime | None
    attendees: list[dict[str, Any]]
    agenda: str
    prep_brief: str
    outcome: str
    follow_up_summary: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueProposalCreate(BaseModel):
    proposal_number: str = Field(min_length=2, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    account_id: str
    opportunity_id: str | None = None
    title: str = Field(min_length=3, max_length=240)
    status: Literal["draft", "review", "approved", "sent", "accepted", "rejected", "expired"] = "draft"
    value_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    scope: list[str] = Field(default_factory=list)
    executive_summary: str = Field(default="", max_length=12000)
    valid_until: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueProposalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=240)
    status: Literal["draft", "review", "approved", "sent", "accepted", "rejected", "expired"] | None = None
    value_cents: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=8)
    scope: list[str] | None = None
    executive_summary: str | None = Field(default=None, max_length=12000)
    valid_until: datetime | None = None
    metadata: dict[str, Any] | None = None


class RevenueProposalRead(BaseModel):
    id: str
    proposal_number: str
    account_id: str
    account_name: str
    opportunity_id: str | None
    opportunity_name: str | None = None
    approval_request_id: str | None
    title: str
    status: str
    value_cents: int
    currency: str
    scope: list[str]
    executive_summary: str
    valid_until: datetime | None
    sent_at: datetime | None
    accepted_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueHandoffCreate(BaseModel):
    lead_id: str | None = None
    opportunity_id: str | None = None
    from_type: Literal["agent", "human", "system"] = "agent"
    from_id: str = Field(min_length=2, max_length=120)
    to_type: Literal["human", "agent", "system"] = "human"
    to_id: str = Field(min_length=2, max_length=120)
    priority: Priority = "P2"
    title: str = Field(min_length=3, max_length=240)
    reason: str = Field(default="", max_length=8000)
    summary: str = Field(default="", max_length=12000)
    required_action: str = Field(default="", max_length=8000)
    due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RevenueHandoffRead(BaseModel):
    id: str
    lead_id: str | None
    opportunity_id: str | None
    from_type: str
    from_id: str
    to_type: str
    to_id: str
    priority: str
    status: str
    title: str
    reason: str
    summary: str
    required_action: str
    due_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class RevenueDuplicateCheck(BaseModel):
    entity_type: Literal["account", "contact", "lead"]
    name: str = Field(default="", max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    email: str | None = Field(default=None, max_length=320)
    country: str = Field(default="", max_length=120)


class RevenueDuplicateResult(BaseModel):
    duplicate: bool
    duplicate_type: str
    matched_id: str | None = None
    matched_label: str | None = None
    fingerprint: str


class LeadPromoteRequest(BaseModel):
    opportunity_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    opportunity_name: str = Field(min_length=3, max_length=240)
    value_cents: int = Field(default=0, ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    probability: int = Field(default=20, ge=0, le=100)
    service_scope: list[str] = Field(default_factory=list)
    owner_type: OwnerType = "human"
    owner_id: str | None = Field(default=None, max_length=120)
    next_action: str = Field(default="Human discovery review", max_length=4000)


class RevenueSignalConvertRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=220)
    domain: str | None = Field(default=None, max_length=220)
    country: str = Field(default="", max_length=120)
    industry: str = Field(default="", max_length=160)
    account_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    lead_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    owner_id: str | None = Field(default=None, max_length=120)


class RevenueOverview(BaseModel):
    accounts: int
    contacts: int
    signals_new: int
    leads_total: int
    leads_qualified: int
    leads_human_review: int
    duplicate_blocks: int
    opportunities_open: int
    pipeline_value_cents: int
    weighted_pipeline_cents: int
    followups_due: int
    meetings_upcoming: int
    proposals_active: int
    proposals_pending_approval: int
    won_value_cents: int
    stage_counts: dict[str, int]
    lead_status_counts: dict[str, int]
    market_counts: dict[str, int]
