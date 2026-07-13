from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    AIEmployee,
    AIReplyDraft,
    ApprovalRequest,
    CommunicationChannel,
    CustomerActivity,
    CustomerConversation,
    CustomerEscalation,
    CustomerIdentity,
    CustomerMessage,
    RevenueAccount,
    SupportCase,
    User,
)
from app.schemas.customer_experience import (
    CaseCreate,
    CaseRead,
    CaseUpdate,
    ChannelCreate,
    ChannelRead,
    ChannelUpdate,
    ConversationCreate,
    ConversationRead,
    ConversationUpdate,
    CustomerActivityRead,
    CustomerCreate,
    CustomerOverview,
    CustomerRead,
    CustomerUpdate,
    EscalationCreate,
    EscalationRead,
    EscalationUpdate,
    MessageCreate,
    MessageRead,
    ReplyDraftCreate,
    ReplyDraftRead,
    ReplyDraftReview,
)
from app.services.audit import record_audit_event
from app.services.customer_experience import customer_duplicate_key, record_customer_activity

router = APIRouter(prefix="/workspaces/{workspace}/customer-experience", tags=["customer-experience"])

OPEN_CONVERSATION_STATUSES = {"open", "pending_customer", "pending_human"}
OPEN_CASE_STATUSES = {"new", "open", "in_progress", "waiting_customer", "waiting_approval"}
OPEN_ESCALATION_STATUSES = {"open", "acknowledged"}


