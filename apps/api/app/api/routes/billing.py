from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    ApprovalRequest,
    Membership,
    PaymentTransaction,
    PlanEntitlement,
    Role,
    SubscriptionEvent,
    SubscriptionPlan,
    Tenant,
    TenantSubscription,
    User,
)
from app.schemas.billing import (
    AdminProviderEventRequest,
    AdminSubscriptionUpdate,
    BillingSummary,
    PayPalCheckoutApprove,
    PayPalCheckoutCreate,
    PayPalCheckoutPrepareRead,
    PayPalCheckoutRead,
    PayPalCheckoutStatusRead,
    PayPalSdkConfigRead,
    PayPalSubscriptionActionRead,
    PayPalSubscriptionCancel,
    PayPalWebhookAck,
    PlanRead,
    PlatformTenantRead,
    QuotaRead,
    RefundRequestCreate,
    RefundRequestRead,
    SubscriptionEventRead,
    SubscriptionRead,
)
from app.services.audit import record_audit_event
from app.services.commercial_billing import (
    CommercialBillingError,
    handle_paypal_transaction_event,
    parse_datetime,
    paypal_provider_subscription_id,
    resolve_paypal_subscription_id,
    sync_subscription_billing_period,
    verify_paypal_context,
)
from app.services.commercial_security import (
    CommercialSecurityError,
    assess_checkout_risk,
    record_risk_event,
    request_device_id,
    request_ip,
    secure_hash,
    velocity_check,
    verify_turnstile,
)
from app.services.entitlements import ensure_plan_catalog, get_entitlement_snapshot
from app.services.paypal_billing import (
    PAYPAL_EVENT_MAP,
    PAYPAL_TRANSACTION_EVENTS,
    PayPalBillingError,
    PayPalClient,
    paypal_checkout_ready,
    paypal_plan_id,
)
from app.services.platform_secrets import runtime_settings
from app.services.quotas import get_quota_snapshot
from app.services.subscription_lifecycle import (
    apply_admin_subscription_update,
    process_verified_subscription_event,
    record_subscription_event,
)

router = APIRouter(prefix="/workspaces/{workspace}/billing", tags=["billing"])
public_router = APIRouter(prefix="/billing/webhooks", tags=["billing-webhooks"])


def _require_platform_admin(access: WorkspaceAccess) -> None:
    if not access.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AK World platform administrator access required",
        )


