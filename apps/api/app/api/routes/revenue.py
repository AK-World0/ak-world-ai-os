from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    ApprovalRequest,
    RevenueAccount,
    RevenueActivity,
    RevenueContact,
    RevenueFollowUp,
    RevenueLead,
    RevenueMeeting,
    RevenueOpportunity,
    RevenueProposal,
    RevenueSignal,
    WorkHandoff,
)
from app.schemas.revenue import (
    LeadPromoteRequest,
    RevenueAccountCreate,
    RevenueAccountRead,
    RevenueAccountUpdate,
    RevenueActivityCreate,
    RevenueActivityRead,
    RevenueContactCreate,
    RevenueContactRead,
    RevenueContactUpdate,
    RevenueDuplicateCheck,
    RevenueDuplicateResult,
    RevenueFollowUpCreate,
    RevenueFollowUpRead,
    RevenueFollowUpUpdate,
    RevenueHandoffCreate,
    RevenueHandoffRead,
    RevenueLeadCreate,
    RevenueLeadRead,
    RevenueLeadUpdate,
    RevenueMeetingCreate,
    RevenueMeetingRead,
    RevenueMeetingUpdate,
    RevenueOpportunityCreate,
    RevenueOpportunityRead,
    RevenueOpportunityUpdate,
    RevenueOverview,
    RevenueProposalCreate,
    RevenueProposalRead,
    RevenueProposalUpdate,
    RevenueSignalConvertRequest,
    RevenueSignalCreate,
    RevenueSignalRead,
    RevenueSignalUpdate,
)
from app.services.audit import record_audit_event
from app.services.revenue import (
    account_duplicate_key,
    contact_duplicate_key,
    lead_duplicate_fingerprint,
    normalize_domain,
)

router = APIRouter(prefix="/workspaces/{workspace}/revenue", tags=["revenue-os"])