def not_found(label: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found")


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def tenant_id(access: WorkspaceAccess) -> str:
    return access.membership.tenant_id


def ensure_user(db: DbSession, item_id: str | None) -> User | None:
    if item_id is None:
        return None
    item = db.scalar(select(User).where(User.id == item_id, User.is_active.is_(True)))
    if item is None:
        raise not_found("User")
    return item


def ensure_agent(db: DbSession, current_tenant: str, item_id: str | None) -> AIEmployee | None:
    if item_id is None:
        return None
    item = db.scalar(select(AIEmployee).where(AIEmployee.id == item_id, AIEmployee.tenant_id == current_tenant))
    if item is None:
        raise not_found("AI employee")
    return item


def get_customer(db: DbSession, current_tenant: str, item_id: str) -> CustomerIdentity:
    item = db.scalar(select(CustomerIdentity).where(CustomerIdentity.id == item_id, CustomerIdentity.tenant_id == current_tenant))
    if item is None:
        raise not_found("Customer")
    return item


def get_channel(db: DbSession, current_tenant: str, item_id: str) -> CommunicationChannel:
    item = db.scalar(select(CommunicationChannel).where(CommunicationChannel.id == item_id, CommunicationChannel.tenant_id == current_tenant))
    if item is None:
        raise not_found("Communication channel")
    return item


def get_conversation(db: DbSession, current_tenant: str, item_id: str) -> CustomerConversation:
    item = db.scalar(select(CustomerConversation).where(CustomerConversation.id == item_id, CustomerConversation.tenant_id == current_tenant))
    if item is None:
        raise not_found("Conversation")
    return item


def get_case(db: DbSession, current_tenant: str, item_id: str) -> SupportCase:
    item = db.scalar(select(SupportCase).where(SupportCase.id == item_id, SupportCase.tenant_id == current_tenant))
    if item is None:
        raise not_found("Support case")
    return item


def get_draft(db: DbSession, current_tenant: str, item_id: str) -> AIReplyDraft:
    item = db.scalar(select(AIReplyDraft).where(AIReplyDraft.id == item_id, AIReplyDraft.tenant_id == current_tenant))
    if item is None:
        raise not_found("Reply draft")
    return item


def names_and_counts(db: DbSession, current_tenant: str):
    customers = db.scalars(select(CustomerIdentity).where(CustomerIdentity.tenant_id == current_tenant)).all()
    channels = db.scalars(select(CommunicationChannel).where(CommunicationChannel.tenant_id == current_tenant)).all()
    accounts = db.scalars(select(RevenueAccount).where(RevenueAccount.tenant_id == current_tenant)).all()
    users = db.scalars(select(User)).all()
    agents = db.scalars(select(AIEmployee).where(AIEmployee.tenant_id == current_tenant)).all()
    conversations = db.scalars(select(CustomerConversation).where(CustomerConversation.tenant_id == current_tenant)).all()
    cases = db.scalars(select(SupportCase).where(SupportCase.tenant_id == current_tenant)).all()
    messages = db.scalars(select(CustomerMessage).where(CustomerMessage.tenant_id == current_tenant).order_by(CustomerMessage.created_at.asc())).all()
    return {
        "customer_names": {item.id: item.display_name for item in customers},
        "customer_health": {item.id: item.health_score for item in customers},
        "channel_names": {item.id: item.display_name for item in channels},
        "channel_types": {item.id: item.channel_type for item in channels},
        "account_names": {item.id: item.name for item in accounts},
        "user_names": {item.id: item.full_name for item in users},
        "agent_names": {item.id: item.display_name for item in agents},
        "conversation_subjects": {item.id: item.subject for item in conversations},
        "conversation_counts": Counter(item.customer_id for item in conversations),
        "open_case_counts": Counter(item.customer_id for item in cases if item.status in OPEN_CASE_STATUSES),
        "open_channel_counts": Counter(item.channel_id for item in conversations if item.status in OPEN_CONVERSATION_STATUSES),
        "last_message_preview": {item.conversation_id: item.body_text[:160] for item in messages},
    }


def serialize_customer(item: CustomerIdentity, maps) -> CustomerRead:
    return CustomerRead(
        id=item.id,
        account_id=item.account_id,
        account_name=maps["account_names"].get(item.account_id or ""),
        customer_key=item.customer_key,
        display_name=item.display_name,
        customer_type=item.customer_type,
        company_name=item.company_name,
        primary_contact_name=item.primary_contact_name,
        email=item.email,
        phone=item.phone,
        industry=item.industry,
        plan_name=item.plan_name,
        lifecycle_status=item.lifecycle_status,
        health_score=item.health_score,
        preferred_channel=item.preferred_channel,
        owner_user_id=item.owner_user_id,
        metadata=dict(item.customer_metadata or {}),
        is_active=item.is_active,
        conversation_count=maps["conversation_counts"][item.id],
        open_case_count=maps["open_case_counts"][item.id],
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_channel(item: CommunicationChannel, maps) -> ChannelRead:
    return ChannelRead(
        id=item.id,
        channel_key=item.channel_key,
        channel_type=item.channel_type,
        provider=item.provider,
        display_name=item.display_name,
        external_identifier=item.external_identifier,
        status=item.status,
        inbound_enabled=item.inbound_enabled,
        outbound_enabled=item.outbound_enabled,
        scopes=list(item.scopes or []),
        last_sync_at=item.last_sync_at,
        last_error=item.last_error,
        metadata=dict(item.channel_metadata or {}),
        open_conversation_count=maps["open_channel_counts"][item.id],
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_conversation(item: CustomerConversation, maps) -> ConversationRead:
    return ConversationRead(
        id=item.id,
        conversation_key=item.conversation_key,
        customer_id=item.customer_id,
        customer_name=maps["customer_names"].get(item.customer_id, "Unknown customer"),
        customer_health_score=maps["customer_health"].get(item.customer_id, 0),
        channel_id=item.channel_id,
        channel_type=maps["channel_types"].get(item.channel_id, "unknown"),
        channel_name=maps["channel_names"].get(item.channel_id, "Unknown channel"),
        account_id=item.account_id,
        account_name=maps["account_names"].get(item.account_id or ""),
        subject=item.subject,
        status=item.status,
        priority=item.priority,
        intent=item.intent,
        sentiment=item.sentiment,
        ai_handling_state=item.ai_handling_state,
        assigned_user_id=item.assigned_user_id,
        assigned_user_name=maps["user_names"].get(item.assigned_user_id or ""),
        assigned_agent_id=item.assigned_agent_id,
        assigned_agent_name=maps["agent_names"].get(item.assigned_agent_id or ""),
        unread_count=item.unread_count,
        first_response_due_at=item.first_response_due_at,
        resolution_due_at=item.resolution_due_at,
        first_responded_at=item.first_responded_at,
        resolved_at=item.resolved_at,
        last_message_at=item.last_message_at,
        last_message_preview=maps["last_message_preview"].get(item.id),
        metadata=dict(item.conversation_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_message(item: CustomerMessage) -> MessageRead:
    return MessageRead(
        id=item.id,
        conversation_id=item.conversation_id,
        message_key=item.message_key,
        channel_message_id=item.channel_message_id,
        direction=item.direction,
        sender_type=item.sender_type,
        sender_id=item.sender_id,
        sender_name=item.sender_name,
        body_text=item.body_text,
        status=item.status,
        intent=item.intent,
        sentiment=item.sentiment,
        contains_sensitive_data=item.contains_sensitive_data,
        external_action=item.external_action,
        attachments=list(item.attachments or []),
        metadata=dict(item.message_metadata or {}),
        created_at=item.created_at,
    )


def aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def sla_state(item: SupportCase) -> str:
    resolution_due = aware(item.resolution_due_at)
    resolved_at = aware(item.resolved_at)
    if item.status in {"resolved", "closed"}:
        return "met" if not resolution_due or (resolved_at and resolved_at <= resolution_due) else "breached"
    now = datetime.now(UTC)
    if resolution_due and resolution_due < now:
        return "breached"
    if resolution_due and resolution_due <= now + timedelta(minutes=60):
        return "warning"
    return "healthy"


def serialize_case(item: SupportCase, maps) -> CaseRead:
    return CaseRead(
        id=item.id,
        case_key=item.case_key,
        customer_id=item.customer_id,
        customer_name=maps["customer_names"].get(item.customer_id, "Unknown customer"),
        conversation_id=item.conversation_id,
        conversation_subject=maps["conversation_subjects"].get(item.conversation_id or ""),
        title=item.title,
        description=item.description,
        category=item.category,
        status=item.status,
        priority=item.priority,
        severity=item.severity,
        intent=item.intent,
        sentiment=item.sentiment,
        assigned_user_id=item.assigned_user_id,
        assigned_user_name=maps["user_names"].get(item.assigned_user_id or ""),
        assigned_agent_id=item.assigned_agent_id,
        assigned_agent_name=maps["agent_names"].get(item.assigned_agent_id or ""),
        sla_target_minutes=item.sla_target_minutes,
        first_response_due_at=item.first_response_due_at,
        resolution_due_at=item.resolution_due_at,
        first_response_at=item.first_response_at,
        resolved_at=item.resolved_at,
        escalation_level=item.escalation_level,
        resolution_summary=item.resolution_summary,
        sla_state=sla_state(item),
        metadata=dict(item.case_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_draft(item: AIReplyDraft, maps) -> ReplyDraftRead:
    conversation_customer_id = maps.get("conversation_customer_ids", {}).get(item.conversation_id)
    return ReplyDraftRead(
        id=item.id,
        conversation_id=item.conversation_id,
        customer_name=maps["customer_names"].get(conversation_customer_id or "", "Unknown customer"),
        support_case_id=item.support_case_id,
        approval_request_id=item.approval_request_id,
        draft_text=item.draft_text,
        status=item.status,
        risk_level=item.risk_level,
        created_by_agent_id=item.created_by_agent_id,
        reviewed_by_user_id=item.reviewed_by_user_id,
        source_context=list(item.source_context or []),
        warnings=list(item.warnings or []),
        metadata=dict(item.draft_metadata or {}),
        reviewed_at=item.reviewed_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_escalation(item: CustomerEscalation, maps) -> EscalationRead:
    return EscalationRead(
        id=item.id,
        customer_id=item.customer_id,
        customer_name=maps["customer_names"].get(item.customer_id, "Unknown customer"),
        conversation_id=item.conversation_id,
        support_case_id=item.support_case_id,
        priority=item.priority,
        status=item.status,
        reason=item.reason,
        summary=item.summary,
        required_action=item.required_action,
        assigned_user_id=item.assigned_user_id,
        assigned_user_name=maps["user_names"].get(item.assigned_user_id or ""),
        escalation_channel=item.escalation_channel,
        external_triggered=item.external_triggered,
        due_at=item.due_at,
        acknowledged_at=item.acknowledged_at,
        resolved_at=item.resolved_at,
        metadata=dict(item.escalation_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("/overview", response_model=CustomerOverview)
def get_overview(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("cx.view"))],
) -> CustomerOverview:
    current_tenant = tenant_id(access)
    customers = db.scalars(select(CustomerIdentity).where(CustomerIdentity.tenant_id == current_tenant, CustomerIdentity.is_active.is_(True))).all()
    channels = db.scalars(select(CommunicationChannel).where(CommunicationChannel.tenant_id == current_tenant)).all()
    conversations = db.scalars(select(CustomerConversation).where(CustomerConversation.tenant_id == current_tenant)).all()
    cases = db.scalars(select(SupportCase).where(SupportCase.tenant_id == current_tenant)).all()
    escalations = db.scalars(select(CustomerEscalation).where(CustomerEscalation.tenant_id == current_tenant)).all()
    drafts = db.scalars(select(AIReplyDraft).where(AIReplyDraft.tenant_id == current_tenant)).all()
    responses = [int((item.first_responded_at - item.created_at).total_seconds()) for item in conversations if item.first_responded_at]
    now = datetime.now(UTC)
    return CustomerOverview(
        customers=len(customers),
        active_channels=sum(1 for item in channels if item.status == "connected"),
        open_conversations=sum(1 for item in conversations if item.status in OPEN_CONVERSATION_STATUSES),
        unread_messages=sum(item.unread_count for item in conversations),
        ai_handling=sum(1 for item in conversations if item.ai_handling_state in {"classifying", "drafting", "handling"}),
        human_assigned=sum(1 for item in conversations if item.assigned_user_id and item.status in OPEN_CONVERSATION_STATUSES),
        open_cases=sum(1 for item in cases if item.status in OPEN_CASE_STATUSES),
        critical_cases=sum(1 for item in cases if item.status in OPEN_CASE_STATUSES and item.priority == "P1"),
        sla_breaches=sum(1 for item in cases if item.status in OPEN_CASE_STATUSES and aware(item.resolution_due_at) and aware(item.resolution_due_at) < now),
        open_escalations=sum(1 for item in escalations if item.status in OPEN_ESCALATION_STATUSES),
        reply_drafts_held=sum(1 for item in drafts if item.status in {"held", "pending_approval"}),
        average_health_score=round(sum(item.health_score for item in customers) / len(customers)) if customers else 0,
        median_first_response_seconds=int(median(responses)) if responses else None,
        conversation_status_counts=dict(Counter(item.status for item in conversations)),
        case_status_counts=dict(Counter(item.status for item in cases)),
        channel_counts=dict(Counter(item.channel_id for item in conversations)),
        intent_counts=dict(Counter(item.intent for item in conversations)),
    )


@router.get("/customers", response_model=list[CustomerRead])
def list_customers(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("cx.view"))],
    active_only: bool = True,
) -> list[CustomerRead]:
    stmt = select(CustomerIdentity).where(CustomerIdentity.tenant_id == tenant_id(access))
    if active_only:
        stmt = stmt.where(CustomerIdentity.is_active.is_(True))
    stmt = stmt.order_by(CustomerIdentity.health_score.asc(), CustomerIdentity.display_name.asc())
    maps = names_and_counts(db, tenant_id(access))
    return [serialize_customer(item, maps) for item in db.scalars(stmt).all()]


@router.post("/customers", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))],
) -> CustomerRead:
    current_tenant = tenant_id(access)
    if payload.account_id:
        account = db.scalar(select(RevenueAccount).where(RevenueAccount.id == payload.account_id, RevenueAccount.tenant_id == current_tenant))
        if account is None:
            raise not_found("Revenue account")
    ensure_user(db, payload.owner_user_id)
    item = CustomerIdentity(
        tenant_id=current_tenant,
        account_id=payload.account_id,
        customer_key=payload.customer_key,
        duplicate_key=customer_duplicate_key(display_name=payload.display_name, email=payload.email, phone=payload.phone, account_id=payload.account_id),
        display_name=payload.display_name.strip(),
        customer_type=payload.customer_type,
        company_name=payload.company_name.strip(),
        primary_contact_name=payload.primary_contact_name.strip(),
        email=payload.email.strip().lower() if payload.email else None,
        phone=payload.phone.strip() if payload.phone else None,
        industry=payload.industry,
        plan_name=payload.plan_name,
        lifecycle_status=payload.lifecycle_status,
        health_score=payload.health_score,
        preferred_channel=payload.preferred_channel,
        owner_user_id=payload.owner_user_id,
        customer_metadata=payload.metadata,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("A customer with this key, account, email or phone already exists") from exc
    record_customer_activity(db, customer=item, event_type="customer.created", title="Customer identity created", actor_type="human", actor_id=access.user.id)
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.customer.created", resource_type="cx_customer", resource_id=item.id, metadata={"customer_key": item.customer_key})
    db.commit(); db.refresh(item)
    return serialize_customer(item, names_and_counts(db, current_tenant))


@router.patch("/customers/{customer_id}", response_model=CustomerRead)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))],
) -> CustomerRead:
    current_tenant = tenant_id(access)
    item = get_customer(db, current_tenant, customer_id)
    data = payload.model_dump(exclude_unset=True)
    if "account_id" in data and data["account_id"]:
        account = db.scalar(select(RevenueAccount).where(RevenueAccount.id == data["account_id"], RevenueAccount.tenant_id == current_tenant))
        if account is None:
            raise not_found("Revenue account")
    if "owner_user_id" in data:
        ensure_user(db, data["owner_user_id"])
    if "metadata" in data:
        item.customer_metadata = data.pop("metadata") or {}
    for key, value in data.items():
        setattr(item, key, value)
    item.duplicate_key = customer_duplicate_key(display_name=item.display_name, email=item.email, phone=item.phone, account_id=item.account_id)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Customer update conflicts with an existing identity") from exc
    record_customer_activity(db, customer=item, event_type="customer.updated", title="Customer profile updated", actor_type="human", actor_id=access.user.id, evidence={"fields": sorted(data)})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.customer.updated", resource_type="cx_customer", resource_id=item.id, metadata={"fields": sorted(data)})
    db.commit(); db.refresh(item)
    return serialize_customer(item, names_and_counts(db, current_tenant))