def serialize_plan(db: DbSession, item: SubscriptionPlan) -> PlanRead:
    snapshot_modules = [
        row.module_key
        for row in db.scalars(
            select(PlanEntitlement)
            .where(PlanEntitlement.plan_id == item.id, PlanEntitlement.enabled.is_(True))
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


def serialize_quota(db: DbSession, tenant_id: str) -> QuotaRead:
    quota = get_quota_snapshot(db, tenant_id)
    return QuotaRead(limits=quota.limits, usage=quota.usage, remaining=quota.remaining)


def serialize_event(item: SubscriptionEvent) -> SubscriptionEventRead:
    return SubscriptionEventRead(
        id=item.id,
        tenant_id=item.tenant_id,
        subscription_id=item.subscription_id,
        provider=item.provider,
        provider_event_id=item.provider_event_id,
        event_type=item.event_type,
        processing_status=item.processing_status,
        payload_hash=item.payload_hash,
        occurred_at=item.occurred_at,
        processed_at=item.processed_at,
        created_at=item.created_at,
    )


def serialize_refund_request(
    item: ApprovalRequest,
    *,
    tenant_name: str | None = None,
) -> RefundRequestRead:
    evidence = dict(item.evidence or {})
    environment = str(evidence.get("paypal_environment") or "sandbox")
    if environment not in {"sandbox", "live"}:
        environment = "sandbox"
    return RefundRequestRead(
        id=item.id,
        tenant_id=item.tenant_id,
        tenant_name=tenant_name,
        payment_transaction_id=str(evidence.get("payment_transaction_id") or ""),
        provider_transaction_id=str(evidence.get("provider_transaction_id") or ""),
        provider_subscription_id=str(evidence.get("provider_subscription_id") or "") or None,
        amount_cents=int(evidence.get("amount_cents") or 0),
        currency=str(evidence.get("currency") or "USD").upper(),
        paypal_environment=environment,
        reason=str(evidence.get("reason") or item.summary or ""),
        status=item.status,
        owner_note=item.resolution_note or "",
        provider_refund_id=str(evidence.get("provider_refund_id") or "") or None,
        provider_refund_state=str(evidence.get("provider_refund_state") or "") or None,
        created_at=item.created_at,
        resolved_at=item.resolved_at,
    )


def build_billing_summary(db: DbSession, tenant_id: str) -> BillingSummary:
    settings = runtime_settings(db)
    plans = ensure_plan_catalog(db)
    snapshot = get_entitlement_snapshot(db, tenant_id)
    row = db.execute(
        select(TenantSubscription, SubscriptionPlan)
        .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
        .where(TenantSubscription.tenant_id == tenant_id)
    ).first()
    subscription = serialize_subscription(row[0], row[1]) if row else None
    plan = serialize_plan(db, row[1]) if row else None
    paypal_configured = bool(
        settings.paypal_client_id
        and settings.paypal_client_secret
        and settings.paypal_webhook_id
        and settings.paypal_merchant_id
    )
    paypal_ready = paypal_checkout_ready(settings, list(plans.values())) and bool(settings.paypal_merchant_id)
    return BillingSummary(
        subscription=subscription,
        plan=plan,
        allowed_modules=sorted(snapshot.allowed_modules),
        limits=snapshot.limits,
        quotas=serialize_quota(db, tenant_id),
        paypal_enabled=settings.paypal_enabled,
        paypal_environment=settings.paypal_environment,
        paypal_configured=paypal_configured,
        live_checkout_available=paypal_ready,
        lifecycle_event_ledger_ready=True,
        paypal_webhook_verification_ready=bool(settings.paypal_enabled and paypal_configured),
    )


@router.get("/plans", response_model=list[PlanRead])
def list_plans(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> list[PlanRead]:
    del access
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
    return build_billing_summary(db, access.membership.tenant_id)


@router.get("/refund-requests", response_model=list[RefundRequestRead])
def list_refund_requests(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> list[RefundRequestRead]:
    items = db.scalars(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.tenant_id == access.membership.tenant_id,
            ApprovalRequest.action_type == "billing.refund_request",
        )
        .order_by(ApprovalRequest.created_at.desc())
    ).all()
    return [
        serialize_refund_request(item, tenant_name=access.membership.tenant.name)
        for item in items
    ]


@router.post(
    "/refund-requests",
    response_model=RefundRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def create_refund_request(
    payload: RefundRequestCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> RefundRequestRead:
    query = select(PaymentTransaction).where(
        PaymentTransaction.tenant_id == access.membership.tenant_id,
        PaymentTransaction.provider == "paypal",
        PaymentTransaction.transaction_type == "payment",
        PaymentTransaction.status == "completed",
    )
    if payload.payment_transaction_id:
        query = query.where(PaymentTransaction.id == payload.payment_transaction_id)
    payment = db.scalar(query.order_by(PaymentTransaction.created_at.desc()))
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No completed PayPal payment is available for a refund request.",
        )
    if (
        payment.risk_status in {"refunded", "reversed", "disputed", "chargeback"}
        or int(payment.refund_amount_cents or 0) > 0
        or int(payment.chargeback_amount_cents or 0) > 0
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This PayPal payment has already been refunded, reversed, disputed or charged back.",
        )

    requests = db.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.tenant_id == access.membership.tenant_id,
            ApprovalRequest.action_type == "billing.refund_request",
            ApprovalRequest.status.in_(["pending", "approved", "processing"]),
        )
    ).all()
    duplicate = next(
        (
            item
            for item in requests
            if str(dict(item.evidence or {}).get("payment_transaction_id") or "") == payment.id
        ),
        None,
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A refund request already exists for this payment.",
        )

    payment_metadata = dict(payment.transaction_metadata or {})
    paypal_environment = str(payment_metadata.get("paypal_environment") or runtime_settings(db).paypal_environment)
    if paypal_environment not in {"sandbox", "live"}:
        paypal_environment = "sandbox"
    item = ApprovalRequest(
        tenant_id=access.membership.tenant_id,
        requested_by_user_id=access.user.id,
        requested_by_agent_id=None,
        action_type="billing.refund_request",
        risk_level="high",
        status="pending",
        title=f"Refund request for PayPal payment {payment.provider_transaction_id}",
        summary=payload.reason.strip(),
        evidence={
            "payment_transaction_id": payment.id,
            "provider_transaction_id": payment.provider_transaction_id,
            "provider_subscription_id": payment.provider_subscription_id,
            "amount_cents": payment.gross_amount_cents,
            "currency": payment.currency,
            "paypal_environment": paypal_environment,
            "reason": payload.reason.strip(),
            "refund_policy": "manual_owner_review_required",
            "automatic_refund": False,
        },
        required_permission="billing.manage",
        resolution_note="",
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="billing.refund.requested",
        resource_type="approval_request",
        resource_id=item.id,
        metadata={
            "payment_transaction_id": payment.id,
            "provider_transaction_id": payment.provider_transaction_id,
            "automatic_refund": False,
        },
    )
    db.commit()
    return serialize_refund_request(item, tenant_name=access.membership.tenant.name)


@router.get("/checkout/paypal/sdk-config", response_model=PayPalSdkConfigRead)
def paypal_sdk_config(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalSdkConfigRead:
    del access
    settings = runtime_settings(db)
    return PayPalSdkConfigRead(
        enabled=bool(
            settings.paypal_enabled
            and settings.paypal_client_id
            and settings.paypal_client_secret
            and settings.paypal_webhook_id
            and settings.paypal_merchant_id
        ),
        environment=settings.paypal_environment,
        client_id=settings.paypal_client_id if settings.paypal_enabled else "",
        currency=settings.paypal_settlement_currency,
        merchant_label=settings.paypal_merchant_label,
    )


def _protected_checkout_context(
    *,
    payload: PayPalCheckoutCreate,
    request: Request,
    db: DbSession,
    access: WorkspaceAccess,
) -> tuple[object, SubscriptionPlan, TenantSubscription, str, str, object]:
    settings = runtime_settings(db)
    if not settings.paypal_enabled:
        raise HTTPException(status_code=503, detail="Secure subscription checkout is temporarily unavailable")
    if not settings.paypal_merchant_id:
        raise HTTPException(status_code=503, detail="Payment merchant verification is not configured")

    ip = request_ip(request)
    device_id = request_device_id(request, payload.device_id)
    try:
        verify_turnstile(token=payload.turnstile_token, remote_ip=ip, settings=settings)
        velocity_results = [
            velocity_check(
                bucket="checkout-user-hour",
                identifier=access.user.id,
                limit=settings.astra_checkout_user_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
            velocity_check(
                bucket="checkout-ip-hour",
                identifier=ip,
                limit=settings.astra_checkout_ip_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
            velocity_check(
                bucket="checkout-device-hour",
                identifier=device_id or "missing",
                limit=settings.astra_checkout_device_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
        ]
    except CommercialSecurityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    blocked_velocity = next((item for item in velocity_results if not item.allowed), None)
    if blocked_velocity:
        record_risk_event(
            db,
            event_type="checkout_velocity_blocked",
            risk_score=85,
            reasons=["checkout_velocity_limit"],
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=ip,
            device_id=device_id,
            metadata={"retry_after_seconds": blocked_velocity.retry_after_seconds},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many checkout attempts. Please wait before trying again.",
            headers={"Retry-After": str(blocked_velocity.retry_after_seconds)},
        )

    risk = assess_checkout_risk(
        db,
        user=access.user,
        ip=ip,
        device_id=device_id,
        settings=settings,
    )
    if risk.action == "block":
        record_risk_event(
            db,
            event_type="checkout_blocked",
            risk_score=risk.score,
            reasons=risk.reasons,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=ip,
            device_id=device_id,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This checkout requires account verification or owner review before payment.",
        )

    plans = ensure_plan_catalog(db)
    plan = plans.get(payload.plan_code)
    if plan is None or plan.status != "active" or plan.code == "astra_free":
        raise HTTPException(status_code=404, detail="Paid subscription plan not found")
    provider_plan_id = paypal_plan_id(plan, payload.billing_cycle, settings)
    if not provider_plan_id:
        raise HTTPException(
            status_code=409,
            detail=f"Secure {payload.billing_cycle} checkout is not configured for {plan.name}",
        )
    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == access.membership.tenant_id
        )
    )
    if subscription is None:
        raise HTTPException(status_code=409, detail="Workspace subscription record is missing")
    return settings, plan, subscription, provider_plan_id, device_id, risk


@router.post(
    "/checkout/paypal/prepare",
    response_model=PayPalCheckoutPrepareRead,
    status_code=status.HTTP_201_CREATED,
)
def prepare_paypal_sdk_checkout(
    payload: PayPalCheckoutCreate,
    request: Request,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalCheckoutPrepareRead:
    settings, plan, subscription, provider_plan_id, device_id, risk = _protected_checkout_context(
        payload=payload, request=request, db=db, access=access
    )
    checkout_token = secrets.token_urlsafe(24)
    expires_at = datetime.now(UTC) + timedelta(minutes=20)
    metadata = dict(subscription.subscription_metadata or {})
    metadata.update(
        {
            "pending_paypal_plan_code": payload.plan_code,
            "pending_paypal_billing_cycle": payload.billing_cycle,
            "pending_paypal_provider_plan_id": provider_plan_id,
            "pending_paypal_checkout_token_hash": secure_hash(checkout_token, settings=settings),
            "pending_paypal_checkout_expires_at": expires_at.isoformat(),
            "pending_paypal_checkout_action": "js_sdk_prepared",
            "pending_paypal_risk_score": risk.score,
            "pending_paypal_risk_reasons": risk.reasons,
            "pending_paypal_device_hash": secure_hash(device_id or "missing", settings=settings),
            "payment_entitlement_rule": "completed_verified_payment_only",
        }
    )
    if subscription.status not in {"active", "trialing"}:
        subscription.status = "pending"
        subscription.entitlement_verified_at = None
    subscription.provider = "paypal_pending"
    subscription.risk_status = "review_required" if risk.action == "review" else "normal"
    subscription.subscription_metadata = metadata
    if risk.action == "review":
        record_risk_event(
            db,
            event_type="checkout_manual_review",
            risk_score=risk.score,
            reasons=risk.reasons,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=request_ip(request),
            device_id=device_id,
            metadata={"plan_code": payload.plan_code},
        )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="billing.paypal.js_sdk_checkout_prepared",
        resource_type="tenant_subscription",
        resource_id=subscription.id,
        metadata={
            "plan_code": payload.plan_code,
            "billing_cycle": payload.billing_cycle,
            "environment": settings.paypal_environment,
            "risk_action": risk.action,
            "entitlements_changed_before_verified_payment": False,
        },
    )
    db.commit()
    price_cents = plan.annual_price_cents if payload.billing_cycle == "annual" else plan.monthly_price_cents
    return PayPalCheckoutPrepareRead(
        plan_code=plan.code,
        plan_name=plan.name,
        billing_cycle=payload.billing_cycle,
        provider_plan_id=provider_plan_id,
        checkout_token=checkout_token,
        custom_id=f"{subscription.tenant_id}:{checkout_token}",
        price_cents=int(price_cents or 0),
        currency=settings.paypal_settlement_currency,
        environment=settings.paypal_environment,
    )


@router.post("/checkout/paypal/approved", response_model=PayPalCheckoutStatusRead)
def attach_approved_paypal_subscription(
    payload: PayPalCheckoutApprove,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalCheckoutStatusRead:
    settings = runtime_settings(db)
    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == access.membership.tenant_id
        )
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Workspace subscription record is missing")
    metadata = dict(subscription.subscription_metadata or {})
    expected_hash = str(metadata.get("pending_paypal_checkout_token_hash") or "")
    expires_at = parse_datetime(metadata.get("pending_paypal_checkout_expires_at"))
    if not expected_hash or secure_hash(payload.checkout_token, settings=settings) != expected_hash:
        raise HTTPException(status_code=403, detail="Checkout verification token is invalid")
    if expires_at is None or expires_at < datetime.now(UTC):
        raise HTTPException(status_code=410, detail="Checkout verification token has expired")
    try:
        authoritative = PayPalClient(settings).get_subscription(payload.provider_subscription_id)
    except PayPalBillingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    custom_id = str(authoritative.get("custom_id") or "").strip()
    if custom_id != f"{subscription.tenant_id}:{payload.checkout_token}":
        raise HTTPException(status_code=403, detail="PayPal customer reference does not match this workspace")
    provider_plan_id = str(authoritative.get("plan_id") or "").strip()
    if provider_plan_id != str(metadata.get("pending_paypal_provider_plan_id") or ""):
        raise HTTPException(status_code=409, detail="PayPal plan does not match the protected checkout")
    provider_status = str(authoritative.get("status") or "UNKNOWN").upper()
    if provider_status not in {"APPROVAL_PENDING", "APPROVED", "ACTIVE"}:
        raise HTTPException(status_code=409, detail=f"Unexpected PayPal subscription status: {provider_status}")
    subscription.provider = "paypal_pending"
    subscription.provider_subscription_id = payload.provider_subscription_id.strip()
    metadata["pending_paypal_status"] = provider_status
    metadata["pending_paypal_approved_at"] = datetime.now(UTC).isoformat()
    subscription.subscription_metadata = metadata
    record_audit_event(
        db,
        tenant_id=subscription.tenant_id,
        actor_user_id=access.user.id,
        action="billing.paypal.browser_approval_received",
        resource_type="tenant_subscription",
        resource_id=subscription.id,
        metadata={
            "provider_subscription_id": subscription.provider_subscription_id,
            "provider_status": provider_status,
            "entitlements_changed_before_verified_payment": False,
        },
    )
    db.commit()
    return PayPalCheckoutStatusRead(
        provider_subscription_id=subscription.provider_subscription_id,
        subscription_status=subscription.status,
        entitlement_verified=subscription.entitlement_verified_at is not None,
        plan_code=str(metadata.get("pending_paypal_plan_code") or "") or None,
        message="Payment approval received. Paid access activates only after the verified PayPal payment webhook.",
    )


@router.get("/checkout/paypal/status", response_model=PayPalCheckoutStatusRead)
def paypal_checkout_status(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalCheckoutStatusRead:
    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == access.membership.tenant_id
        )
    )
    if subscription is None:
        raise HTTPException(status_code=404, detail="Workspace subscription record is missing")
    metadata = dict(subscription.subscription_metadata or {})
    verified = subscription.entitlement_verified_at is not None and subscription.status == "active"
    return PayPalCheckoutStatusRead(
        provider_subscription_id=subscription.provider_subscription_id or "",
        subscription_status=subscription.status,
        entitlement_verified=verified,
        plan_code=str(metadata.get("pending_paypal_plan_code") or "") or None,
        message=(
            "Subscription active and verified."
            if verified
            else "Waiting for the verified PayPal payment webhook."
        ),
    )


@router.post("/checkout/paypal", response_model=PayPalCheckoutRead, status_code=status.HTTP_201_CREATED)
def create_paypal_checkout(
    payload: PayPalCheckoutCreate,
    request: Request,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalCheckoutRead:
    settings = runtime_settings(db)
    if not settings.paypal_enabled:
        raise HTTPException(status_code=503, detail="PayPal checkout is disabled by configuration")
    if not settings.paypal_merchant_id:
        raise HTTPException(status_code=503, detail="PayPal merchant verification is not configured")

    ip = request_ip(request)
    device_id = request_device_id(request, payload.device_id)
    try:
        verify_turnstile(token=payload.turnstile_token, remote_ip=ip, settings=settings)
        velocity_results = [
            velocity_check(
                bucket="checkout-user-hour",
                identifier=access.user.id,
                limit=settings.astra_checkout_user_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
            velocity_check(
                bucket="checkout-ip-hour",
                identifier=ip,
                limit=settings.astra_checkout_ip_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
            velocity_check(
                bucket="checkout-device-hour",
                identifier=device_id or "missing",
                limit=settings.astra_checkout_device_limit_per_hour,
                window_seconds=3600,
                settings=settings,
            ),
        ]
    except CommercialSecurityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    blocked_velocity = next((item for item in velocity_results if not item.allowed), None)
    if blocked_velocity:
        record_risk_event(
            db,
            event_type="checkout_velocity_blocked",
            risk_score=85,
            reasons=["checkout_velocity_limit"],
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=ip,
            device_id=device_id,
            metadata={"retry_after_seconds": blocked_velocity.retry_after_seconds},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many checkout attempts. Please wait before trying again.",
            headers={"Retry-After": str(blocked_velocity.retry_after_seconds)},
        )

    risk = assess_checkout_risk(
        db,
        user=access.user,
        ip=ip,
        device_id=device_id,
        settings=settings,
    )
    if risk.action == "block":
        record_risk_event(
            db,
            event_type="checkout_blocked",
            risk_score=risk.score,
            reasons=risk.reasons,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=ip,
            device_id=device_id,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This checkout requires account verification or owner review before payment.",
        )

    plans = ensure_plan_catalog(db)
    plan = plans.get(payload.plan_code)
    if plan is None or plan.status != "active" or plan.code == "astra_free":
        raise HTTPException(status_code=404, detail="Paid subscription plan not found")
    if payload.billing_cycle == "annual" and not plan.paypal_annual_plan_id:
        raise HTTPException(status_code=409, detail="Annual billing is not enabled for this plan")
    provider_plan_id = paypal_plan_id(plan, payload.billing_cycle, settings)
    if not provider_plan_id:
        raise HTTPException(
            status_code=409,
            detail=f"PayPal {payload.billing_cycle} plan ID is not configured for {plan.name}",
        )

    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == access.membership.tenant_id
        )
    )
    if subscription is None:
        raise HTTPException(status_code=409, detail="Workspace subscription record is missing")

    base = settings.public_base_url.rstrip("/")
    workspace_slug = access.membership.tenant.slug
    return_url = f"{base}/app/{workspace_slug}/billing?paypal=approved"
    cancel_url = f"{base}/app/{workspace_slug}/billing?paypal=cancelled"
    client = PayPalClient(settings)
    try:
        if (
            subscription.provider == "paypal"
            and subscription.provider_subscription_id
            and subscription.status in {"active", "past_due", "suspended"}
        ):
            checkout = client.revise_subscription(
                subscription_id=subscription.provider_subscription_id,
                plan_id=provider_plan_id,
                return_url=return_url,
                cancel_url=cancel_url,
            )
            checkout_action = "revision_created"
        else:
            checkout = client.create_subscription(
                plan_id=provider_plan_id,
                custom_id=access.membership.tenant_id,
                return_url=return_url,
                cancel_url=cancel_url,
            )
            checkout_action = "created"
    except PayPalBillingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    metadata = dict(subscription.subscription_metadata or {})
    metadata.update(
        {
            "pending_paypal_plan_code": payload.plan_code,
            "pending_paypal_billing_cycle": payload.billing_cycle,
            "pending_paypal_status": checkout.status,
            "pending_paypal_checkout_action": checkout_action,
            "pending_paypal_risk_score": risk.score,
            "pending_paypal_risk_reasons": risk.reasons,
            "payment_entitlement_rule": "completed_verified_payment_only",
        }
    )
    # Existing active subscriptions keep current access while a plan revision awaits verified payment.
    if subscription.status not in {"active", "trialing"}:
        subscription.status = "pending"
        subscription.entitlement_verified_at = None
    subscription.provider = "paypal_pending" if checkout_action == "created" else "paypal"
    subscription.provider_subscription_id = checkout.subscription_id
    subscription.risk_status = "review_required" if risk.action == "review" else "normal"
    subscription.subscription_metadata = metadata
    if risk.action == "review":
        record_risk_event(
            db,
            event_type="checkout_manual_review",
            risk_score=risk.score,
            reasons=risk.reasons,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            email=access.user.email,
            ip=ip,
            device_id=device_id,
            metadata={"plan_code": payload.plan_code},
        )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action=f"billing.paypal.checkout_{checkout_action}",
        resource_type="tenant_subscription",
        resource_id=subscription.id,
        metadata={
            "plan_code": payload.plan_code,
            "billing_cycle": payload.billing_cycle,
            "provider_subscription_id": checkout.subscription_id,
            "provider_status": checkout.status,
            "risk_action": risk.action,
            "risk_score": risk.score,
            "entitlements_changed_before_verified_payment": False,
        },
    )
    db.commit()
    return PayPalCheckoutRead(
        provider_subscription_id=checkout.subscription_id,
        provider_status=checkout.status,
        plan_code=payload.plan_code,
        billing_cycle=payload.billing_cycle,
        approval_url=checkout.approval_url,
    )


@router.post("/subscription/paypal/cancel", response_model=PayPalSubscriptionActionRead)
def cancel_paypal_subscription(
    payload: PayPalSubscriptionCancel,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalSubscriptionActionRead:
    settings = runtime_settings(db)
    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.tenant_id == access.membership.tenant_id
        )
    )
    if subscription is None or not subscription.provider_subscription_id:
        raise HTTPException(status_code=404, detail="PayPal subscription not found")
    client = PayPalClient(settings)
    try:
        authoritative = client.get_subscription(subscription.provider_subscription_id)
        sync_subscription_billing_period(subscription, authoritative)
        if subscription.entitlement_verified_at is not None and subscription.current_period_end is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The paid-period end could not be verified. Cancellation was not submitted; owner review is required.",
            )
        client.cancel_subscription(
            subscription_id=subscription.provider_subscription_id,
            reason=payload.reason,
        )
    except PayPalBillingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    # Cancellation stops future renewal. It is not an automatic refund, and verified paid
    # access remains available through the stored current_period_end.
    subscription.cancel_at_period_end = True
    metadata = dict(subscription.subscription_metadata or {})
    metadata["cancellation_requested_at"] = datetime.now(UTC).isoformat()
    metadata["automatic_refund"] = False
    metadata["access_until"] = subscription.current_period_end.isoformat() if subscription.current_period_end else None
    subscription.subscription_metadata = metadata
    record_audit_event(
        db,
        tenant_id=subscription.tenant_id,
        actor_user_id=access.user.id,
        action="billing.paypal.cancellation_requested",
        resource_type="tenant_subscription",
        resource_id=subscription.id,
        metadata={
            "entitlements_changed_before_webhook": False,
            "automatic_refund": False,
            "access_until": subscription.current_period_end.isoformat() if subscription.current_period_end else None,
        },
    )
    db.commit()
    return PayPalSubscriptionActionRead(
        accepted=True,
        provider_subscription_id=subscription.provider_subscription_id,
        status="cancel_at_period_end",
        message="Renewal was cancelled. No automatic refund was issued; verified access continues through the paid period end.",
    )


@router.post("/admin/subscription", response_model=BillingSummary)
def update_subscription(
    payload: AdminSubscriptionUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> BillingSummary:
    _require_platform_admin(access)
    item = apply_admin_subscription_update(
        db,
        tenant_id=access.membership.tenant_id,
        plan_code=payload.plan_code,
        status=payload.status,
        billing_cycle=payload.billing_cycle,
        cancel_at_period_end=payload.cancel_at_period_end,
        note=payload.note,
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
            "cancel_at_period_end": payload.cancel_at_period_end,
            "provider": "manual",
        },
    )
    db.commit()
    return build_billing_summary(db, access.membership.tenant_id)


@router.get("/admin/tenants", response_model=list[PlatformTenantRead])
def list_platform_tenants(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> list[PlatformTenantRead]:
    _require_platform_admin(access)
    tenants = db.scalars(select(Tenant).order_by(Tenant.tenant_number)).all()
    rows: list[PlatformTenantRead] = []
    for tenant in tenants:
        sub_row = db.execute(
            select(TenantSubscription, SubscriptionPlan)
            .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
            .where(TenantSubscription.tenant_id == tenant.id)
        ).first()
        snapshot = get_entitlement_snapshot(db, tenant.id)
        owner_row = db.execute(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .join(Role, Role.id == Membership.role_id)
            .where(
                Membership.tenant_id == tenant.id,
                Membership.status == "active",
                Role.code == "owner",
            )
            .order_by(Membership.created_at)
        ).first()
        owner = owner_row[0] if owner_row else None
        subscription = sub_row[0] if sub_row else None
        plan = sub_row[1] if sub_row else None
        rows.append(
            PlatformTenantRead(
                id=tenant.id,
                tenant_number=tenant.tenant_number,
                slug=tenant.slug,
                name=tenant.name,
                tenant_status=tenant.status,
                owner_email=owner.email if owner else None,
                owner_name=owner.full_name if owner else None,
                plan_code=plan.code if plan else None,
                plan_name=plan.name if plan else None,
                subscription_status=subscription.status if subscription else "unconfigured",
                billing_cycle=subscription.billing_cycle if subscription else None,
                provider=subscription.provider if subscription else None,
                cancel_at_period_end=subscription.cancel_at_period_end if subscription else False,
                allowed_module_count=len(
                    [key for key in snapshot.allowed_modules if not key.endswith("_api")]
                ),
                quotas=serialize_quota(db, tenant.id),
                created_at=tenant.created_at,
            )
        )
    return rows


@router.post("/admin/tenants/{tenant_id}/subscription", response_model=PlatformTenantRead)
def update_tenant_subscription(
    tenant_id: str,
    payload: AdminSubscriptionUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PlatformTenantRead:
    _require_platform_admin(access)
    tenant = db.scalar(select(Tenant).where(Tenant.id == tenant_id))
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    item = apply_admin_subscription_update(
        db,
        tenant_id=tenant.id,
        plan_code=payload.plan_code,
        status=payload.status,
        billing_cycle=payload.billing_cycle,
        cancel_at_period_end=payload.cancel_at_period_end,
        note=payload.note,
    )
    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=access.user.id,
        action="billing.subscription.platform_admin_updated",
        resource_type="tenant_subscription",
        resource_id=item.id,
        metadata={
            "plan_code": payload.plan_code,
            "status": payload.status,
            "billing_cycle": payload.billing_cycle,
            "cancel_at_period_end": payload.cancel_at_period_end,
            "managed_from_workspace": access.membership.tenant.slug,
        },
    )
    db.commit()
    return next(row for row in list_platform_tenants(db, access) if row.id == tenant.id)


@router.get("/admin/events", response_model=list[SubscriptionEventRead])
def list_subscription_events(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[SubscriptionEventRead]:
    _require_platform_admin(access)
    items = db.scalars(
        select(SubscriptionEvent).order_by(SubscriptionEvent.created_at.desc()).limit(limit)
    ).all()
    return [serialize_event(item) for item in items]


@router.post("/admin/provider-events/simulate", response_model=SubscriptionEventRead)
def simulate_verified_provider_event(
    payload: AdminProviderEventRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> SubscriptionEventRead:
    _require_platform_admin(access)
    tenant = db.scalar(select(Tenant).where(Tenant.id == payload.tenant_id))
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    event, subscription = process_verified_subscription_event(
        db,
        provider="manual_simulation",
        provider_event_id=payload.provider_event_id,
        event_type=payload.event_type,
        payload=payload.payload,
        tenant_id=tenant.id,
        plan_code=payload.plan_code,
    )
    record_audit_event(
        db,
        tenant_id=tenant.id,
        actor_user_id=access.user.id,
        action="billing.provider_event.simulated",
        resource_type="subscription_event",
        resource_id=event.id,
        metadata={
            "event_type": payload.event_type,
            "processing_status": event.processing_status,
            "subscription_id": subscription.id if subscription else None,
            "external_provider_call": False,
        },
    )
    db.commit()
    return serialize_event(event)


@public_router.post("/paypal", response_model=PayPalWebhookAck)
async def paypal_webhook(request: Request, db: DbSession) -> PayPalWebhookAck:
    settings = runtime_settings(db)
    if not settings.paypal_enabled:
        raise HTTPException(
            status_code=503,
            detail="PayPal webhook processing is disabled by configuration",
        )
    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid PayPal webhook JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid PayPal webhook payload")
    normalized_headers = {key.lower(): value for key, value in request.headers.items()}
    try:
        verified = PayPalClient(settings).verify_webhook(
            headers=normalized_headers,
            event=payload,
        )
    except PayPalBillingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if not verified:
        raise HTTPException(
            status_code=400,
            detail="PayPal webhook signature verification failed",
        )

    provider_event_id = str(payload.get("id") or "").strip()
    provider_event_type = str(payload.get("event_type") or "").strip()
    if not provider_event_id or not provider_event_type:
        raise HTTPException(
            status_code=400,
            detail="PayPal webhook is missing event ID or event type",
        )

    if provider_event_type in PAYPAL_TRANSACTION_EVENTS:
        try:
            event, subscription, _transaction = handle_paypal_transaction_event(
                db,
                payload=payload,
                settings=settings,
            )
        except CommercialBillingError as exc:
            provider_subscription_id = resolve_paypal_subscription_id(db, payload)
            subscription = (
                db.scalar(
                    select(TenantSubscription).where(
                        TenantSubscription.provider_subscription_id == provider_subscription_id
                    )
                )
                if provider_subscription_id
                else None
            )
            event = db.scalar(
                select(SubscriptionEvent).where(
                    SubscriptionEvent.provider == "paypal",
                    SubscriptionEvent.provider_event_id == provider_event_id,
                )
            )
            if event is None:
                event = record_subscription_event(
                    db,
                    provider="paypal",
                    provider_event_id=provider_event_id,
                    event_type=f"paypal.{provider_event_type}",
                    payload=payload,
                    verified=True,
                    subscription=subscription,
                    occurred_at=parse_datetime(payload.get("create_time")),
                )
            event.processing_status = "risk_blocked"
            event.processed_at = datetime.now(UTC)
            if subscription is not None:
                subscription.status = "suspended"
                subscription.risk_status = "blocked"
                subscription.entitlement_verified_at = None
                record_risk_event(
                    db,
                    event_type="paypal_validation_failed",
                    risk_score=100,
                    reasons=[str(exc)[:240]],
                    tenant_id=subscription.tenant_id,
                    metadata={
                        "provider_event_id": provider_event_id,
                        "provider_event_type": provider_event_type,
                    },
                )
            db.commit()
            return PayPalWebhookAck(
                accepted=True,
                verification_status="SUCCESS",
                provider_event_id=provider_event_id,
                provider_event_type=provider_event_type,
                processing_status=event.processing_status,
            )
        if subscription is not None:
            record_audit_event(
                db,
                tenant_id=subscription.tenant_id,
                actor_user_id=None,
                action="billing.paypal.transaction_webhook_processed",
                resource_type="subscription_event",
                resource_id=event.id,
                metadata={
                    "provider_event_type": provider_event_type,
                    "processing_status": event.processing_status,
                    "signature_verified": True,
                    "authoritative_subscription_verified": True,
                },
            )
        db.commit()
        return PayPalWebhookAck(
            accepted=True,
            verification_status="SUCCESS",
            provider_event_id=provider_event_id,
            provider_event_type=provider_event_type,
            processing_status=event.processing_status,
        )

    internal_event_type = PAYPAL_EVENT_MAP.get(provider_event_type)
    if internal_event_type is None:
        event = record_subscription_event(
            db,
            provider="paypal",
            provider_event_id=provider_event_id,
            event_type=f"paypal.{provider_event_type}",
            payload=payload,
            verified=True,
            occurred_at=parse_datetime(payload.get("create_time")),
        )
        event.processing_status = "ignored_verified_event"
        event.processed_at = datetime.now(UTC)
        db.commit()
        return PayPalWebhookAck(
            accepted=True,
            verification_status="SUCCESS",
            provider_event_id=provider_event_id,
            provider_event_type=provider_event_type,
            processing_status=event.processing_status,
        )

    try:
        context = verify_paypal_context(db, payload=payload, settings=settings)
    except CommercialBillingError as exc:
        event = record_subscription_event(
            db,
            provider="paypal",
            provider_event_id=provider_event_id,
            event_type=f"paypal.{provider_event_type}",
            payload=payload,
            verified=True,
            occurred_at=parse_datetime(payload.get("create_time")),
        )
        event.processing_status = "unmatched_verified_event"
        event.processed_at = datetime.now(UTC)
        db.commit()
        return PayPalWebhookAck(
            accepted=True,
            verification_status="SUCCESS",
            provider_event_id=provider_event_id,
            provider_event_type=provider_event_type,
            processing_status=f"{event.processing_status}:{str(exc)[:80]}",
        )

    sync_subscription_billing_period(context.subscription, context.authoritative_subscription)
    event, subscription = process_verified_subscription_event(
        db,
        provider="paypal",
        provider_event_id=provider_event_id,
        event_type=internal_event_type,
        payload=payload,
        provider_subscription_id=context.provider_subscription_id,
        plan_code=context.plan.code,
        occurred_at=parse_datetime(payload.get("create_time")),
    )
    if subscription is not None:
        subscription.billing_cycle = context.billing_cycle
        metadata = dict(subscription.subscription_metadata or {})
        # Keep pending fields until a completed payment confirms entitlement activation.
        if internal_event_type in {
            "subscription.payment_failed",
            "subscription.suspended",
            "subscription.cancelled",
        }:
            metadata.pop("pending_paypal_status", None)
        subscription.subscription_metadata = metadata
        record_audit_event(
            db,
            tenant_id=subscription.tenant_id,
            actor_user_id=None,
            action="billing.paypal.lifecycle_webhook_processed",
            resource_type="subscription_event",
            resource_id=event.id,
            metadata={
                "provider_event_type": provider_event_type,
                "internal_event_type": internal_event_type,
                "processing_status": event.processing_status,
                "signature_verified": True,
                "authoritative_subscription_verified": True,
                "paid_entitlement_activated": internal_event_type == "subscription.payment_completed",
            },
        )
    db.commit()
    return PayPalWebhookAck(
        accepted=True,
        verification_status="SUCCESS",
        provider_event_id=provider_event_id,
        provider_event_type=provider_event_type,
        processing_status=event.processing_status,
    )
