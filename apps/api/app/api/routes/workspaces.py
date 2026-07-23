from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.dependencies import CurrentUser, DbSession, WorkspaceAccess, require_permission
from app.core.security import hash_password
from app.models import Membership, Role, Tenant, User
from app.schemas.auth import WorkspaceSummary
from app.schemas.workspace import (
    WorkspaceContext,
    WorkspaceMemberCreate,
    WorkspaceMemberRead,
    WorkspaceMemberUpdate,
    WorkspaceOnboardRequest,
    WorkspaceRoleRead,
)
from app.services.access import serialize_membership, serialize_workspaces
from app.services.audit import record_audit_event
from app.services.bootstrap import ensure_tenant_roles
from app.services.entitlements import ensure_plan_catalog, ensure_tenant_subscription, get_entitlement_snapshot
from app.services.quotas import QuotaExceededError, ensure_quota_available


router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _serialize_member(item: Membership) -> WorkspaceMemberRead:
    return WorkspaceMemberRead(
        membership_id=item.id,
        user_id=item.user.id,
        email=item.user.email,
        full_name=item.user.full_name,
        role_code=item.role.code,
        role_name=item.role.name,
        status=item.status,
        is_platform_admin=item.user.is_platform_admin,
        created_at=item.created_at,
    )


def _load_member(db: DbSession, *, tenant_id: str, membership_id: str) -> Membership | None:
    return db.scalar(
        select(Membership)
        .where(Membership.id == membership_id, Membership.tenant_id == tenant_id)
        .options(selectinload(Membership.user), selectinload(Membership.role))
    )


def _can_assign_owner(access: WorkspaceAccess) -> bool:
    return access.user.is_platform_admin or access.membership.role.code == "owner"


def _active_owner_count(db: DbSession, tenant_id: str) -> int:
    return int(
        db.scalar(
            select(func.count(Membership.id))
            .join(Role, Role.id == Membership.role_id)
            .where(
                Membership.tenant_id == tenant_id,
                Membership.status == "active",
                Role.code == "owner",
            )
        )
        or 0
    )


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


@router.get("/{workspace}/roles", response_model=list[WorkspaceRoleRead])
def list_workspace_roles(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("users.manage"))],
) -> list[WorkspaceRoleRead]:
    roles = db.scalars(
        select(Role)
        .where(Role.tenant_id == access.membership.tenant_id)
        .options(selectinload(Role.permissions))
        .order_by(Role.name)
    ).all()
    return [
        WorkspaceRoleRead(
            id=item.id,
            code=item.code,
            name=item.name,
            description=item.description,
            permission_codes=sorted(permission.code for permission in item.permissions),
        )
        for item in roles
        if item.code in {"owner", "admin", "manager", "member", "viewer"}
    ]