@router.get("/channels", response_model=list[ChannelRead])
def list_channels(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))]) -> list[ChannelRead]:
    current_tenant = tenant_id(access)
    maps = names_and_counts(db, current_tenant)
    stmt = select(CommunicationChannel).where(CommunicationChannel.tenant_id == current_tenant).order_by(CommunicationChannel.display_name.asc())
    return [serialize_channel(item, maps) for item in db.scalars(stmt).all()]


@router.post("/channels", response_model=ChannelRead, status_code=status.HTTP_201_CREATED)
def create_channel(payload: ChannelCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ChannelRead:
    current_tenant = tenant_id(access)
    item = CommunicationChannel(tenant_id=current_tenant, channel_key=payload.channel_key, channel_type=payload.channel_type, provider=payload.provider, display_name=payload.display_name, external_identifier=payload.external_identifier, status=payload.status, inbound_enabled=payload.inbound_enabled, outbound_enabled=False, scopes=payload.scopes, channel_metadata={**payload.metadata, "external_actions_enabled": False})
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback(); raise conflict("Channel key already exists") from exc
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.channel.created", resource_type="cx_channel", resource_id=item.id, metadata={"channel_type": item.channel_type, "outbound_enabled": False})
    db.commit(); db.refresh(item)
    return serialize_channel(item, names_and_counts(db, current_tenant))


@router.patch("/channels/{channel_id}", response_model=ChannelRead)
def update_channel(channel_id: str, payload: ChannelUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ChannelRead:
    current_tenant = tenant_id(access); item = get_channel(db, current_tenant, channel_id)
    data = payload.model_dump(exclude_unset=True)
    if "outbound_enabled" in data and data["outbound_enabled"]:
        raise conflict("External outbound channel execution is disabled until connector approval and staging validation")
    if "metadata" in data:
        item.channel_metadata = data.pop("metadata") or {}
    for key, value in data.items(): setattr(item, key, value)
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.channel.updated", resource_type="cx_channel", resource_id=item.id, metadata={"fields": sorted(data)})
    db.commit(); db.refresh(item)
    return serialize_channel(item, names_and_counts(db, current_tenant))


@router.get("/conversations", response_model=list[ConversationRead])
def list_conversations(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))],
    customer_id: str | None = None,
    channel_id: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
) -> list[ConversationRead]:
    current_tenant = tenant_id(access)
    stmt = select(CustomerConversation).where(CustomerConversation.tenant_id == current_tenant)
    if customer_id: stmt = stmt.where(CustomerConversation.customer_id == customer_id)
    if channel_id: stmt = stmt.where(CustomerConversation.channel_id == channel_id)
    if status_filter: stmt = stmt.where(CustomerConversation.status == status_filter)
    stmt = stmt.order_by(CustomerConversation.last_message_at.desc().nullslast(), CustomerConversation.created_at.desc())
    maps = names_and_counts(db, current_tenant)
    return [serialize_conversation(item, maps) for item in db.scalars(stmt).all()]


