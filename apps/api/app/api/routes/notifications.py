from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models.notifications import (
    NotificationDelivery,
    NotificationEscalationRule,
    OperatingNotification,
)
from app.schemas.notifications import (
    EscalationRuleRead,
    EscalationRuleUpdate,
    NotificationCreate,
    NotificationRead,
    NotificationSummary,
    NotificationTransition,
)
from app.services.audit import record_audit_event
from app.services.notifications import (
    create_notification,
    ensure_default_escalation_rule,
    transition_notification,
)


router = APIRouter(
    prefix="/workspaces/{workspace}/notifications",
    tags=["notifications"],
)


def serialize_notification(item: OperatingNotification) -> NotificationRead:
    return NotificationRead(
        id=item.id,
        tenant_id=item.tenant_id,
        recipient_user_id=item.recipient_user_id,
        escalation_rule_id=item.escalation_rule_id,
        category=item.category,
        priority=item.priority,
        status=item.status,
        title=item.title,
        message=item.message,
        source_type=item.source_type,
        source_id=item.source_id,
        correlation_key=item.correlation_key,
        dedupe_key=item.dedupe_key,
        escalation_stage=item.escalation_stage,
        next_escalation_at=item.next_escalation_at,
        read_at=item.read_at,
        acknowledged_at=item.acknowledged_at,
        resolved_at=item.resolved_at,
        metadata=dict(item.notification_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_rule(item: NotificationEscalationRule) -> EscalationRuleRead:
    return EscalationRuleRead(
        id=item.id,
        rule_key=item.rule_key,
        name=item.name,
        priority=item.priority,
        enabled=item.enabled,
        stage_delays_seconds=[int(value) for value in list(item.stage_delays_seconds or [])],
        channels=list(item.channels or []),
        quiet_hours_start=item.quiet_hours_start,
        quiet_hours_end=item.quiet_hours_end,
        timezone=item.timezone,
        metadata=dict(item.rule_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("", response_model=list[NotificationRead])
def list_notifications(
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.view")),
    ],
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[NotificationRead]:
    stmt = select(OperatingNotification).where(
        OperatingNotification.tenant_id == access.membership.tenant_id,
        OperatingNotification.recipient_user_id == access.user.id,
    )
    if status_filter:
        stmt = stmt.where(OperatingNotification.status == status_filter)
    stmt = stmt.order_by(
        OperatingNotification.created_at.desc(),
    ).limit(limit)
    return [serialize_notification(item) for item in db.scalars(stmt).all()]


@router.get("/summary", response_model=NotificationSummary)
def notification_summary(
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.view")),
    ],
) -> NotificationSummary:
    tenant_id = access.membership.tenant_id
    user_id = access.user.id

    def count(*conditions: object) -> int:
        return int(
            db.scalar(
                select(func.count())
                .select_from(OperatingNotification)
                .where(
                    OperatingNotification.tenant_id == tenant_id,
                    OperatingNotification.recipient_user_id == user_id,
                    *conditions,
                )
            )
            or 0
        )

    pending_device = int(
        db.scalar(
            select(func.count())
            .select_from(NotificationDelivery)
            .where(
                NotificationDelivery.tenant_id == tenant_id,
                NotificationDelivery.recipient_user_id == user_id,
                NotificationDelivery.channel == "device",
                NotificationDelivery.status == "pending",
            )
        )
        or 0
    )
    return NotificationSummary(
        open_count=count(OperatingNotification.status == "open"),
        unread_count=count(OperatingNotification.read_at.is_(None)),
        p1_open_count=count(
            OperatingNotification.status == "open",
            OperatingNotification.priority == "P1",
        ),
        p2_open_count=count(
            OperatingNotification.status == "open",
            OperatingNotification.priority == "P2",
        ),
        pending_device_deliveries=pending_device,
    )


@router.post("", response_model=NotificationRead, status_code=status.HTTP_201_CREATED)
def create_workspace_notification(
    payload: NotificationCreate,
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.manage")),
    ],
) -> NotificationRead:
    recipient_user_id = payload.recipient_user_id or access.user.id
    try:
        item, _created = create_notification(
            db,
            tenant_id=access.membership.tenant_id,
            recipient_user_id=recipient_user_id,
            category=payload.category,
            priority=payload.priority,
            title=payload.title,
            message=payload.message,
            source_type=payload.source_type,
            source_id=payload.source_id,
            correlation_key=payload.correlation_key,
            dedupe_key=payload.dedupe_key,
            metadata=payload.metadata,
            actor_user_id=access.user.id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(item)
    return serialize_notification(item)


@router.post("/{notification_id}/transition", response_model=NotificationRead)
def transition_workspace_notification(
    notification_id: str,
    payload: NotificationTransition,
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.manage")),
    ],
) -> NotificationRead:
    item = db.scalar(
        select(OperatingNotification).where(
            OperatingNotification.id == notification_id,
            OperatingNotification.tenant_id == access.membership.tenant_id,
            OperatingNotification.recipient_user_id == access.user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
    try:
        transition_notification(
            db,
            item=item,
            action=payload.action,
            actor_user_id=access.user.id,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    db.commit()
    db.refresh(item)
    return serialize_notification(item)


@router.get("/rules", response_model=list[EscalationRuleRead])
def list_escalation_rules(
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.view")),
    ],
) -> list[EscalationRuleRead]:
    for priority in ("P1", "P2", "P3", "P4"):
        ensure_default_escalation_rule(
            db,
            tenant_id=access.membership.tenant_id,
            priority=priority,
        )
    db.commit()
    rows = db.scalars(
        select(NotificationEscalationRule)
        .where(NotificationEscalationRule.tenant_id == access.membership.tenant_id)
        .order_by(NotificationEscalationRule.priority.asc())
    ).all()
    return [serialize_rule(item) for item in rows]


@router.put("/rules/{rule_key}", response_model=EscalationRuleRead)
def update_escalation_rule(
    rule_key: str,
    payload: EscalationRuleUpdate,
    db: DbSession,
    access: Annotated[
        WorkspaceAccess,
        Depends(require_permission("approvals.manage")),
    ],
) -> EscalationRuleRead:
    item = db.scalar(
        select(NotificationEscalationRule).where(
            NotificationEscalationRule.tenant_id == access.membership.tenant_id,
            NotificationEscalationRule.rule_key == rule_key,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Escalation rule not found")

    changes = payload.model_dump(exclude_unset=True)
    if "channels" in changes:
        item.channels = list(changes.pop("channels") or [])
    if "stage_delays_seconds" in changes:
        item.stage_delays_seconds = list(changes.pop("stage_delays_seconds") or [])
    if "metadata" in changes:
        item.rule_metadata = dict(changes.pop("metadata") or {})
    for key, value in changes.items():
        setattr(item, key, value)

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="notification.escalation_rule.updated",
        resource_type="notification_escalation_rule",
        resource_id=item.id,
        metadata={
            "rule_key": item.rule_key,
            "priority": item.priority,
            "external_channels_enabled": False,
        },
    )
    db.commit()
    db.refresh(item)
    return serialize_rule(item)
