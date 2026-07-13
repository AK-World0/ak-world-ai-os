from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class RevenueAccount(Base):
    __tablename__ = "revenue_accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "account_key", name="uq_revenue_account_tenant_key"),
        UniqueConstraint("tenant_id", "duplicate_key", name="uq_revenue_account_duplicate"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_key: Mapped[str] = mapped_column(String(120))
    duplicate_key: Mapped[str] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(String(220), index=True)
    domain: Mapped[str | None] = mapped_column(String(220), index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    industry: Mapped[str] = mapped_column(String(160), default="")
    country: Mapped[str] = mapped_column(String(120), default="", index=True)
    city: Mapped[str] = mapped_column(String(120), default="")
    employee_band: Mapped[str] = mapped_column(String(80), default="")
    source: Mapped[str] = mapped_column(String(160), default="manual")
    lifecycle_status: Mapped[str] = mapped_column(String(40), default="prospect", index=True)
    account_health: Mapped[str] = mapped_column(String(40), default="unknown", index=True)
    icp_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    owner_type: Mapped[str] = mapped_column(String(32), default="human")
    owner_id: Mapped[str | None] = mapped_column(String(120), index=True)
    account_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueContact(Base):
    __tablename__ = "revenue_contacts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "contact_key", name="uq_revenue_contact_tenant_key"),
        UniqueConstraint("tenant_id", "duplicate_key", name="uq_revenue_contact_duplicate"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    contact_key: Mapped[str] = mapped_column(String(120))
    duplicate_key: Mapped[str] = mapped_column(String(360))
    full_name: Mapped[str] = mapped_column(String(200), index=True)
    job_title: Mapped[str] = mapped_column(String(180), default="")
    email: Mapped[str | None] = mapped_column(String(320), index=True)
    phone: Mapped[str | None] = mapped_column(String(80))
    relationship_role: Mapped[str] = mapped_column(String(80), default="stakeholder")
    verification_status: Mapped[str] = mapped_column(String(40), default="unverified", index=True)
    source: Mapped[str] = mapped_column(String(160), default="manual")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    contact_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueSignal(Base):
    __tablename__ = "revenue_signals"
    __table_args__ = (UniqueConstraint("tenant_id", "signal_key", name="uq_revenue_signal_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    signal_key: Mapped[str] = mapped_column(String(140))
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    lead_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_leads.id", ondelete="SET NULL"), index=True)
    signal_type: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(240))
    market: Mapped[str] = mapped_column(String(160), default="", index=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    source_label: Mapped[str] = mapped_column(String(180), default="")
    source_url: Mapped[str | None] = mapped_column(String(800))
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="new", index=True)
    signal_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueLead(Base):
    __tablename__ = "revenue_leads"
    __table_args__ = (
        UniqueConstraint("tenant_id", "lead_key", name="uq_revenue_lead_tenant_key"),
        UniqueConstraint("tenant_id", "duplicate_fingerprint", name="uq_revenue_lead_duplicate"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    contact_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_contacts.id", ondelete="SET NULL"), index=True)
    lead_key: Mapped[str] = mapped_column(String(140))
    duplicate_fingerprint: Mapped[str] = mapped_column(String(360))
    company_name: Mapped[str] = mapped_column(String(220), index=True)
    domain: Mapped[str | None] = mapped_column(String(220), index=True)
    market: Mapped[str] = mapped_column(String(160), default="", index=True)
    source: Mapped[str] = mapped_column(String(160), default="manual")
    source_url: Mapped[str | None] = mapped_column(String(800))
    status: Mapped[str] = mapped_column(String(40), default="discovered", index=True)
    fit_score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    buying_signals: Mapped[list[str]] = mapped_column(JSON, default=list)
    qualification_summary: Mapped[str] = mapped_column(Text, default="")
    qualification_evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    duplicate_status: Mapped[str] = mapped_column(String(40), default="clear", index=True)
    owner_type: Mapped[str] = mapped_column(String(32), default="agent")
    owner_id: Mapped[str | None] = mapped_column(String(120), index=True)
    next_action: Mapped[str] = mapped_column(Text, default="")
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    lead_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueOpportunity(Base):
    __tablename__ = "revenue_opportunities"
    __table_args__ = (UniqueConstraint("tenant_id", "opportunity_key", name="uq_revenue_opportunity_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="CASCADE"), index=True)
    primary_contact_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_contacts.id", ondelete="SET NULL"), index=True)
    source_lead_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_leads.id", ondelete="SET NULL"), index=True)
    opportunity_key: Mapped[str] = mapped_column(String(140))
    name: Mapped[str] = mapped_column(String(240))
    stage: Mapped[str] = mapped_column(String(40), default="qualified", index=True)
    value_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    probability: Mapped[int] = mapped_column(Integer, default=10)
    service_scope: Mapped[list[str]] = mapped_column(JSON, default=list)
    owner_type: Mapped[str] = mapped_column(String(32), default="human")
    owner_id: Mapped[str | None] = mapped_column(String(120), index=True)
    next_action: Mapped[str] = mapped_column(Text, default="")
    expected_close_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    loss_reason: Mapped[str] = mapped_column(Text, default="")
    opportunity_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueActivity(Base):
    __tablename__ = "revenue_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    contact_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_contacts.id", ondelete="SET NULL"), index=True)
    lead_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_leads.id", ondelete="SET NULL"), index=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), index=True)
    activity_type: Mapped[str] = mapped_column(String(80), index=True)
    channel: Mapped[str] = mapped_column(String(80), default="internal", index=True)
    direction: Mapped[str] = mapped_column(String(32), default="internal")
    status: Mapped[str] = mapped_column(String(40), default="completed", index=True)
    subject: Mapped[str] = mapped_column(String(240), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    actor_type: Mapped[str] = mapped_column(String(32), default="human")
    actor_id: Mapped[str | None] = mapped_column(String(120), index=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_id: Mapped[str | None] = mapped_column(String(220), index=True)
    activity_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class RevenueFollowUp(Base):
    __tablename__ = "revenue_followups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    contact_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_contacts.id", ondelete="SET NULL"), index=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), index=True)
    channel: Mapped[str] = mapped_column(String(80), default="email")
    status: Mapped[str] = mapped_column(String(40), default="scheduled", index=True)
    purpose: Mapped[str] = mapped_column(String(240))
    owner_type: Mapped[str] = mapped_column(String(32), default="human")
    owner_id: Mapped[str | None] = mapped_column(String(120), index=True)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(Text, default="")
    followup_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueMeeting(Base):
    __tablename__ = "revenue_meetings"
    __table_args__ = (UniqueConstraint("tenant_id", "meeting_key", name="uq_revenue_meeting_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="SET NULL"), index=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), index=True)
    meeting_key: Mapped[str] = mapped_column(String(140))
    title: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(40), default="scheduled", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attendees: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    agenda: Mapped[str] = mapped_column(Text, default="")
    prep_brief: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(Text, default="")
    follow_up_summary: Mapped[str] = mapped_column(Text, default="")
    meeting_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RevenueProposal(Base):
    __tablename__ = "revenue_proposals"
    __table_args__ = (UniqueConstraint("tenant_id", "proposal_number", name="uq_revenue_proposal_number"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    account_id: Mapped[str] = mapped_column(String(36), ForeignKey("revenue_accounts.id", ondelete="CASCADE"), index=True)
    opportunity_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("revenue_opportunities.id", ondelete="SET NULL"), index=True)
    approval_request_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True)
    proposal_number: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    value_cents: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    scope: Mapped[list[str]] = mapped_column(JSON, default=list)
    executive_summary: Mapped[str] = mapped_column(Text, default="")
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposal_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
