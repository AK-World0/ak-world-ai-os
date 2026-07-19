from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import Membership, PlanEntitlement, Role, SubscriptionEvent, SubscriptionPlan, Tenant, TenantSubscription, User
from app.schemas.billing import AdminProviderEventRequest, AdminSubscriptionUpdate, BillingSummary, PlanRead, PlatformTenantRead, QuotaRead, SubscriptionEventRead, SubscriptionRead
from app.services.audit import record_audit_event
from app.services.entitlements import ensure_plan_catalog, get_entitlement_snapshot
from app.services.quotas import get_quota_snapshot
from app.services.subscription_lifecycle import apply_admin_subscription_update, process_verified_subscription_event

router = APIRouter(prefix="/workspaces/{workspace}/billing", tags=["billing"])
settings = get_settings()

def _require_platform_admin(access: WorkspaceAccess) -> None:
    if not access.user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AK World platform administrator access required")

def serialize_plan(db: DbSession, item: SubscriptionPlan) -> PlanRead:
    snapshot_modules = [row.module_key for row in db.scalars(select(PlanEntitlement).where(PlanEntitlement.plan_id == item.id, PlanEntitlement.enabled.is_(True)).order_by(PlanEntitlement.module_key)).all()]
    return PlanRead(code=item.code, name=item.name, description=item.description, status=item.status, sort_order=item.sort_order, monthly_price_cents=item.monthly_price_cents, annual_price_cents=item.annual_price_cents, limits={"users": item.user_limit, "agents": item.agent_limit, "integrations": item.integration_limit, "ai_credits_monthly": item.ai_credits_monthly, "storage_mb": item.storage_mb}, allowed_modules=snapshot_modules, pricing_status=str(item.plan_metadata.get("pricing_status", "configure_before_launch")))

def serialize_subscription(item: TenantSubscription, plan: SubscriptionPlan) -> SubscriptionRead:
    return SubscriptionRead(id=item.id, tenant_id=item.tenant_id, plan_code=plan.code, plan_name=plan.name, status=item.status, billing_cycle=item.billing_cycle, provider=item.provider, provider_customer_id=item.provider_customer_id, provider_subscription_id=item.provider_subscription_id, current_period_start=item.current_period_start, current_period_end=item.current_period_end, cancel_at_period_end=item.cancel_at_period_end)

def serialize_quota(db: DbSession, tenant_id: str) -> QuotaRead:
    quota = get_quota_snapshot(db, tenant_id)
    return QuotaRead(limits=quota.limits, usage=quota.usage, remaining=quota.remaining)

def serialize_event(item: SubscriptionEvent) -> SubscriptionEventRead:
    return SubscriptionEventRead(id=item.id, tenant_id=item.tenant_id, subscription_id=item.subscription_id, provider=item.provider, provider_event_id=item.provider_event_id, event_type=item.event_type, processing_status=item.processing_status, payload_hash=item.payload_hash, occurred_at=item.occurred_at, processed_at=item.processed_at, created_at=item.created_at)

def build_billing_summary(db: DbSession, tenant_id: str) -> BillingSummary:
    ensure_plan_catalog(db)
    snapshot = get_entitlement_snapshot(db, tenant_id)
    row = db.execute(select(TenantSubscription, SubscriptionPlan).join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id).where(TenantSubscription.tenant_id == tenant_id)).first()
    subscription = serialize_subscription(row[0], row[1]) if row else None
    plan = serialize_plan(db, row[1]) if row else None
    paypal_configured = bool(settings.paypal_client_id and settings.paypal_client_secret and settings.paypal_webhook_id)
    return BillingSummary(subscription=subscription, plan=plan, allowed_modules=sorted(snapshot.allowed_modules), limits=snapshot.limits, quotas=serialize_quota(db, tenant_id), paypal_enabled=settings.paypal_enabled, paypal_environment=settings.paypal_environment, paypal_configured=paypal_configured, live_checkout_available=settings.paypal_enabled and paypal_configured, lifecycle_event_ledger_ready=True, paypal_webhook_verification_ready=False)

@router.get("/plans", response_model=list[PlanRead])
def list_plans(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))]) -> list[PlanRead]:
    ensure_plan_catalog(db); db.flush()
    items = db.scalars(select(SubscriptionPlan).where(SubscriptionPlan.status == "active", SubscriptionPlan.is_public.is_(True)).order_by(SubscriptionPlan.sort_order)).all()
    return [serialize_plan(db, item) for item in items]

@router.get("/summary", response_model=BillingSummary)
def billing_summary(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))]) -> BillingSummary:
    return build_billing_summary(db, access.membership.tenant_id)