@router.post("/conversations", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
def create_conversation(payload: ConversationCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ConversationRead:
    current_tenant = tenant_id(access)
    customer = get_customer(db, current_tenant, payload.customer_id)
    get_channel(db, current_tenant, payload.channel_id)
    ensure_user(db, payload.assigned_user_id); ensure_agent(db, current_tenant, payload.assigned_agent_id)
    if payload.account_id:
        account = db.scalar(select(RevenueAccount).where(RevenueAccount.id == payload.account_id, RevenueAccount.tenant_id == current_tenant))
        if account is None: raise not_found("Revenue account")
    item = CustomerConversation(tenant_id=current_tenant, customer_id=customer.id, channel_id=payload.channel_id, account_id=payload.account_id or customer.account_id, conversation_key=payload.conversation_key, subject=payload.subject, status=payload.status, priority=payload.priority, intent=payload.intent, sentiment=payload.sentiment, ai_handling_state=payload.ai_handling_state, assigned_user_id=payload.assigned_user_id, assigned_agent_id=payload.assigned_agent_id, first_response_due_at=payload.first_response_due_at, resolution_due_at=payload.resolution_due_at, conversation_metadata=payload.metadata)
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback(); raise conflict("Conversation key already exists") from exc
    record_customer_activity(db, customer=customer, conversation_id=item.id, event_type="conversation.created", title=f"Conversation opened: {item.subject or 'No subject'}", actor_type="human", actor_id=access.user.id, evidence={"priority": item.priority})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.conversation.created", resource_type="cx_conversation", resource_id=item.id, metadata={"customer_id": customer.id, "channel_id": item.channel_id})
    db.commit(); db.refresh(item)
    return serialize_conversation(item, names_and_counts(db, current_tenant))


@router.patch("/conversations/{conversation_id}", response_model=ConversationRead)
def update_conversation(conversation_id: str, payload: ConversationUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ConversationRead:
    current_tenant = tenant_id(access); item = get_conversation(db, current_tenant, conversation_id); customer = get_customer(db, current_tenant, item.customer_id)
    data = payload.model_dump(exclude_unset=True)
    if "assigned_user_id" in data: ensure_user(db, data["assigned_user_id"])
    if "assigned_agent_id" in data: ensure_agent(db, current_tenant, data["assigned_agent_id"])
    if "metadata" in data: item.conversation_metadata = data.pop("metadata") or {}
    old_status = item.status
    for key, value in data.items(): setattr(item, key, value)
    if item.status in {"resolved", "closed"} and old_status not in {"resolved", "closed"}: item.resolved_at = datetime.now(UTC)
    if item.status in OPEN_CONVERSATION_STATUSES: item.resolved_at = None
    record_customer_activity(db, customer=customer, conversation_id=item.id, event_type="conversation.updated", title="Conversation status or routing updated", summary=f"{old_status} → {item.status}", actor_type="human", actor_id=access.user.id, evidence={"fields": sorted(data)})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.conversation.updated", resource_type="cx_conversation", resource_id=item.id, metadata={"status": item.status, "fields": sorted(data)})
    db.commit(); db.refresh(item)
    return serialize_conversation(item, names_and_counts(db, current_tenant))


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
def list_messages(conversation_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))]) -> list[MessageRead]:
    current_tenant = tenant_id(access); get_conversation(db, current_tenant, conversation_id)
    stmt = select(CustomerMessage).where(CustomerMessage.tenant_id == current_tenant, CustomerMessage.conversation_id == conversation_id).order_by(CustomerMessage.created_at.asc())
    return [serialize_message(item) for item in db.scalars(stmt).all()]