@router.get("/{workspace}/members", response_model=list[WorkspaceMemberRead])
def list_workspace_members(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> list[WorkspaceMemberRead]:
    items = db.scalars(
        select(Membership)
        .where(Membership.tenant_id == access.membership.tenant_id)
        .options(selectinload(Membership.user), selectinload(Membership.role))
        .order_by(Membership.created_at)
    ).all()
    return [_serialize_member(item) for item in items]


@router.post("/{workspace}/members", response_model=WorkspaceMemberRead, status_code=status.HTTP_201_CREATED)
def create_workspace_member(
    payload: WorkspaceMemberCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("users.manage"))],
) -> WorkspaceMemberRead:
    if payload.role_code == "owner" and not _can_assign_owner(access):
        raise HTTPException(status_code=403, detail="Only a workspace owner or platform administrator can assign the owner role")

    tenant_id = access.membership.tenant_id
    roles = ensure_tenant_roles(db, access.membership.tenant)
    role = roles.get(payload.role_code)
    if role is None:
        raise HTTPException(status_code=400, detail="Unsupported workspace role")

    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        if not payload.temporary_password:
            raise HTTPException(status_code=422, detail="A temporary password is required for a new user account")
        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.temporary_password),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(user)
        db.flush()
    elif not user.is_active:
        raise HTTPException(status_code=409, detail="Existing user account is inactive")
    elif user.is_platform_admin and not access.user.is_platform_admin:
        raise HTTPException(status_code=403, detail="Platform administrator accounts can only be linked by a platform administrator")

    membership = db.scalar(
        select(Membership).where(Membership.tenant_id == tenant_id, Membership.user_id == user.id)
    )
    if membership is not None and membership.status == "active":
        raise HTTPException(status_code=409, detail="User is already an active workspace member")

    if membership is None:
        if not user.is_platform_admin and db.scalar(
            select(func.count(Membership.id)).where(
                Membership.tenant_id == tenant_id,
                Membership.user_id == user.id,
                Membership.status == "active",
            )
        ) == 0:
            try:
                ensure_quota_available(db, tenant_id=tenant_id, resource="users")
            except QuotaExceededError as exc:
                raise HTTPException(status_code=429, detail=str(exc)) from exc
        membership = Membership(
            tenant_id=tenant_id,
            user_id=user.id,
            role_id=role.id,
            status="active",
        )
        db.add(membership)
    else:
        if not user.is_platform_admin:
            try:
                ensure_quota_available(db, tenant_id=tenant_id, resource="users")
            except QuotaExceededError as exc:
                raise HTTPException(status_code=429, detail=str(exc)) from exc
        membership.role_id = role.id
        membership.status = "active"

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="workspace.member.created",
        resource_type="membership",
        resource_id=membership.id,
        metadata={"user_id": user.id, "email": user.email, "role_code": role.code},
    )
    db.commit()
    item = _load_member(db, tenant_id=tenant_id, membership_id=membership.id)
    if item is None:
        raise HTTPException(status_code=500, detail="Workspace member could not be reloaded")
    return _serialize_member(item)


@router.patch("/{workspace}/members/{membership_id}", response_model=WorkspaceMemberRead)
def update_workspace_member(
    membership_id: str,
    payload: WorkspaceMemberUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("users.manage"))],
) -> WorkspaceMemberRead:
    tenant_id = access.membership.tenant_id
    item = _load_member(db, tenant_id=tenant_id, membership_id=membership_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if item.user.is_platform_admin and not access.user.is_platform_admin:
        raise HTTPException(status_code=403, detail="Platform administrator membership can only be changed by a platform administrator")
    if payload.role_code == "owner" and not _can_assign_owner(access):
        raise HTTPException(status_code=403, detail="Only a workspace owner or platform administrator can assign the owner role")

    changing_owner = item.role.code == "owner" and (
        (payload.role_code is not None and payload.role_code != "owner")
        or payload.status == "inactive"
    )
    if changing_owner and _active_owner_count(db, tenant_id) <= 1:
        raise HTTPException(status_code=409, detail="The last active workspace owner cannot be removed or demoted")
    if item.user_id == access.user.id and payload.status == "inactive":
        raise HTTPException(status_code=409, detail="You cannot deactivate your own active workspace membership")

    if payload.status == "active" and item.status != "active" and not item.user.is_platform_admin:
        try:
            ensure_quota_available(db, tenant_id=tenant_id, resource="users")
        except QuotaExceededError as exc:
            raise HTTPException(status_code=429, detail=str(exc)) from exc

    if payload.role_code is not None:
        roles = ensure_tenant_roles(db, access.membership.tenant)
        role = roles.get(payload.role_code)
        if role is None:
            raise HTTPException(status_code=400, detail="Unsupported workspace role")
        item.role_id = role.id
        # Keep the already-loaded relationship synchronized in the current SQLAlchemy identity map.
        item.role = role
    if payload.status is not None:
        item.status = payload.status

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="workspace.member.updated",
        resource_type="membership",
        resource_id=item.id,
        metadata={
            "user_id": item.user_id,
            "role_code": payload.role_code,
            "status": payload.status,
        },
    )
    db.commit()
    refreshed = _load_member(db, tenant_id=tenant_id, membership_id=item.id)
    if refreshed is None:
        raise HTTPException(status_code=500, detail="Workspace member could not be reloaded")
    return _serialize_member(refreshed)
