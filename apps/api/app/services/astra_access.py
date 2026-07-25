from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.security import hash_password
from app.models import AIModelCatalog, AIRoutePolicy, Membership, Role, Tenant, User
from app.models.billing import SubscriptionPlan, TenantSubscription
from app.services.ai_gateway import ensure_ai_catalog
from app.services.bootstrap import ensure_permission_catalog
from app.services.entitlements import ensure_plan_catalog, ensure_tenant_subscription

ASTRA_PLAN_CODES = {"astra_free", "astra_pro", "astra_max", "astra_business_os"}
ASTRA_GUEST_TENANT_SLUG = "astra-public-guest"
ASTRA_ACTIVE_SUBSCRIPTION_STATUSES = {"active", "trialing"}

ASTRA_PERMISSION_CODES = {
    "workspace.view",
    "ai.execute",
    "ai.usage.view",
    "projects.view",
    "projects.manage",
    "brain.retrieve",
    "billing.manage",
}


def _sync_astra_role_permissions(db: Session, membership: Membership) -> None:
    permission_by_code = ensure_permission_catalog(db)
    membership.role.permissions = [permission_by_code[code] for code in sorted(ASTRA_PERMISSION_CODES)]
    db.add(membership.role)
    db.flush()


def _astra_membership(db: Session, user_id: str) -> Membership | None:
    return db.scalar(
        select(Membership)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .join(TenantSubscription, TenantSubscription.tenant_id == Tenant.id)
        .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
        .where(
            Membership.user_id == user_id,
            Membership.status == "active",
            Tenant.status == "active",
            TenantSubscription.status.in_(sorted(ASTRA_ACTIVE_SUBSCRIPTION_STATUSES)),
            SubscriptionPlan.code.in_(sorted(ASTRA_PLAN_CODES)),
        )
        .options(
            selectinload(Membership.tenant),
            selectinload(Membership.role).selectinload(Role.permissions),
        )
        .order_by(Membership.created_at.asc())
    )




def _grant_platform_owner_astra_access(
    db: Session,
    *,
    user: User,
    membership: Membership,
) -> Membership:
    if not user.is_platform_admin:
        return membership
    subscription = ensure_tenant_subscription(
        db,
        tenant_id=membership.tenant_id,
        plan_code="astra_business_os",
        status="active",
        provider="manual",
        billing_cycle="manual",
        force_plan=True,
    )
    subscription.provider = "manual"
    subscription.status = "active"
    subscription.billing_cycle = "manual"
    subscription.cancel_at_period_end = False
    subscription.entitlement_verified_at = datetime.now(UTC)
    subscription.risk_status = "normal"
    subscription.subscription_metadata = {
        **dict(subscription.subscription_metadata or {}),
        "source": "platform_owner_no_purchase",
        "subscription_purchase_required": False,
        "owner_user_id": user.id,
    }
    db.flush()
    return membership


def ensure_astra_guest_tenant(db: Session) -> Tenant:
    tenant = db.scalar(select(Tenant).where(Tenant.slug == ASTRA_GUEST_TENANT_SLUG))
    if tenant is not None:
        if tenant.status != "active":
            tenant.status = "active"
        # Refresh provider/model order when commercial routing configuration changes.
        ensure_ai_catalog(db, tenant)
        db.flush()
        return tenant

    tenant = Tenant(
        tenant_number="AST-GUEST",
        slug=ASTRA_GUEST_TENANT_SLUG,
        name="Astra AI Public Guest Runtime",
        status="active",
    )
    db.add(tenant)
    db.flush()
    ensure_ai_catalog(db, tenant)
    db.flush()
    return tenant


def ensure_astra_runtime_policy(db: Session, tenant: Tenant) -> None:
    settings = get_settings()
    ensure_ai_catalog(db, tenant)
    policies = list(db.scalars(
        select(AIRoutePolicy).where(
            AIRoutePolicy.tenant_id == tenant.id,
            AIRoutePolicy.task_type.in_((
                "text.safe_analysis",
                "text.company_brain_analysis",
                "text.deep_research",
            )),
        )
    ).all())
    if not policies:
        return
    runtime_output_ceiling = max(
        settings.astra_personal_max_output_tokens,
        settings.astra_code_repair_max_output_tokens,
    )
    for policy in policies:
        policy.max_input_chars = settings.ai_max_input_chars
        policy.max_output_tokens = runtime_output_ceiling
        model = db.get(AIModelCatalog, policy.primary_model_id)
        if model is not None:
            model.max_output_tokens = max(model.max_output_tokens, runtime_output_ceiling)
        metadata = dict(policy.policy_metadata or {})
        metadata.update({"surface": "astra-ai", "identity": "Astra AI", "multimodal_read_only": True})
        policy.policy_metadata = metadata
    db.flush()


def ensure_astra_personal_workspace(db: Session, user: User) -> Membership:
    existing = _astra_membership(db, user.id)
    if existing is not None:
        ensure_astra_runtime_policy(db, existing.tenant)
        _sync_astra_role_permissions(db, existing)
        return _grant_platform_owner_astra_access(
            db, user=user, membership=existing
        )

    ensure_plan_catalog(db)
    tenant = Tenant(
        tenant_number=f"AST-{uuid.uuid4().hex[:8].upper()}",
        slug=f"astra-{uuid.uuid4().hex[:10]}",
        name=f"{(user.full_name.strip() or 'Astra User')}'s Astra AI",
        status="active",
    )
    db.add(tenant)
    db.flush()

    permission_by_code = ensure_permission_catalog(db)
    role = Role(
        tenant_id=tenant.id,
        code="astra_user",
        name="Astra AI User",
        description="Restricted personal Astra AI chat role.",
        is_system=True,
    )
    role.permissions = [permission_by_code[code] for code in sorted(ASTRA_PERMISSION_CODES)]
    db.add(role)
    db.flush()

    membership = Membership(
        tenant_id=tenant.id,
        user_id=user.id,
        role_id=role.id,
        status="active",
    )
    db.add(membership)
    db.flush()

    ensure_tenant_subscription(
        db,
        tenant_id=tenant.id,
        plan_code="astra_free",
        status="active",
        provider="manual",
        billing_cycle="manual",
        force_plan=True,
    )
    ensure_astra_runtime_policy(db, tenant)
    db.flush()

    membership.tenant = tenant
    membership.role = role
    return _grant_platform_owner_astra_access(
        db, user=user, membership=membership
    )


def random_unusable_password_hash() -> str:
    return hash_password(secrets.token_urlsafe(48))
