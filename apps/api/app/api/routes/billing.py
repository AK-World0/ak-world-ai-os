from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import PlanEntitlement, SubscriptionPlan, TenantSubscription
from app.schemas.billing import AdminSubscriptionUpdate, BillingSummary, PlanRead, SubscriptionRead
from app.services.audit import record_audit_event
from app.services.entitlements import (
    ensure_plan_catalog,
    get_entitlement_snapshot,
    set_tenant_subscription,
)


router = APIRouter(prefix="/workspaces/{workspace}/billing", tags=["billing"])
settings = get_settings()


def serialize_plan(db: DbSession, item: SubscriptionPlan) -> PlanRead:
    snapshot_modules = [
        row.module_key
        for row in db.scalars(
            select(PlanEntitlement)
            .where(
                PlanEntitlement.plan_id == item.id,
                PlanEntitlement.enabled.is_(True),
            )
            .order_by(PlanEntitlement.module_key)
        ).all()
    ]
    return PlanRead(
        code=item.code,
        name=item.name,
        description=item.description,
        status=item.status,
        sort_order=item.sort_order,
        monthly_price_cents=item.monthly_price_cents,
        annual_price_cents=item.annual_price_cents,
        limits={
            "users": item.user_limit,
            "agents": item.agent_limit,
            "integrations": item.integration_limit,
            "ai_credits_monthly": item.ai_credits_monthly,
            "storage_mb": item.storage_mb,
        },
        allowed_modules=snapshot_modules,
        pricing_status=str(item.plan_metadata.get("pricing_status", "configure_before_launch")),
    )


def serialize_subscription(item: TenantSubscription, plan: SubscriptionPlan) -> SubscriptionRead:
    return SubscriptionRead(
        id=item.id,
        tenant_id=item.tenant_id,
        plan_code=plan.code,
        plan_name=plan.name,
        status=item.status,
        billing_cycle=item.billing_cycle,
        provider=item.provider,
        provider_customer_id=item.provider_customer_id,
        provider_subscription_id=item.provider_subscription_id,
        current_period_start=item.current_period_start,
        current_period_end=item.current_period_end,
        cancel_at_period_end=item.cancel_at_period_end,
    )


@router.get("/plans", response_model=list[PlanRead])
def list_plans(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> list[PlanRead]:
    ensure_plan_catalog(db)
    db.flush()
    items = db.scalars(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.status == "active", SubscriptionPlan.is_public.is_(True))
        .order_by(SubscriptionPlan.sort_order)
    ).all()
    return [serialize_plan(db, item) for item in items]


@router.get("/summary", response_model=BillingSummary)
def billing_summary(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> BillingSummary:
    ensure_plan_catalog(db)
    snapshot = get_entitlement_snapshot(db, access.membership.tenant_id)
    row = db.execute(
        select(TenantSubscription, SubscriptionPlan)
        .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
        .where(TenantSubscription.tenant_id == access.membership.tenant_id)
    ).first()
    subscription = serialize_subscription(row[0], row[1]) if row else None
    plan = serialize_plan(db, row[1]) if row else None
    paypal_configured = bool(settings.paypal_client_id and settings.paypal_client_secret and settings.paypal_webhook_id)
    return BillingSummary(
        subscription=subscription,
        plan=plan,
        allowed_modules=sorted(snapshot.allowed_modules),
        limits=snapshot.limits,
        paypal_enabled=settings.paypal_enabled,
        paypal_environment=settings.paypal_environment,
        paypal_configured=paypal_configured,
        live_checkout_available=settings.paypal_enabled and paypal_configured,
    )


@router.post("/admin/subscription", response_model=BillingSummary)
def update_subscription(
    payload: AdminSubscriptionUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> BillingSummary:
    if not access.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the AK World platform administrator can manually assign subscription plans.",
        )

    item = set_tenant_subscription(
        db,
        tenant_id=access.membership.tenant_id,
        plan_code=payload.plan_code,
        status=payload.status,
        billing_cycle=payload.billing_cycle,
    )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="billing.subscription.admin_updated",
        resource_type="tenant_subscription",
        resource_id=item.id,
        metadata={
            "plan_code": payload.plan_code,
            "status": payload.status,
            "billing_cycle": payload.billing_cycle,
            "provider": "manual",
        },
    )
    db.commit()
    return billing_summary(db, access)