@router.post("/conversations/{conversation_id}/messages", response_model=MessageRead, status_code=status.HTTP_201_CREATED)
def create_message(conversation_id: str, payload: MessageCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> MessageRead:
    current_tenant = tenant_id(access); conversation = get_conversation(db, current_tenant, conversation_id); customer = get_customer(db, current_tenant, conversation.customer_id)
    if payload.direction == "outbound" and payload.status == "approved":
        # Approved means ready for a future connector, not externally transmitted.
        pass
    item = CustomerMessage(tenant_id=current_tenant, conversation_id=conversation.id, message_key=payload.message_key, channel_message_id=payload.channel_message_id, direction=payload.direction, sender_type=payload.sender_type, sender_id=payload.sender_id, sender_name=payload.sender_name, body_text=payload.body_text, status=payload.status, intent=payload.intent, sentiment=payload.sentiment, contains_sensitive_data=payload.contains_sensitive_data, external_action=False, attachments=payload.attachments, message_metadata={**payload.metadata, "external_action": False})
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback(); raise conflict("Message key or channel message ID already exists") from exc
    conversation.last_message_at = item.created_at
    conversation.intent = payload.intent if payload.intent != "unknown" else conversation.intent
    conversation.sentiment = payload.sentiment if payload.sentiment != "neutral" else conversation.sentiment
    if payload.direction == "inbound":
        conversation.unread_count += 1
    elif payload.direction in {"outbound", "internal"} and conversation.first_responded_at is None and payload.sender_type in {"human", "agent"}:
        conversation.first_responded_at = item.created_at
        conversation.unread_count = 0
    record_customer_activity(db, customer=customer, conversation_id=conversation.id, event_type="message.recorded", title=f"{payload.direction.title()} message recorded", summary=payload.body_text[:300], actor_type=payload.sender_type, actor_id=payload.sender_id, evidence={"status": payload.status, "external_action": False})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.message.recorded", resource_type="cx_message", resource_id=item.id, metadata={"direction": item.direction, "status": item.status, "external_action": False})
    db.commit(); db.refresh(item)
    return serialize_message(item)


@router.get("/cases", response_model=list[CaseRead])
def list_cases(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.view"))], customer_id: str | None = None, status_filter: str | None = Query(default=None, alias="status")) -> list[CaseRead]:
    current_tenant = tenant_id(access); stmt = select(SupportCase).where(SupportCase.tenant_id == current_tenant)
    if customer_id: stmt = stmt.where(SupportCase.customer_id == customer_id)
    if status_filter: stmt = stmt.where(SupportCase.status == status_filter)
    stmt = stmt.order_by(SupportCase.priority.asc(), SupportCase.created_at.desc())
    maps = names_and_counts(db, current_tenant)
    return [serialize_case(item, maps) for item in db.scalars(stmt).all()]


@router.post("/cases", response_model=CaseRead, status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))]) -> CaseRead:
    current_tenant = tenant_id(access); customer = get_customer(db, current_tenant, payload.customer_id)
    if payload.conversation_id:
        conversation = get_conversation(db, current_tenant, payload.conversation_id)
        if conversation.customer_id != customer.id: raise conflict("Conversation belongs to a different customer")
    ensure_user(db, payload.assigned_user_id); ensure_agent(db, current_tenant, payload.assigned_agent_id)
    now = datetime.now(UTC)
    first_due = payload.first_response_due_at or now + timedelta(minutes=max(5, min(payload.sla_target_minutes // 4, 240)))
    resolution_due = payload.resolution_due_at or now + timedelta(minutes=payload.sla_target_minutes)
    item = SupportCase(tenant_id=current_tenant, customer_id=customer.id, conversation_id=payload.conversation_id, case_key=payload.case_key, title=payload.title, description=payload.description, category=payload.category, status=payload.status, priority=payload.priority, severity=payload.severity, intent=payload.intent, sentiment=payload.sentiment, assigned_user_id=payload.assigned_user_id, assigned_agent_id=payload.assigned_agent_id, sla_target_minutes=payload.sla_target_minutes, first_response_due_at=first_due, resolution_due_at=resolution_due, escalation_level=payload.escalation_level, case_metadata=payload.metadata)
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback(); raise conflict("Case key already exists") from exc
    record_customer_activity(db, customer=customer, conversation_id=item.conversation_id, support_case_id=item.id, event_type="case.created", title=f"Support case created: {item.title}", actor_type="human", actor_id=access.user.id, evidence={"priority": item.priority, "sla_target_minutes": item.sla_target_minutes})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.case.created", resource_type="cx_case", resource_id=item.id, metadata={"priority": item.priority, "customer_id": customer.id})
    db.commit(); db.refresh(item)
    return serialize_case(item, names_and_counts(db, current_tenant))


@router.patch("/cases/{case_id}", response_model=CaseRead)
def update_case(case_id: str, payload: CaseUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))]) -> CaseRead:
    current_tenant = tenant_id(access); item = get_case(db, current_tenant, case_id); customer = get_customer(db, current_tenant, item.customer_id)
    data = payload.model_dump(exclude_unset=True)
    if "assigned_user_id" in data: ensure_user(db, data["assigned_user_id"])
    if "assigned_agent_id" in data: ensure_agent(db, current_tenant, data["assigned_agent_id"])
    if "metadata" in data: item.case_metadata = data.pop("metadata") or {}
    old_status = item.status
    for key, value in data.items(): setattr(item, key, value)
    if item.status in {"resolved", "closed"} and old_status not in {"resolved", "closed"}: item.resolved_at = datetime.now(UTC)
    if item.status in OPEN_CASE_STATUSES: item.resolved_at = None
    record_customer_activity(db, customer=customer, conversation_id=item.conversation_id, support_case_id=item.id, event_type="case.updated", title="Support case updated", summary=f"{old_status} → {item.status}", actor_type="human", actor_id=access.user.id, evidence={"fields": sorted(data)})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.case.updated", resource_type="cx_case", resource_id=item.id, metadata={"status": item.status, "fields": sorted(data)})
    db.commit(); db.refresh(item)
    return serialize_case(item, names_and_counts(db, current_tenant))


@router.get("/reply-drafts", response_model=list[ReplyDraftRead])
def list_reply_drafts(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.view"))], conversation_id: str | None = None) -> list[ReplyDraftRead]:
    current_tenant = tenant_id(access); stmt = select(AIReplyDraft).where(AIReplyDraft.tenant_id == current_tenant)
    if conversation_id: stmt = stmt.where(AIReplyDraft.conversation_id == conversation_id)
    stmt = stmt.order_by(AIReplyDraft.created_at.desc())
    maps = names_and_counts(db, current_tenant)
    convs = db.scalars(select(CustomerConversation).where(CustomerConversation.tenant_id == current_tenant)).all()
    maps["conversation_customer_ids"] = {item.id: item.customer_id for item in convs}
    return [serialize_draft(item, maps) for item in db.scalars(stmt).all()]


@router.post("/reply-drafts", response_model=ReplyDraftRead, status_code=status.HTTP_201_CREATED)
def create_reply_draft(payload: ReplyDraftCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ReplyDraftRead:
    current_tenant = tenant_id(access); conversation = get_conversation(db, current_tenant, payload.conversation_id); customer = get_customer(db, current_tenant, conversation.customer_id)
    if payload.support_case_id:
        case = get_case(db, current_tenant, payload.support_case_id)
        if case.customer_id != customer.id: raise conflict("Support case belongs to a different customer")
    ensure_agent(db, current_tenant, payload.created_by_agent_id)
    approval = None
    draft_status = "held" if payload.risk_level in {"P1", "P2"} else "draft"
    if payload.risk_level in {"P1", "P2"}:
        approval = ApprovalRequest(tenant_id=current_tenant, requested_by_user_id=access.user.id, requested_by_agent_id=payload.created_by_agent_id, action_type="cx.reply_draft.approve", risk_level=payload.risk_level, status="pending", title=f"Approve customer reply draft for {customer.display_name}", summary=payload.draft_text[:1000], evidence={"conversation_id": conversation.id, "customer_id": customer.id, "external_action": False, "warnings": payload.warnings}, required_permission="inbox.manage")
        db.add(approval); db.flush()
    item = AIReplyDraft(tenant_id=current_tenant, conversation_id=conversation.id, support_case_id=payload.support_case_id, approval_request_id=approval.id if approval else None, draft_text=payload.draft_text, status=draft_status, risk_level=payload.risk_level, created_by_agent_id=payload.created_by_agent_id, source_context=payload.source_context, warnings=payload.warnings, draft_metadata={**payload.metadata, "external_action": False})
    db.add(item); db.flush()
    record_customer_activity(db, customer=customer, conversation_id=conversation.id, support_case_id=payload.support_case_id, event_type="reply_draft.created", title="Governed reply draft prepared", summary=payload.draft_text[:300], actor_type="agent" if payload.created_by_agent_id else "human", actor_id=payload.created_by_agent_id or access.user.id, evidence={"risk_level": payload.risk_level, "status": draft_status, "external_action": False})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.reply_draft.created", resource_type="cx_reply_draft", resource_id=item.id, metadata={"risk_level": item.risk_level, "approval_request_id": item.approval_request_id, "external_action": False})
    db.commit(); db.refresh(item)
    maps = names_and_counts(db, current_tenant); maps["conversation_customer_ids"] = {conversation.id: customer.id}
    return serialize_draft(item, maps)


@router.post("/reply-drafts/{draft_id}/review", response_model=ReplyDraftRead)
def review_reply_draft(draft_id: str, payload: ReplyDraftReview, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("inbox.manage"))]) -> ReplyDraftRead:
    current_tenant = tenant_id(access); item = get_draft(db, current_tenant, draft_id); conversation = get_conversation(db, current_tenant, item.conversation_id); customer = get_customer(db, current_tenant, conversation.customer_id)
    if payload.decision == "approve":
        if item.approval_request_id:
            approval = db.scalar(select(ApprovalRequest).where(ApprovalRequest.id == item.approval_request_id, ApprovalRequest.tenant_id == current_tenant))
            if approval is None or approval.status != "approved": raise conflict("Linked Approval Center request must be approved first")
        item.status = "approved"
    elif payload.decision == "reject":
        item.status = "rejected"
    else:
        if item.status != "approved": raise conflict("Only an approved draft can be marked used")
        item.status = "used"
    item.reviewed_by_user_id = access.user.id; item.reviewed_at = datetime.now(UTC)
    item.draft_metadata = {**dict(item.draft_metadata or {}), "review_note": payload.note or "", "external_action": False}
    record_customer_activity(db, customer=customer, conversation_id=conversation.id, support_case_id=item.support_case_id, event_type="reply_draft.reviewed", title=f"Reply draft {item.status}", summary=payload.note or "", actor_type="human", actor_id=access.user.id, evidence={"external_action": False})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action=f"cx.reply_draft.{item.status}", resource_type="cx_reply_draft", resource_id=item.id, metadata={"external_action": False})
    db.commit(); db.refresh(item)
    maps = names_and_counts(db, current_tenant); maps["conversation_customer_ids"] = {conversation.id: customer.id}
    return serialize_draft(item, maps)