def not_found(label: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found")


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def get_account(db: DbSession, tenant_id: str, item_id: str | None) -> RevenueAccount | None:
    if item_id is None:
        return None
    item = db.scalar(select(RevenueAccount).where(RevenueAccount.id == item_id, RevenueAccount.tenant_id == tenant_id))
    if item is None:
        raise not_found("Account")
    return item


def get_contact(db: DbSession, tenant_id: str, item_id: str | None) -> RevenueContact | None:
    if item_id is None:
        return None
    item = db.scalar(select(RevenueContact).where(RevenueContact.id == item_id, RevenueContact.tenant_id == tenant_id))
    if item is None:
        raise not_found("Contact")
    return item


def get_lead(db: DbSession, tenant_id: str, item_id: str | None) -> RevenueLead | None:
    if item_id is None:
        return None
    item = db.scalar(select(RevenueLead).where(RevenueLead.id == item_id, RevenueLead.tenant_id == tenant_id))
    if item is None:
        raise not_found("Lead")
    return item


def get_opportunity(db: DbSession, tenant_id: str, item_id: str | None) -> RevenueOpportunity | None:
    if item_id is None:
        return None
    item = db.scalar(
        select(RevenueOpportunity).where(RevenueOpportunity.id == item_id, RevenueOpportunity.tenant_id == tenant_id)
    )
    if item is None:
        raise not_found("Opportunity")
    return item


def account_maps(db: DbSession, tenant_id: str) -> tuple[dict[str, str], Counter[str], Counter[str], Counter[str]]:
    accounts = db.scalars(select(RevenueAccount).where(RevenueAccount.tenant_id == tenant_id)).all()
    contacts = db.scalars(select(RevenueContact).where(RevenueContact.tenant_id == tenant_id)).all()
    opportunities = db.scalars(select(RevenueOpportunity).where(RevenueOpportunity.tenant_id == tenant_id)).all()
    names = {item.id: item.name for item in accounts}
    contact_counts = Counter(item.account_id for item in contacts if item.account_id)
    opportunity_counts = Counter(item.account_id for item in opportunities)
    open_pipeline = Counter()
    for item in opportunities:
        if item.stage not in {"won", "lost"}:
            open_pipeline[item.account_id] += item.value_cents
    return names, contact_counts, opportunity_counts, open_pipeline


def serialize_account(
    item: RevenueAccount,
    contact_counts: Counter[str] | None = None,
    opportunity_counts: Counter[str] | None = None,
    open_pipeline: Counter[str] | None = None,
) -> RevenueAccountRead:
    return RevenueAccountRead(
        id=item.id,
        account_key=item.account_key,
        name=item.name,
        domain=item.domain,
        website=item.website,
        industry=item.industry,
        country=item.country,
        city=item.city,
        employee_band=item.employee_band,
        source=item.source,
        lifecycle_status=item.lifecycle_status,
        account_health=item.account_health,
        icp_score=item.icp_score,
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        metadata=dict(item.account_metadata or {}),
        is_active=item.is_active,
        contact_count=(contact_counts or Counter())[item.id],
        opportunity_count=(opportunity_counts or Counter())[item.id],
        open_pipeline_cents=(open_pipeline or Counter())[item.id],
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_contact(item: RevenueContact, names: dict[str, str]) -> RevenueContactRead:
    return RevenueContactRead(
        id=item.id,
        account_id=item.account_id,
        account_name=names.get(item.account_id or ""),
        contact_key=item.contact_key,
        full_name=item.full_name,
        job_title=item.job_title,
        email=item.email,
        phone=item.phone,
        relationship_role=item.relationship_role,
        verification_status=item.verification_status,
        source=item.source,
        is_primary=item.is_primary,
        metadata=dict(item.contact_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_signal(item: RevenueSignal, names: dict[str, str]) -> RevenueSignalRead:
    return RevenueSignalRead(
        id=item.id,
        signal_key=item.signal_key,
        account_id=item.account_id,
        account_name=names.get(item.account_id or ""),
        lead_id=item.lead_id,
        signal_type=item.signal_type,
        title=item.title,
        market=item.market,
        summary=item.summary,
        score=item.score,
        confidence=item.confidence,
        source_label=item.source_label,
        source_url=item.source_url,
        evidence=list(item.evidence or []),
        status=item.status,
        metadata=dict(item.signal_metadata or {}),
        detected_at=item.detected_at,
        updated_at=item.updated_at,
    )


def serialize_lead(item: RevenueLead) -> RevenueLeadRead:
    return RevenueLeadRead(
        id=item.id,
        lead_key=item.lead_key,
        account_id=item.account_id,
        contact_id=item.contact_id,
        company_name=item.company_name,
        domain=item.domain,
        market=item.market,
        source=item.source,
        source_url=item.source_url,
        status=item.status,
        fit_score=item.fit_score,
        confidence=item.confidence,
        buying_signals=list(item.buying_signals or []),
        qualification_summary=item.qualification_summary,
        qualification_evidence=list(item.qualification_evidence or []),
        duplicate_status=item.duplicate_status,
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        next_action=item.next_action,
        due_at=item.due_at,
        metadata=dict(item.lead_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_opportunity(
    item: RevenueOpportunity, account_names: dict[str, str], contact_names: dict[str, str]
) -> RevenueOpportunityRead:
    return RevenueOpportunityRead(
        id=item.id,
        opportunity_key=item.opportunity_key,
        account_id=item.account_id,
        account_name=account_names.get(item.account_id, "Unknown account"),
        primary_contact_id=item.primary_contact_id,
        primary_contact_name=contact_names.get(item.primary_contact_id or ""),
        source_lead_id=item.source_lead_id,
        name=item.name,
        stage=item.stage,
        value_cents=item.value_cents,
        currency=item.currency,
        probability=item.probability,
        service_scope=list(item.service_scope or []),
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        next_action=item.next_action,
        expected_close_at=item.expected_close_at,
        closed_at=item.closed_at,
        loss_reason=item.loss_reason,
        metadata=dict(item.opportunity_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_activity(item: RevenueActivity, account_names: dict[str, str]) -> RevenueActivityRead:
    return RevenueActivityRead(
        id=item.id,
        account_id=item.account_id,
        account_name=account_names.get(item.account_id or ""),
        contact_id=item.contact_id,
        lead_id=item.lead_id,
        opportunity_id=item.opportunity_id,
        activity_type=item.activity_type,
        channel=item.channel,
        direction=item.direction,
        status=item.status,
        subject=item.subject,
        summary=item.summary,
        actor_type=item.actor_type,
        actor_id=item.actor_id,
        due_at=item.due_at,
        completed_at=item.completed_at,
        external_id=item.external_id,
        metadata=dict(item.activity_metadata or {}),
        created_at=item.created_at,
    )


def related_maps(db: DbSession, tenant_id: str) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    account_names = {
        item.id: item.name for item in db.scalars(select(RevenueAccount).where(RevenueAccount.tenant_id == tenant_id)).all()
    }
    contact_names = {
        item.id: item.full_name
        for item in db.scalars(select(RevenueContact).where(RevenueContact.tenant_id == tenant_id)).all()
    }
    opportunity_names = {
        item.id: item.name
        for item in db.scalars(select(RevenueOpportunity).where(RevenueOpportunity.tenant_id == tenant_id)).all()
    }
    return account_names, contact_names, opportunity_names


def serialize_followup(
    item: RevenueFollowUp, account_names: dict[str, str], contact_names: dict[str, str], opportunity_names: dict[str, str]
) -> RevenueFollowUpRead:
    return RevenueFollowUpRead(
        id=item.id,
        account_id=item.account_id,
        account_name=account_names.get(item.account_id or ""),
        contact_id=item.contact_id,
        contact_name=contact_names.get(item.contact_id or ""),
        opportunity_id=item.opportunity_id,
        opportunity_name=opportunity_names.get(item.opportunity_id or ""),
        channel=item.channel,
        status=item.status,
        purpose=item.purpose,
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        scheduled_at=item.scheduled_at,
        completed_at=item.completed_at,
        outcome=item.outcome,
        metadata=dict(item.followup_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_meeting(
    item: RevenueMeeting, account_names: dict[str, str], opportunity_names: dict[str, str]
) -> RevenueMeetingRead:
    return RevenueMeetingRead(
        id=item.id,
        meeting_key=item.meeting_key,
        account_id=item.account_id,
        account_name=account_names.get(item.account_id or ""),
        opportunity_id=item.opportunity_id,
        opportunity_name=opportunity_names.get(item.opportunity_id or ""),
        title=item.title,
        status=item.status,
        starts_at=item.starts_at,
        ends_at=item.ends_at,
        attendees=list(item.attendees or []),
        agenda=item.agenda,
        prep_brief=item.prep_brief,
        outcome=item.outcome,
        follow_up_summary=item.follow_up_summary,
        metadata=dict(item.meeting_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_proposal(
    item: RevenueProposal, account_names: dict[str, str], opportunity_names: dict[str, str]
) -> RevenueProposalRead:
    return RevenueProposalRead(
        id=item.id,
        proposal_number=item.proposal_number,
        account_id=item.account_id,
        account_name=account_names.get(item.account_id, "Unknown account"),
        opportunity_id=item.opportunity_id,
        opportunity_name=opportunity_names.get(item.opportunity_id or ""),
        approval_request_id=item.approval_request_id,
        title=item.title,
        status=item.status,
        value_cents=item.value_cents,
        currency=item.currency,
        scope=list(item.scope or []),
        executive_summary=item.executive_summary,
        valid_until=item.valid_until,
        sent_at=item.sent_at,
        accepted_at=item.accepted_at,
        metadata=dict(item.proposal_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def safe_commit(db: DbSession, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(detail) from exc


@router.get("/overview", response_model=RevenueOverview)
def overview(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> RevenueOverview:
    tenant_id = access.membership.tenant_id
    now = datetime.now(UTC)
    accounts = int(db.scalar(select(func.count(RevenueAccount.id)).where(RevenueAccount.tenant_id == tenant_id)) or 0)
    contacts = int(db.scalar(select(func.count(RevenueContact.id)).where(RevenueContact.tenant_id == tenant_id)) or 0)
    signals_new = int(
        db.scalar(
            select(func.count(RevenueSignal.id)).where(
                RevenueSignal.tenant_id == tenant_id, RevenueSignal.status == "new"
            )
        )
        or 0
    )
    leads = db.scalars(select(RevenueLead).where(RevenueLead.tenant_id == tenant_id)).all()
    opportunities = db.scalars(select(RevenueOpportunity).where(RevenueOpportunity.tenant_id == tenant_id)).all()
    proposals = db.scalars(select(RevenueProposal).where(RevenueProposal.tenant_id == tenant_id)).all()
    followups_due = int(
        db.scalar(
            select(func.count(RevenueFollowUp.id)).where(
                RevenueFollowUp.tenant_id == tenant_id,
                RevenueFollowUp.status.in_(["scheduled", "due"]),
                RevenueFollowUp.scheduled_at <= now,
            )
        )
        or 0
    )
    meetings_upcoming = int(
        db.scalar(
            select(func.count(RevenueMeeting.id)).where(
                RevenueMeeting.tenant_id == tenant_id,
                RevenueMeeting.status.in_(["scheduled", "preparing"]),
                RevenueMeeting.starts_at >= now,
            )
        )
        or 0
    )
    open_opportunities = [item for item in opportunities if item.stage not in {"won", "lost"}]
    stage_counts = Counter(item.stage for item in opportunities)
    lead_counts = Counter(item.status for item in leads)
    market_counts = Counter(item.market or "Unknown" for item in leads)
    return RevenueOverview(
        accounts=accounts,
        contacts=contacts,
        signals_new=signals_new,
        leads_total=len(leads),
        leads_qualified=lead_counts["qualified"],
        leads_human_review=lead_counts["human_review"],
        duplicate_blocks=sum(item.duplicate_status != "clear" for item in leads),
        opportunities_open=len(open_opportunities),
        pipeline_value_cents=sum(item.value_cents for item in open_opportunities),
        weighted_pipeline_cents=sum((item.value_cents * item.probability) // 100 for item in open_opportunities),
        followups_due=followups_due,
        meetings_upcoming=meetings_upcoming,
        proposals_active=sum(item.status in {"draft", "review", "approved", "sent"} for item in proposals),
        proposals_pending_approval=sum(item.status == "review" for item in proposals),
        won_value_cents=sum(item.value_cents for item in opportunities if item.stage == "won"),
        stage_counts=dict(stage_counts),
        lead_status_counts=dict(lead_counts),
        market_counts=dict(market_counts),
    )


@router.post("/duplicates/check", response_model=RevenueDuplicateResult)
def check_duplicate(
    payload: RevenueDuplicateCheck,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> RevenueDuplicateResult:
    tenant_id = access.membership.tenant_id
    if payload.entity_type == "account":
        fingerprint = account_duplicate_key(name=payload.name, domain=payload.domain, country=payload.country)
        item = db.scalar(
            select(RevenueAccount).where(RevenueAccount.tenant_id == tenant_id, RevenueAccount.duplicate_key == fingerprint)
        )
        return RevenueDuplicateResult(
            duplicate=item is not None,
            duplicate_type="exact_account",
            matched_id=item.id if item else None,
            matched_label=item.name if item else None,
            fingerprint=fingerprint,
        )
    if payload.entity_type == "contact":
        fingerprint = contact_duplicate_key(full_name=payload.name, email=payload.email)
        item = db.scalar(
            select(RevenueContact).where(RevenueContact.tenant_id == tenant_id, RevenueContact.duplicate_key == fingerprint)
        )
        return RevenueDuplicateResult(
            duplicate=item is not None,
            duplicate_type="exact_contact",
            matched_id=item.id if item else None,
            matched_label=item.full_name if item else None,
            fingerprint=fingerprint,
        )
    fingerprint = lead_duplicate_fingerprint(company_name=payload.name, domain=payload.domain, market=payload.country)
    item = db.scalar(
        select(RevenueLead).where(
            RevenueLead.tenant_id == tenant_id, RevenueLead.duplicate_fingerprint == fingerprint
        )
    )
    return RevenueDuplicateResult(
        duplicate=item is not None,
        duplicate_type="exact_lead",
        matched_id=item.id if item else None,
        matched_label=item.company_name if item else None,
        fingerprint=fingerprint,
    )


@router.get("/accounts", response_model=list[RevenueAccountRead])
def list_accounts(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    lifecycle_status: str | None = Query(default=None, max_length=40),
) -> list[RevenueAccountRead]:
    tenant_id = access.membership.tenant_id
    stmt = select(RevenueAccount).where(RevenueAccount.tenant_id == tenant_id)
    if lifecycle_status:
        stmt = stmt.where(RevenueAccount.lifecycle_status == lifecycle_status)
    items = db.scalars(stmt.order_by(RevenueAccount.icp_score.desc(), RevenueAccount.created_at.desc())).all()
    _, contact_counts, opportunity_counts, open_pipeline = account_maps(db, tenant_id)
    return [serialize_account(item, contact_counts, opportunity_counts, open_pipeline) for item in items]


@router.post("/accounts", response_model=RevenueAccountRead, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: RevenueAccountCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueAccountRead:
    tenant_id = access.membership.tenant_id
    duplicate_key = account_duplicate_key(name=payload.name, domain=payload.domain, country=payload.country)
    existing = db.scalar(
        select(RevenueAccount).where(
            RevenueAccount.tenant_id == tenant_id,
            (RevenueAccount.account_key == payload.account_key) | (RevenueAccount.duplicate_key == duplicate_key),
        )
    )
    if existing:
        raise conflict(f"Account already exists: {existing.name}")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    data["domain"] = normalize_domain(data.get("domain")) or None
    item = RevenueAccount(
        tenant_id=tenant_id,
        duplicate_key=duplicate_key,
        account_metadata=metadata,
        **data,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.account.created",
        resource_type="revenue_account",
        resource_id=item.id,
        metadata={"account_key": item.account_key, "domain": item.domain, "icp_score": item.icp_score},
    )
    safe_commit(db, "Account key or duplicate fingerprint already exists")
    db.refresh(item)
    return serialize_account(item)


@router.patch("/accounts/{account_id}", response_model=RevenueAccountRead)
def update_account(
    account_id: str,
    payload: RevenueAccountUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueAccountRead:
    tenant_id = access.membership.tenant_id
    item = get_account(db, tenant_id, account_id)
    assert item is not None
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.account_metadata = changes.pop("metadata") or {}
    prospective_name = changes.get("name", item.name)
    prospective_domain = changes.get("domain", item.domain)
    prospective_country = changes.get("country", item.country)
    new_duplicate = account_duplicate_key(
        name=prospective_name, domain=prospective_domain, country=prospective_country
    )
    duplicate = db.scalar(
        select(RevenueAccount).where(
            RevenueAccount.tenant_id == tenant_id,
            RevenueAccount.duplicate_key == new_duplicate,
            RevenueAccount.id != item.id,
        )
    )
    if duplicate:
        raise conflict(f"Account duplicate detected: {duplicate.name}")
    if "domain" in changes:
        changes["domain"] = normalize_domain(changes["domain"]) or None
    for field, value in changes.items():
        setattr(item, field, value)
    item.duplicate_key = new_duplicate
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.account.updated",
        resource_type="revenue_account",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set)},
    )
    safe_commit(db, "Account duplicate detected")
    db.refresh(item)
    _, contact_counts, opportunity_counts, open_pipeline = account_maps(db, tenant_id)
    return serialize_account(item, contact_counts, opportunity_counts, open_pipeline)


@router.get("/contacts", response_model=list[RevenueContactRead])
def list_contacts(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    account_id: str | None = Query(default=None),
) -> list[RevenueContactRead]:
    tenant_id = access.membership.tenant_id
    stmt = select(RevenueContact).where(RevenueContact.tenant_id == tenant_id)
    if account_id:
        stmt = stmt.where(RevenueContact.account_id == account_id)
    names, _, _, _ = account_maps(db, tenant_id)
    return [serialize_contact(item, names) for item in db.scalars(stmt.order_by(RevenueContact.created_at.desc())).all()]


@router.post("/contacts", response_model=RevenueContactRead, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: RevenueContactCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueContactRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    duplicate_key = contact_duplicate_key(
        full_name=payload.full_name, email=payload.email, account_id=payload.account_id
    )
    existing = db.scalar(
        select(RevenueContact).where(
            RevenueContact.tenant_id == tenant_id,
            (RevenueContact.contact_key == payload.contact_key) | (RevenueContact.duplicate_key == duplicate_key),
        )
    )
    if existing:
        raise conflict(f"Contact already exists: {existing.full_name}")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = RevenueContact(
        tenant_id=tenant_id,
        duplicate_key=duplicate_key,
        contact_metadata=metadata,
        **data,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.contact.created",
        resource_type="revenue_contact",
        resource_id=item.id,
        metadata={"account_id": item.account_id, "verification_status": item.verification_status},
    )
    safe_commit(db, "Contact key, email or identity already exists")
    db.refresh(item)
    names, _, _, _ = account_maps(db, tenant_id)
    return serialize_contact(item, names)


@router.patch("/contacts/{contact_id}", response_model=RevenueContactRead)
def update_contact(
    contact_id: str,
    payload: RevenueContactUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueContactRead:
    tenant_id = access.membership.tenant_id
    item = get_contact(db, tenant_id, contact_id)
    assert item is not None
    changes = payload.model_dump(exclude_unset=True)
    if "account_id" in changes:
        get_account(db, tenant_id, changes["account_id"])
    if "metadata" in changes:
        item.contact_metadata = changes.pop("metadata") or {}
    full_name = changes.get("full_name", item.full_name)
    email = changes.get("email", item.email)
    account_id = changes.get("account_id", item.account_id)
    duplicate_key = contact_duplicate_key(full_name=full_name, email=email, account_id=account_id)
    duplicate = db.scalar(
        select(RevenueContact).where(
            RevenueContact.tenant_id == tenant_id,
            RevenueContact.duplicate_key == duplicate_key,
            RevenueContact.id != item.id,
        )
    )
    if duplicate:
        raise conflict(f"Contact duplicate detected: {duplicate.full_name}")
    for field, value in changes.items():
        setattr(item, field, value)
    item.duplicate_key = duplicate_key
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.contact.updated",
        resource_type="revenue_contact",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set)},
    )
    safe_commit(db, "Contact duplicate detected")
    db.refresh(item)
    names, _, _, _ = account_maps(db, tenant_id)
    return serialize_contact(item, names)


@router.get("/signals", response_model=list[RevenueSignalRead])
def list_signals(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    signal_status: str | None = Query(default=None, alias="status", max_length=40),
) -> list[RevenueSignalRead]:
    tenant_id = access.membership.tenant_id
    stmt = select(RevenueSignal).where(RevenueSignal.tenant_id == tenant_id)
    if signal_status:
        stmt = stmt.where(RevenueSignal.status == signal_status)
    names, _, _, _ = account_maps(db, tenant_id)
    return [serialize_signal(item, names) for item in db.scalars(stmt.order_by(RevenueSignal.score.desc())).all()]


@router.post("/signals", response_model=RevenueSignalRead, status_code=status.HTTP_201_CREATED)
def create_signal(
    payload: RevenueSignalCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueSignalRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    existing = db.scalar(
        select(RevenueSignal).where(
            RevenueSignal.tenant_id == tenant_id, RevenueSignal.signal_key == payload.signal_key
        )
    )
    if existing:
        raise conflict("Signal key already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = RevenueSignal(tenant_id=tenant_id, signal_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.signal.created",
        resource_type="revenue_signal",
        resource_id=item.id,
        metadata={"signal_type": item.signal_type, "score": item.score, "market": item.market},
    )
    safe_commit(db, "Signal key already exists")
    db.refresh(item)
    names, _, _, _ = account_maps(db, tenant_id)
    return serialize_signal(item, names)


@router.patch("/signals/{signal_id}", response_model=RevenueSignalRead)
def update_signal(
    signal_id: str,
    payload: RevenueSignalUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueSignalRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(RevenueSignal).where(RevenueSignal.id == signal_id, RevenueSignal.tenant_id == tenant_id))
    if item is None:
        raise not_found("Signal")
    changes = payload.model_dump(exclude_unset=True)
    if "account_id" in changes:
        get_account(db, tenant_id, changes["account_id"])
    if "metadata" in changes:
        item.signal_metadata = changes.pop("metadata") or {}
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.signal.updated",
        resource_type="revenue_signal",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    names, _, _, _ = account_maps(db, tenant_id)
    return serialize_signal(item, names)


@router.post("/signals/{signal_id}/convert", response_model=RevenueLeadRead, status_code=status.HTTP_201_CREATED)
def convert_signal(
    signal_id: str,
    payload: RevenueSignalConvertRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueLeadRead:
    tenant_id = access.membership.tenant_id
    signal = db.scalar(select(RevenueSignal).where(RevenueSignal.id == signal_id, RevenueSignal.tenant_id == tenant_id))
    if signal is None:
        raise not_found("Signal")
    if signal.status == "converted" and signal.lead_id:
        existing_lead = get_lead(db, tenant_id, signal.lead_id)
        assert existing_lead is not None
        return serialize_lead(existing_lead)
    duplicate_key = account_duplicate_key(name=payload.company_name, domain=payload.domain, country=payload.country)
    account = db.scalar(
        select(RevenueAccount).where(
            RevenueAccount.tenant_id == tenant_id, RevenueAccount.duplicate_key == duplicate_key
        )
    )
    if account is None:
        key_conflict = db.scalar(
            select(RevenueAccount).where(
                RevenueAccount.tenant_id == tenant_id, RevenueAccount.account_key == payload.account_key
            )
        )
        if key_conflict:
            raise conflict("Account key already exists")
        account = RevenueAccount(
            tenant_id=tenant_id,
            account_key=payload.account_key,
            duplicate_key=duplicate_key,
            name=payload.company_name,
            domain=normalize_domain(payload.domain) or None,
            website=f"https://{normalize_domain(payload.domain)}" if normalize_domain(payload.domain) else None,
            industry=payload.industry,
            country=payload.country,
            source="revenue_intelligence",
            lifecycle_status="prospect",
            account_health="new",
            icp_score=signal.score,
            owner_type="agent",
            owner_id=payload.owner_id,
            account_metadata={"source_signal_id": signal.id},
        )
        db.add(account)
        db.flush()
    fingerprint = lead_duplicate_fingerprint(
        company_name=payload.company_name, domain=payload.domain, market=signal.market or payload.country
    )
    duplicate_lead = db.scalar(
        select(RevenueLead).where(
            RevenueLead.tenant_id == tenant_id, RevenueLead.duplicate_fingerprint == fingerprint
        )
    )
    if duplicate_lead:
        raise conflict(f"Lead duplicate detected: {duplicate_lead.company_name}")
    lead = RevenueLead(
        tenant_id=tenant_id,
        account_id=account.id,
        lead_key=payload.lead_key,
        duplicate_fingerprint=fingerprint,
        company_name=payload.company_name,
        domain=normalize_domain(payload.domain) or None,
        market=signal.market or payload.country,
        source="revenue_intelligence",
        source_url=signal.source_url,
        status="discovered",
        fit_score=signal.score,
        confidence=signal.confidence,
        buying_signals=[signal.title],
        qualification_summary=signal.summary,
        qualification_evidence=list(signal.evidence or []),
        duplicate_status="clear",
        owner_type="agent",
        owner_id=payload.owner_id,
        next_action="Research and verify decision-maker",
        lead_metadata={"source_signal_id": signal.id},
    )
    db.add(lead)
    db.flush()
    signal.status = "converted"
    signal.account_id = account.id
    signal.lead_id = lead.id
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.signal.converted",
        resource_type="revenue_signal",
        resource_id=signal.id,
        metadata={"account_id": account.id, "lead_id": lead.id},
    )
    safe_commit(db, "Signal conversion created a duplicate account or lead")
    db.refresh(lead)
    return serialize_lead(lead)


@router.get("/leads", response_model=list[RevenueLeadRead])
def list_leads(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    lead_status: str | None = Query(default=None, alias="status", max_length=40),
) -> list[RevenueLeadRead]:
    stmt = select(RevenueLead).where(RevenueLead.tenant_id == access.membership.tenant_id)
    if lead_status:
        stmt = stmt.where(RevenueLead.status == lead_status)
    return [serialize_lead(item) for item in db.scalars(stmt.order_by(RevenueLead.fit_score.desc())).all()]


@router.post("/leads", response_model=RevenueLeadRead, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: RevenueLeadCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueLeadRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    contact = get_contact(db, tenant_id, payload.contact_id)
    if contact and payload.account_id and contact.account_id not in {None, payload.account_id}:
        raise conflict("Contact belongs to a different account")
    fingerprint = lead_duplicate_fingerprint(
        company_name=payload.company_name, domain=payload.domain, market=payload.market
    )
    duplicate = db.scalar(
        select(RevenueLead).where(
            RevenueLead.tenant_id == tenant_id,
            (RevenueLead.lead_key == payload.lead_key) | (RevenueLead.duplicate_fingerprint == fingerprint),
        )
    )
    if duplicate:
        raise conflict(f"Lead duplicate detected: {duplicate.company_name}")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    data["domain"] = normalize_domain(data.get("domain")) or None
    item = RevenueLead(
        tenant_id=tenant_id,
        duplicate_fingerprint=fingerprint,
        duplicate_status="clear",
        lead_metadata=metadata,
        **data,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.lead.created",
        resource_type="revenue_lead",
        resource_id=item.id,
        metadata={"lead_key": item.lead_key, "fit_score": item.fit_score, "source": item.source},
    )
    safe_commit(db, "Lead key or duplicate fingerprint already exists")
    db.refresh(item)
    return serialize_lead(item)


@router.patch("/leads/{lead_id}", response_model=RevenueLeadRead)
def update_lead(
    lead_id: str,
    payload: RevenueLeadUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueLeadRead:
    tenant_id = access.membership.tenant_id
    item = get_lead(db, tenant_id, lead_id)
    assert item is not None
    changes = payload.model_dump(exclude_unset=True)
    if "account_id" in changes:
        get_account(db, tenant_id, changes["account_id"])
    if "contact_id" in changes:
        get_contact(db, tenant_id, changes["contact_id"])
    if "metadata" in changes:
        item.lead_metadata = changes.pop("metadata") or {}
    company_name = changes.get("company_name", item.company_name)
    domain = changes.get("domain", item.domain)
    market = changes.get("market", item.market)
    fingerprint = lead_duplicate_fingerprint(company_name=company_name, domain=domain, market=market)
    duplicate = db.scalar(
        select(RevenueLead).where(
            RevenueLead.tenant_id == tenant_id,
            RevenueLead.duplicate_fingerprint == fingerprint,
            RevenueLead.id != item.id,
        )
    )
    if duplicate:
        raise conflict(f"Lead duplicate detected: {duplicate.company_name}")
    if "domain" in changes:
        changes["domain"] = normalize_domain(changes["domain"]) or None
    for field, value in changes.items():
        setattr(item, field, value)
    item.duplicate_fingerprint = fingerprint
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.lead.updated",
        resource_type="revenue_lead",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    safe_commit(db, "Lead duplicate detected")
    db.refresh(item)
    return serialize_lead(item)


@router.post("/leads/{lead_id}/promote", response_model=RevenueOpportunityRead, status_code=status.HTTP_201_CREATED)
def promote_lead(
    lead_id: str,
    payload: LeadPromoteRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueOpportunityRead:
    tenant_id = access.membership.tenant_id
    lead = get_lead(db, tenant_id, lead_id)
    assert lead is not None
    if lead.status not in {"qualified", "human_review", "converted"}:
        raise conflict("Only qualified or human-review leads can enter the CRM pipeline")
    existing = db.scalar(
        select(RevenueOpportunity).where(
            RevenueOpportunity.tenant_id == tenant_id,
            (RevenueOpportunity.opportunity_key == payload.opportunity_key)
            | (RevenueOpportunity.source_lead_id == lead.id),
        )
    )
    if existing:
        account_names, contact_names, _ = related_maps(db, tenant_id)
        return serialize_opportunity(existing, account_names, contact_names)
    account = get_account(db, tenant_id, lead.account_id)
    if account is None:
        duplicate_key = account_duplicate_key(name=lead.company_name, domain=lead.domain, country=lead.market)
        account = db.scalar(
            select(RevenueAccount).where(
                RevenueAccount.tenant_id == tenant_id, RevenueAccount.duplicate_key == duplicate_key
            )
        )
        if account is None:
            account_key = f"acct-{lead.lead_key}"[:120]
            key_conflict = db.scalar(
                select(RevenueAccount).where(
                    RevenueAccount.tenant_id == tenant_id, RevenueAccount.account_key == account_key
                )
            )
            if key_conflict:
                account_key = f"acct-{lead.id[:8]}"
            account = RevenueAccount(
                tenant_id=tenant_id,
                account_key=account_key,
                duplicate_key=duplicate_key,
                name=lead.company_name,
                domain=lead.domain,
                website=f"https://{lead.domain}" if lead.domain else None,
                country=lead.market,
                source=lead.source,
                lifecycle_status="qualified",
                account_health="strong" if lead.fit_score >= 80 else "developing",
                icp_score=lead.fit_score,
                owner_type=payload.owner_type,
                owner_id=payload.owner_id,
                account_metadata={"source_lead_id": lead.id},
            )
            db.add(account)
            db.flush()
        lead.account_id = account.id
    item = RevenueOpportunity(
        tenant_id=tenant_id,
        account_id=account.id,
        primary_contact_id=lead.contact_id,
        source_lead_id=lead.id,
        opportunity_key=payload.opportunity_key,
        name=payload.opportunity_name,
        stage="qualified",
        value_cents=payload.value_cents,
        currency=payload.currency.upper(),
        probability=payload.probability,
        service_scope=payload.service_scope,
        owner_type=payload.owner_type,
        owner_id=payload.owner_id,
        next_action=payload.next_action,
        opportunity_metadata={"promoted_from_lead": lead.id},
    )
    db.add(item)
    db.flush()
    lead.status = "converted"
    account.lifecycle_status = "opportunity"
    activity = RevenueActivity(
        tenant_id=tenant_id,
        account_id=account.id,
        contact_id=lead.contact_id,
        lead_id=lead.id,
        opportunity_id=item.id,
        activity_type="lead_promoted",
        channel="internal",
        direction="internal",
        status="completed",
        subject="Qualified lead entered CRM pipeline",
        summary=lead.qualification_summary,
        actor_type="human",
        actor_id=access.user.id,
        completed_at=datetime.now(UTC),
        activity_metadata={"fit_score": lead.fit_score},
    )
    db.add(activity)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.lead.promoted",
        resource_type="revenue_opportunity",
        resource_id=item.id,
        metadata={"lead_id": lead.id, "account_id": account.id, "value_cents": item.value_cents},
    )
    safe_commit(db, "Opportunity key already exists")
    db.refresh(item)
    account_names, contact_names, _ = related_maps(db, tenant_id)
    return serialize_opportunity(item, account_names, contact_names)


@router.get("/opportunities", response_model=list[RevenueOpportunityRead])
def list_opportunities(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    stage: str | None = Query(default=None, max_length=40),
) -> list[RevenueOpportunityRead]:
    tenant_id = access.membership.tenant_id
    stmt = select(RevenueOpportunity).where(RevenueOpportunity.tenant_id == tenant_id)
    if stage:
        stmt = stmt.where(RevenueOpportunity.stage == stage)
    account_names, contact_names, _ = related_maps(db, tenant_id)
    return [
        serialize_opportunity(item, account_names, contact_names)
        for item in db.scalars(stmt.order_by(RevenueOpportunity.updated_at.desc())).all()
    ]


@router.post("/opportunities", response_model=RevenueOpportunityRead, status_code=status.HTTP_201_CREATED)
def create_opportunity(
    payload: RevenueOpportunityCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueOpportunityRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    get_contact(db, tenant_id, payload.primary_contact_id)
    get_lead(db, tenant_id, payload.source_lead_id)
    if db.scalar(
        select(RevenueOpportunity).where(
            RevenueOpportunity.tenant_id == tenant_id,
            RevenueOpportunity.opportunity_key == payload.opportunity_key,
        )
    ):
        raise conflict("Opportunity key already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    data["currency"] = data["currency"].upper()
    item = RevenueOpportunity(tenant_id=tenant_id, opportunity_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.opportunity.created",
        resource_type="revenue_opportunity",
        resource_id=item.id,
        metadata={"account_id": item.account_id, "stage": item.stage, "value_cents": item.value_cents},
    )
    safe_commit(db, "Opportunity key already exists")
    db.refresh(item)
    account_names, contact_names, _ = related_maps(db, tenant_id)
    return serialize_opportunity(item, account_names, contact_names)


@router.patch("/opportunities/{opportunity_id}", response_model=RevenueOpportunityRead)
def update_opportunity(
    opportunity_id: str,
    payload: RevenueOpportunityUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueOpportunityRead:
    tenant_id = access.membership.tenant_id
    item = get_opportunity(db, tenant_id, opportunity_id)
    assert item is not None
    changes = payload.model_dump(exclude_unset=True)
    if "primary_contact_id" in changes:
        get_contact(db, tenant_id, changes["primary_contact_id"])
    if "metadata" in changes:
        item.opportunity_metadata = changes.pop("metadata") or {}
    old_stage = item.stage
    for field, value in changes.items():
        setattr(item, field, value)
    if item.stage in {"won", "lost"} and item.closed_at is None:
        item.closed_at = datetime.now(UTC)
    elif item.stage not in {"won", "lost"}:
        item.closed_at = None
    if item.stage == "won":
        account = get_account(db, tenant_id, item.account_id)
        if account:
            account.lifecycle_status = "customer"
            account.account_health = "strong"
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.opportunity.updated",
        resource_type="revenue_opportunity",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "old_stage": old_stage, "stage": item.stage},
    )
    db.commit()
    db.refresh(item)
    account_names, contact_names, _ = related_maps(db, tenant_id)
    return serialize_opportunity(item, account_names, contact_names)


@router.get("/activities", response_model=list[RevenueActivityRead])
def list_activities(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
    account_id: str | None = Query(default=None),
    opportunity_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[RevenueActivityRead]:
    tenant_id = access.membership.tenant_id
    stmt = select(RevenueActivity).where(RevenueActivity.tenant_id == tenant_id)
    if account_id:
        stmt = stmt.where(RevenueActivity.account_id == account_id)
    if opportunity_id:
        stmt = stmt.where(RevenueActivity.opportunity_id == opportunity_id)
    account_names, _, _ = related_maps(db, tenant_id)
    return [
        serialize_activity(item, account_names)
        for item in db.scalars(stmt.order_by(RevenueActivity.created_at.desc()).limit(limit)).all()
    ]


@router.post("/activities", response_model=RevenueActivityRead, status_code=status.HTTP_201_CREATED)
def create_activity(
    payload: RevenueActivityCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueActivityRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    get_contact(db, tenant_id, payload.contact_id)
    get_lead(db, tenant_id, payload.lead_id)
    get_opportunity(db, tenant_id, payload.opportunity_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = RevenueActivity(tenant_id=tenant_id, activity_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.activity.created",
        resource_type="revenue_activity",
        resource_id=item.id,
        metadata={"activity_type": item.activity_type, "channel": item.channel, "external_action": False},
    )
    db.commit()
    db.refresh(item)
    account_names, _, _ = related_maps(db, tenant_id)
    return serialize_activity(item, account_names)


@router.get("/followups", response_model=list[RevenueFollowUpRead])
def list_followups(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> list[RevenueFollowUpRead]:
    tenant_id = access.membership.tenant_id
    maps = related_maps(db, tenant_id)
    return [
        serialize_followup(item, *maps)
        for item in db.scalars(
            select(RevenueFollowUp)
            .where(RevenueFollowUp.tenant_id == tenant_id)
            .order_by(RevenueFollowUp.scheduled_at.asc())
        ).all()
    ]


@router.post("/followups", response_model=RevenueFollowUpRead, status_code=status.HTTP_201_CREATED)
def create_followup(
    payload: RevenueFollowUpCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueFollowUpRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    get_contact(db, tenant_id, payload.contact_id)
    get_opportunity(db, tenant_id, payload.opportunity_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = RevenueFollowUp(tenant_id=tenant_id, followup_metadata=metadata, status="scheduled", **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.followup.created",
        resource_type="revenue_followup",
        resource_id=item.id,
        metadata={"channel": item.channel, "scheduled_at": item.scheduled_at.isoformat(), "external_action": False},
    )
    db.commit()
    db.refresh(item)
    return serialize_followup(item, *related_maps(db, tenant_id))


@router.patch("/followups/{followup_id}", response_model=RevenueFollowUpRead)
def update_followup(
    followup_id: str,
    payload: RevenueFollowUpUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueFollowUpRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(
        select(RevenueFollowUp).where(RevenueFollowUp.id == followup_id, RevenueFollowUp.tenant_id == tenant_id)
    )
    if item is None:
        raise not_found("Follow-up")
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.followup_metadata = changes.pop("metadata") or {}
    for field, value in changes.items():
        setattr(item, field, value)
    if item.status == "completed" and item.completed_at is None:
        item.completed_at = datetime.now(UTC)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.followup.updated",
        resource_type="revenue_followup",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status, "external_action": False},
    )
    db.commit()
    db.refresh(item)
    return serialize_followup(item, *related_maps(db, tenant_id))


@router.get("/meetings", response_model=list[RevenueMeetingRead])
def list_meetings(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> list[RevenueMeetingRead]:
    tenant_id = access.membership.tenant_id
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return [
        serialize_meeting(item, account_names, opportunity_names)
        for item in db.scalars(
            select(RevenueMeeting)
            .where(RevenueMeeting.tenant_id == tenant_id)
            .order_by(RevenueMeeting.starts_at.asc())
        ).all()
    ]


@router.post("/meetings", response_model=RevenueMeetingRead, status_code=status.HTTP_201_CREATED)
def create_meeting(
    payload: RevenueMeetingCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueMeetingRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    get_opportunity(db, tenant_id, payload.opportunity_id)
    if db.scalar(
        select(RevenueMeeting).where(
            RevenueMeeting.tenant_id == tenant_id, RevenueMeeting.meeting_key == payload.meeting_key
        )
    ):
        raise conflict("Meeting key already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = RevenueMeeting(tenant_id=tenant_id, meeting_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.meeting.created",
        resource_type="revenue_meeting",
        resource_id=item.id,
        metadata={"starts_at": item.starts_at.isoformat(), "external_calendar_action": False},
    )
    safe_commit(db, "Meeting key already exists")
    db.refresh(item)
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return serialize_meeting(item, account_names, opportunity_names)


@router.patch("/meetings/{meeting_id}", response_model=RevenueMeetingRead)
def update_meeting(
    meeting_id: str,
    payload: RevenueMeetingUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueMeetingRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(
        select(RevenueMeeting).where(RevenueMeeting.id == meeting_id, RevenueMeeting.tenant_id == tenant_id)
    )
    if item is None:
        raise not_found("Meeting")
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.meeting_metadata = changes.pop("metadata") or {}
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.meeting.updated",
        resource_type="revenue_meeting",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return serialize_meeting(item, account_names, opportunity_names)


@router.get("/proposals", response_model=list[RevenueProposalRead])
def list_proposals(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> list[RevenueProposalRead]:
    tenant_id = access.membership.tenant_id
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return [
        serialize_proposal(item, account_names, opportunity_names)
        for item in db.scalars(
            select(RevenueProposal)
            .where(RevenueProposal.tenant_id == tenant_id)
            .order_by(RevenueProposal.created_at.desc())
        ).all()
    ]


@router.post("/proposals", response_model=RevenueProposalRead, status_code=status.HTTP_201_CREATED)
def create_proposal(
    payload: RevenueProposalCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueProposalRead:
    tenant_id = access.membership.tenant_id
    get_account(db, tenant_id, payload.account_id)
    get_opportunity(db, tenant_id, payload.opportunity_id)
    if db.scalar(
        select(RevenueProposal).where(
            RevenueProposal.tenant_id == tenant_id,
            RevenueProposal.proposal_number == payload.proposal_number,
        )
    ):
        raise conflict("Proposal number already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    data["currency"] = data["currency"].upper()
    item = RevenueProposal(tenant_id=tenant_id, proposal_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.proposal.created",
        resource_type="revenue_proposal",
        resource_id=item.id,
        metadata={"status": item.status, "value_cents": item.value_cents, "external_action": False},
    )
    safe_commit(db, "Proposal number already exists")
    db.refresh(item)
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return serialize_proposal(item, account_names, opportunity_names)


@router.patch("/proposals/{proposal_id}", response_model=RevenueProposalRead)
def update_proposal(
    proposal_id: str,
    payload: RevenueProposalUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueProposalRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(
        select(RevenueProposal).where(RevenueProposal.id == proposal_id, RevenueProposal.tenant_id == tenant_id)
    )
    if item is None:
        raise not_found("Proposal")
    changes = payload.model_dump(exclude_unset=True)
    next_status = changes.get("status", item.status)
    if next_status == "review" and item.approval_request_id is None:
        approval = ApprovalRequest(
            tenant_id=tenant_id,
            requested_by_user_id=access.user.id,
            action_type="revenue.proposal_approval",
            risk_level="P2",
            status="pending",
            title=f"Approve proposal {item.proposal_number}",
            summary=f"Review pricing, scope and commercial commitments for {item.title}.",
            evidence={"proposal_id": item.id, "value_cents": changes.get("value_cents", item.value_cents)},
            required_permission="approvals.manage",
        )
        db.add(approval)
        db.flush()
        item.approval_request_id = approval.id
    if next_status in {"approved", "sent", "accepted"}:
        if not item.approval_request_id:
            raise conflict("Proposal must enter review and receive approval first")
        approval = db.scalar(
            select(ApprovalRequest).where(
                ApprovalRequest.id == item.approval_request_id,
                ApprovalRequest.tenant_id == tenant_id,
            )
        )
        if approval is None or approval.status != "approved":
            raise conflict("Proposal approval is still pending")
        if next_status == "sent" and item.status not in {"approved", "sent"}:
            raise conflict("Proposal must be approved before it can be marked sent")
        if next_status == "accepted" and item.status not in {"sent", "accepted"}:
            raise conflict("Proposal must be marked sent before acceptance")
    if "metadata" in changes:
        item.proposal_metadata = changes.pop("metadata") or {}
    for field, value in changes.items():
        setattr(item, field, value)
    now = datetime.now(UTC)
    if item.status == "sent" and item.sent_at is None:
        item.sent_at = now
    if item.status == "accepted" and item.accepted_at is None:
        item.accepted_at = now
        if item.opportunity_id:
            opportunity = get_opportunity(db, tenant_id, item.opportunity_id)
            if opportunity:
                opportunity.stage = "won"
                opportunity.closed_at = now
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.proposal.updated",
        resource_type="revenue_proposal",
        resource_id=item.id,
        metadata={
            "fields": sorted(payload.model_fields_set),
            "status": item.status,
            "approval_request_id": item.approval_request_id,
            "external_action": False,
        },
    )
    db.commit()
    db.refresh(item)
    account_names, _, opportunity_names = related_maps(db, tenant_id)
    return serialize_proposal(item, account_names, opportunity_names)


@router.get("/handoffs", response_model=list[RevenueHandoffRead])
def list_revenue_handoffs(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.view"))],
) -> list[RevenueHandoffRead]:
    tenant_id = access.membership.tenant_id
    items = db.scalars(
        select(WorkHandoff).where(WorkHandoff.tenant_id == tenant_id).order_by(WorkHandoff.created_at.desc())
    ).all()
    result: list[RevenueHandoffRead] = []
    for item in items:
        metadata = dict(item.handoff_metadata or {})
        if metadata.get("domain") != "revenue":
            continue
        result.append(
            RevenueHandoffRead(
                id=item.id,
                lead_id=metadata.get("lead_id"),
                opportunity_id=metadata.get("opportunity_id"),
                from_type=item.from_type,
                from_id=item.from_id,
                to_type=item.to_type,
                to_id=item.to_id,
                priority=item.priority,
                status=item.status,
                title=item.title,
                reason=item.reason,
                summary=item.summary,
                required_action=item.required_action,
                due_at=item.due_at,
                metadata=metadata,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
        )
    return result


@router.post("/handoffs", response_model=RevenueHandoffRead, status_code=status.HTTP_201_CREATED)
def create_revenue_handoff(
    payload: RevenueHandoffCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("revenue.manage"))],
) -> RevenueHandoffRead:
    tenant_id = access.membership.tenant_id
    get_lead(db, tenant_id, payload.lead_id)
    opportunity = get_opportunity(db, tenant_id, payload.opportunity_id)
    metadata: dict[str, Any] = {
        **payload.metadata,
        "domain": "revenue",
        "lead_id": payload.lead_id,
        "opportunity_id": payload.opportunity_id,
    }
    item = WorkHandoff(
        tenant_id=tenant_id,
        department_id=None,
        task_id=None,
        from_type=payload.from_type,
        from_id=payload.from_id,
        to_type=payload.to_type,
        to_id=payload.to_id,
        priority=payload.priority,
        status="pending",
        title=payload.title,
        reason=payload.reason,
        summary=payload.summary,
        required_action=payload.required_action,
        due_at=payload.due_at,
        handoff_metadata=metadata,
    )
    db.add(item)
    db.flush()
    if opportunity:
        opportunity.next_action = payload.required_action or opportunity.next_action
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="revenue.handoff.created",
        resource_type="work_handoff",
        resource_id=item.id,
        metadata={"lead_id": payload.lead_id, "opportunity_id": payload.opportunity_id, "to_id": payload.to_id},
    )
    db.commit()
    db.refresh(item)
    return RevenueHandoffRead(
        id=item.id,
        lead_id=payload.lead_id,
        opportunity_id=payload.opportunity_id,
        from_type=item.from_type,
        from_id=item.from_id,
        to_type=item.to_type,
        to_id=item.to_id,
        priority=item.priority,
        status=item.status,
        title=item.title,
        reason=item.reason,
        summary=item.summary,
        required_action=item.required_action,
        due_at=item.due_at,
        metadata=metadata,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )
