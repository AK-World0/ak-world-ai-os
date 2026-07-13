from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import AuditEvent
from app.schemas.governance import AuditRead


router = APIRouter(prefix="/workspaces/{workspace}/audit", tags=["audit"])


@router.get("", response_model=list[AuditRead])
def list_audit_events(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("audit.view"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[AuditRead]:
    stmt = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == access.membership.tenant_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
    )
    return [
        AuditRead(
            id=item.id,
            action=item.action,
            resource_type=item.resource_type,
            resource_id=item.resource_id,
            actor_user_id=item.actor_user_id,
            outcome=item.outcome,
            metadata=item.event_metadata,
            created_at=item.created_at,
        )
        for item in db.scalars(stmt).all()
    ]