@router.get("/escalations", response_model=list[EscalationRead])
def list_escalations(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.view"))], status_filter: str | None = Query(default=None, alias="status")) -> list[EscalationRead]:
    current_tenant = tenant_id(access); stmt = select(CustomerEscalation).where(CustomerEscalation.tenant_id == current_tenant)
    if status_filter: stmt = stmt.where(CustomerEscalation.status == status_filter)
    stmt = stmt.order_by(CustomerEscalation.priority.asc(), CustomerEscalation.created_at.desc())
    maps = names_and_counts(db, current_tenant)
    return [serialize_escalation(item, maps) for item in db.scalars(stmt).all()]


@router.post("/escalations", response_model=EscalationRead, status_code=status.HTTP_201_CREATED)
def create_escalation(payload: EscalationCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))]) -> EscalationRead:
    current_tenant = tenant_id(access); customer = get_customer(db, current_tenant, payload.customer_id)
    if payload.conversation_id:
        conversation = get_conversation(db, current_tenant, payload.conversation_id)
        if conversation.customer_id != customer.id: raise conflict("Conversation belongs to a different customer")
    if payload.support_case_id:
        case = get_case(db, current_tenant, payload.support_case_id)
        if case.customer_id != customer.id: raise conflict("Support case belongs to a different customer")
    ensure_user(db, payload.assigned_user_id)
    item = CustomerEscalation(tenant_id=current_tenant, customer_id=customer.id, conversation_id=payload.conversation_id, support_case_id=payload.support_case_id, priority=payload.priority, status="open", reason=payload.reason, summary=payload.summary, required_action=payload.required_action, assigned_user_id=payload.assigned_user_id, escalation_channel=payload.escalation_channel, external_triggered=False, due_at=payload.due_at, escalation_metadata={**payload.metadata, "external_triggered": False})
    db.add(item); db.flush()
    record_customer_activity(db, customer=customer, conversation_id=item.conversation_id, support_case_id=item.support_case_id, event_type="escalation.created", title=f"{item.priority} customer escalation created", summary=item.reason, actor_type="human", actor_id=access.user.id, evidence={"channel": item.escalation_channel, "external_triggered": False})
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action="cx.escalation.created", resource_type="cx_escalation", resource_id=item.id, metadata={"priority": item.priority, "external_triggered": False})
    db.commit(); db.refresh(item)
    return serialize_escalation(item, names_and_counts(db, current_tenant))


