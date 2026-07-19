from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Membership, Role, Tenant, User
from app.schemas.auth import UserSummary, WorkspaceSummary
from app.services.entitlements import get_entitlement_snapshot


def load_user_with_memberships(db: Session, user_id: str) -> User | None:
    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(
            selectinload(User.memberships).selectinload(Membership.tenant),
            selectinload(User.memberships).selectinload(Membership.role).selectinload(Role.permissions),
        )
    )
    return db.scalar(stmt)


def serialize_user(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_platform_admin=user.is_platform_admin,
    )


def serialize_membership(db: Session, membership: Membership) -> WorkspaceSummary:
    snapshot = get_entitlement_snapshot(db, membership.tenant_id)
    return WorkspaceSummary(
        id=membership.tenant.id,
        tenant_number=membership.tenant.tenant_number,
        slug=membership.tenant.slug,
        name=membership.tenant.name,
        role=membership.role.code,
        permissions=sorted(permission.code for permission in membership.role.permissions),
        plan_code=snapshot.plan_code,
        plan_name=snapshot.plan_name,
        subscription_status=snapshot.subscription_status,
        allowed_modules=sorted(snapshot.allowed_modules),
        limits=snapshot.limits,
    )


def serialize_workspaces(db: Session, user: User) -> list[WorkspaceSummary]:
    workspaces: list[WorkspaceSummary] = []
    for membership in user.memberships:
        if membership.status != "active" or membership.tenant.status != "active":
            continue
        workspaces.append(serialize_membership(db, membership))
    return sorted(workspaces, key=lambda item: item.tenant_number)


def get_membership_for_workspace(db: Session, *, user_id: str, workspace_slug: str) -> Membership | None:
    stmt = (
        select(Membership)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(
            Membership.user_id == user_id,
            Membership.status == "active",
            Tenant.slug == workspace_slug,
            Tenant.status == "active",
        )
        .options(
            selectinload(Membership.tenant),
            selectinload(Membership.role).selectinload(Role.permissions),
        )
    )
    return db.scalar(stmt)