@router.post("/admin/subscription", response_model=BillingSummary)
def update_subscription(payload: AdminSubscriptionUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))]) -> BillingSummary:
    _require_platform_admin(access)
    item = apply_admin_subscription_update(db, tenant_id=access.membership.tenant_id, plan_code=payload.plan_code, status=payload.status, billing_cycle=payload.billing_cycle, cancel_at_period_end=payload.cancel_at_period_end, note=payload.note)
    record_audit_event(db, tenant_id=access.membership.tenant_id, actor_user_id=access.user.id, action="billing.subscription.admin_updated", resource_type="tenant_subscription", resource_id=item.id, metadata={"plan_code": payload.plan_code, "status": payload.status, "billing_cycle": payload.billing_cycle, "cancel_at_period_end": payload.cancel_at_period_end, "provider": "manual"})
    db.commit()
    return build_billing_summary(db, access.membership.tenant_id)

@router.get("/admin/tenants", response_model=list[PlatformTenantRead])
def list_platform_tenants(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))]) -> list[PlatformTenantRead]:
    _require_platform_admin(access)
    tenants = db.scalars(select(Tenant).order_by(Tenant.tenant_number)).all()
    rows: list[PlatformTenantRead] = []
    for tenant in tenants:
        sub_row = db.execute(select(TenantSubscription, SubscriptionPlan).join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id).where(TenantSubscription.tenant_id == tenant.id)).first()
        snapshot = get_entitlement_snapshot(db, tenant.id)
        owner_row = db.execute(select(User).join(Membership, Membership.user_id == User.id).join(Role, Role.id == Membership.role_id).where(Membership.tenant_id == tenant.id, Membership.status == "active", Role.code == "owner").order_by(Membership.created_at)).first()
        owner = owner_row[0] if owner_row else None
        subscription = sub_row[0] if sub_row else None
        plan = sub_row[1] if sub_row else None
        rows.append(PlatformTenantRead(id=tenant.id, tenant_number=tenant.tenant_number, slug=tenant.slug, name=tenant.name, tenant_status=tenant.status, owner_email=owner.email if owner else None, owner_name=owner.full_name if owner else None, plan_code=plan.code if plan else None, plan_name=plan.name if plan else None, subscription_status=subscription.status if subscription else "unconfigured", billing_cycle=subscription.billing_cycle if subscription else None, provider=subscription.provider if subscription else None, cancel_at_period_end=subscription.cancel_at_period_end if subscription else False, allowed_module_count=len([key for key in snapshot.allowed_modules if not key.endswith("_api")]), quotas=serialize_quota(db, tenant.id), created_at=tenant.created_at))
    return rows

@router.post("/admin/tenants/{tenant_id}/subscription", response_model=PlatformTenantRead)
def update_tenant_subscription(tenant_id: str, payload: AdminSubscriptionUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))]) -> PlatformTenantRead:
    _require_platform_admin(access)
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id))
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    item = apply_admin_subscription_update(db, tenant_id=tenant.id, plan_code=payload.plan_code, status=payload.status, billing_cycle=payload.billing_cycle, cancel_at_period_end=payload.cancel_at_period_end, note=payload.note)
    record_audit_event(db, tenant_id=tenant.id, actor_user_id=access.user.id, action="billing.subscription.platform_admin_updated", resource_type="tenant_subscription", resource_id=item.id, metadata={"plan_code": payload.plan_code, "status": payload.status, "billing_cycle": payload.billing_cycle, "cancel_at_period_end": payload.cancel_at_period_end, "managed_from_workspace": access.membership.tenant.slug})
    db.commit()
    return next(row for row in list_platform_tenants(db, access) if row.id == tenant.id)

@router.get("/admin/events", response_model=list[SubscriptionEventRead])
def list_subscription_events(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))], limit: int = Query(default=50, ge=1, le=200)) -> list[SubscriptionEventRead]:
    _require_platform_admin(access)
    items = db.scalars(select(SubscriptionEvent).order_by(SubscriptionEvent.created_at.desc()).limit(limit)).all()
    return [serialize_event(item) for item in items]

@router.post("/admin/provider-events/simulate", response_model=SubscriptionEventRead)
def simulate_verified_provider_event(payload: AdminProviderEventRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))]) -> SubscriptionEventRead:
    _require_platform_admin(access)
    tenant = db.scalar(select(Tenant).where(Tenant.id == payload.tenant_id))
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    event, subscription = process_verified_subscription_event(db, provider="manual_simulation", provider_event_id=payload.provider_event_id, event_type=payload.event_type, payload=payload.payload, tenant_id=tenant.id, plan_code=payload.plan_code)
    record_audit_event(db, tenant_id=tenant.id, actor_user_id=access.user.id, action="billing.provider_event.simulated", resource_type="subscription_event", resource_id=event.id, metadata={"event_type": payload.event_type, "processing_status": event.processing_status, "subscription_id": subscription.id if subscription else None, "external_provider_call": False})
    db.commit()
    return serialize_event(event)