@router.post("/escalations/{escalation_id}/transition", response_model=EscalationRead)
def transition_escalation(escalation_id: str, payload: EscalationUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.manage"))]) -> EscalationRead:
    current_tenant = tenant_id(access)
    item = db.scalar(select(CustomerEscalation).where(CustomerEscalation.id == escalation_id, CustomerEscalation.tenant_id == current_tenant))
    if item is None: raise not_found("Escalation")
    customer = get_customer(db, current_tenant, item.customer_id); now = datetime.now(UTC)
    transitions = {"acknowledge": "acknowledged", "resolve": "resolved", "cancel": "cancelled", "reopen": "open"}
    item.status = transitions[payload.action]
    if payload.action == "acknowledge": item.acknowledged_at = now
    if payload.action in {"resolve", "cancel"}: item.resolved_at = now
    if payload.action == "reopen": item.resolved_at = None
    item.escalation_metadata = {**dict(item.escalation_metadata or {}), "last_note": payload.note or "", "external_triggered": False}
    record_customer_activity(db, customer=customer, conversation_id=item.conversation_id, support_case_id=item.support_case_id, event_type="escalation.transition", title=f"Escalation {item.status}", summary=payload.note or "", actor_type="human", actor_id=access.user.id)
    record_audit_event(db, tenant_id=current_tenant, actor_user_id=access.user.id, action=f"cx.escalation.{payload.action}", resource_type="cx_escalation", resource_id=item.id, metadata={"status": item.status, "external_triggered": False})
    db.commit(); db.refresh(item)
    return serialize_escalation(item, names_and_counts(db, current_tenant))


@router.get("/customers/{customer_id}/history", response_model=list[CustomerActivityRead])
def get_customer_history(customer_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("cx.view"))], limit: int = Query(default=100, ge=1, le=500)) -> list[CustomerActivityRead]:
    current_tenant = tenant_id(access); get_customer(db, current_tenant, customer_id)
    stmt = select(CustomerActivity).where(CustomerActivity.tenant_id == current_tenant, CustomerActivity.customer_id == customer_id).order_by(CustomerActivity.created_at.desc()).limit(limit)
    return [CustomerActivityRead(id=item.id, customer_id=item.customer_id, conversation_id=item.conversation_id, support_case_id=item.support_case_id, event_type=item.event_type, title=item.title, summary=item.summary, actor_type=item.actor_type, actor_id=item.actor_id, evidence=dict(item.evidence or {}), created_at=item.created_at) for item in db.scalars(stmt).all()]
