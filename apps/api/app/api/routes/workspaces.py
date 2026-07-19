from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession, WorkspaceAccess, require_permission
from app.core.security import hash_password
from app.models import Membership, Tenant, User
from app.schemas.auth import WorkspaceSummary
from app.schemas.workspace import WorkspaceContext, WorkspaceOnboardRequest
from app.services.access import serialize_membership, serialize_workspaces
from app.services.audit import record_audit_event
from app.services.bootstrap import ensure_tenant_roles
from app.services.entitlements import ensure_plan_catalog, ensure_tenant_subscription, get_entitlement_snapshot


router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceSummary])
def list_workspaces(current_user: CurrentUser, db: DbSession) -> list[WorkspaceSummary]:
    return serialize_workspaces(db, current_user)


@router.post("/onboard", response_model=WorkspaceSummary, status_code=status.HTTP_201_CREATED)
def onboard_workspace(payload: WorkspaceOnboardRequest, current_user: CurrentUser, db: DbSession) -> WorkspaceSummary:
    if not current_user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Platform administrator access required")

    slug = payload.slug.strip().lower()
    if db.scalar(select(Tenant).where(Tenant.slug == slug)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Workspace slug already exists")

    ensure_plan_catalog(db)
    tenant = Tenant(
        tenant_number=f"TNT-{uuid.uuid4().hex[:8].upper()}",
        slug=slug,
        name=payload.company_name.strip(),
        status="active",
    )
    db.add(tenant)
    db.flush()

    roles = ensure_tenant_roles(db, tenant)
    normalized_email = payload.owner_email.strip().lower()
    owner = db.scalar(select(User).where(User.email == normalized_email))
    if owner is None:
        owner = User(
            email=normalized_email,
            full_name=payload.owner_name.strip(),
            password_hash=hash_password(payload.temporary_password),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(owner)
        db.flush()
    elif not owner.is_active:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Existing owner account is inactive")

    membership = db.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == owner.id)
    )
    if membership is None:
        membership = Membership(
            tenant_id=tenant.id,
            user_id=owner.id,
            role_id=roles["owner"].id,
            status="active",
        )
        db.add(membership)
        db.flush()

    if current_user.id != owner.id:
        platform_membership = Membership(
            tenant_id=tenant.id,
            user_id=current_user.id,
            role_id=roles["admin"].id,
            status="active",
        )
        db.add(platform_membership)
        db.flush()

    ensure_tenant_subscription(
        db,
        tenant_id=tenant.id,
        plan_code=payload.plan_code,
        status="active",
        provider="manual",
        billing_cycle="manual",
        force_plan=True,
    )
    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=current_user.id,
        action="workspace.onboarded",
        resource_type="tenant",
        resource_id=tenant.id,
        metadata={
            "slug": tenant.slug,
            "owner_email": normalized_email,
            "plan_code": payload.plan_code,
            "activation_mode": "platform_admin_manual",
        },
    )
    db.commit()
    db.refresh(membership)
    membership.tenant = tenant
    membership.role = roles["owner"]
    return serialize_membership(db, membership)


@router.get("/{workspace}/context", response_model=WorkspaceContext)
def workspace_context(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> WorkspaceContext:
    tenant = access.membership.tenant
    snapshot = get_entitlement_snapshot(db, tenant.id)
    return WorkspaceContext(
        id=tenant.id,
        tenant_number=tenant.tenant_number,
        slug=tenant.slug,
        name=tenant.name,
        status=tenant.status,
        role=access.membership.role.code,
        permissions=sorted(access.permission_codes),
        plan_code=snapshot.plan_code,
        plan_name=snapshot.plan_name,
        subscription_status=snapshot.subscription_status,
        allowed_modules=sorted(snapshot.allowed_modules),
        limits=snapshot.limits,
    )
