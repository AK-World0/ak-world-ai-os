from __future__ import annotations

from datetime import UTC, datetime, timedelta
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    AIModelCatalog,
    AIProvider,
    AIUsageLedger,
    FraudRiskEvent,
    PaymentTransaction,
    SettlementTransfer,
    SubscriptionEvent,
    SubscriptionPlan,
    Tenant,
    TenantSubscription,
)
from app.schemas.commercial import (
    CommercialOverviewRead,
    CommercialReadinessRead,
    CommercialRuntimeRead,
    CommercialRuntimeUpdate,
    FraudRiskRead,
    FraudRiskReview,
    CommercialSystemHealthRead,
    OperationalIssueRead,
    PayPalBootstrapRead,
    PayPalPlanIdsUpdate,
    PaymentTransactionRead,
    PlanControlRead,
    PlanControlUpdate,
    ProviderControlRead,
    ProviderControlUpdate,
    ProviderTestRead,
    RoutingControlRead,
    RoutingControlUpdate,
    SecretStateRead,
    SecretTestRead,
    SecretUpsert,
    SettlementTransferCreate,
    SettlementTransferRead,
)
from app.services.ai_gateway import configured_adapters, ensure_ai_catalog
from app.services.audit import record_audit_event
from app.services.commercial_billing import commercial_metrics
from app.services.entitlements import ensure_plan_catalog
from app.services.paypal_billing import (
    PAYPAL_REQUIRED_WEBHOOK_EVENTS,
    PayPalBillingError,
    PayPalClient,
    paypal_checkout_ready,
    paypal_plan_field,
    paypal_plan_id,
    paypal_product_field,
    paypal_product_id,
)
from app.services.platform_secrets import (
    SECRET_FIELD_MAP,
    list_secret_states,
    mark_secret_test,
    paypal_plan_setting_key,
    paypal_secret_scope,
    runtime_settings,
    setting_value,
    upsert_platform_secret,
    upsert_setting,
)

router = APIRouter(prefix="/workspaces/{workspace}/commercial-admin", tags=["commercial-admin"])

ALLOWED_SECRET_KEYS = frozenset(SECRET_FIELD_MAP)
DASHBOARD_SECRET_KEYS = frozenset(
    key for key in SECRET_FIELD_MAP if key[0] != "paypal"
)
ASTRA_COMMERCIAL_PLANS = {"astra_free", "astra_pro", "astra_max", "astra_business_os"}
PAYPAL_PLAN_CODES = ("astra_pro", "astra_max", "astra_business_os")
# Required PayPal event set includes CUSTOMER.DISPUTE.CREATED and PAYMENT.SALE.REVERSED.


def _require_platform_admin(access: WorkspaceAccess) -> None:
    if not access.user.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AK World platform administrator access required",
        )


def _audit(
    db: DbSession,
    access: WorkspaceAccess,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None,
    metadata: dict[str, object] | None = None,
) -> None:
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata=metadata or {},
    )


def _readiness(db: DbSession) -> CommercialReadinessRead:
    settings = runtime_settings(db)
    plans = ensure_plan_catalog(db)
    paypal_credentials = bool(
        settings.paypal_client_id
        and settings.paypal_client_secret
        and settings.paypal_webhook_id
    )
    payable = [plans[code] for code in ("astra_pro", "astra_max", "astra_business_os") if code in plans]
    configured_plan_count = sum(
        bool(paypal_plan_id(plan, "monthly", settings)) for plan in payable
    )
    merchant_ready = bool(settings.paypal_merchant_id)
    paypal_ready = bool(
        paypal_checkout_ready(settings, payable)
        and merchant_ready
        and configured_plan_count == len(payable)
    )
    return CommercialReadinessRead(
        paypal_enabled=settings.paypal_enabled,
        paypal_environment=settings.paypal_environment,
        paypal_credentials_configured=paypal_credentials,
        paypal_merchant_id_configured=merchant_ready,
        paypal_plan_count=configured_plan_count,
        paypal_ready=paypal_ready,
        google_auth_enabled=settings.astra_google_auth_enabled,
        google_auth_configured=bool(
            settings.astra_google_client_id and settings.astra_google_client_secret
        ),
        turnstile_enabled=settings.astra_turnstile_enabled,
        turnstile_configured=bool(
            settings.astra_turnstile_site_key and settings.astra_turnstile_secret_key
        ),
        password_registration_enabled=settings.astra_password_registration_enabled,
        webhook_verification_ready=bool(
            settings.paypal_enabled and paypal_credentials and merchant_ready
        ),
    )


def _plan_read(item: SubscriptionPlan, settings: object) -> PlanControlRead:
    metadata = dict(item.plan_metadata or {})
    return PlanControlRead(
        code=item.code,
        name=item.name,
        description=item.description,
        monthly_price_cents=item.monthly_price_cents,
        annual_price_cents=item.annual_price_cents,
        ai_credits_monthly=item.ai_credits_monthly,
        user_limit=item.user_limit,
        agent_limit=item.agent_limit,
        integration_limit=item.integration_limit,
        storage_mb=item.storage_mb,
        is_public=item.is_public,
        status=item.status,
        paypal_environment=getattr(settings, "paypal_environment"),
        paypal_product_configured=bool(paypal_product_id(item, settings)),
        paypal_monthly_plan_configured=bool(paypal_plan_id(item, "monthly", settings)),
        paypal_annual_plan_configured=bool(paypal_plan_id(item, "annual", settings)),
        target_all_in_cost_cents=int(metadata.get("target_all_in_cost_cents") or 0),
        target_ai_cost_cents=int(metadata.get("target_ai_cost_cents") or 0),
        target_margin_bps=int(metadata.get("target_margin_bps") or 0),
    )


def _paypal_setting_fields(plan: SubscriptionPlan) -> tuple[str, str, str]:
    return (
        paypal_product_field(plan.code),
        paypal_plan_field(plan.code, "monthly"),
        paypal_plan_field(plan.code, "annual"),
    )


def _sync_selected_paypal_plan_ids(db: DbSession, environment: str) -> None:
    settings = runtime_settings(db, paypal_environment=environment)
    for plan in db.scalars(
        select(SubscriptionPlan).where(SubscriptionPlan.code.in_(PAYPAL_PLAN_CODES))
    ).all():
        plan.paypal_product_id = paypal_product_id(plan, settings)
        plan.paypal_monthly_plan_id = paypal_plan_id(plan, "monthly", settings)
        plan.paypal_annual_plan_id = paypal_plan_id(plan, "annual", settings)
    db.flush()



def _paypal_monthly_plan_matches(
    row: dict[str, object],
    *,
    product_id: str,
    price_cents: int,
    currency: str,
) -> bool:
    if str(row.get("product_id") or "").strip() != product_id:
        return False
    if str(row.get("status") or "").upper() != "ACTIVE":
        return False
    for cycle in row.get("billing_cycles") or []:
        if not isinstance(cycle, dict) or str(cycle.get("tenure_type") or "").upper() != "REGULAR":
            continue
        frequency = cycle.get("frequency")
        pricing = cycle.get("pricing_scheme")
        if not isinstance(frequency, dict) or not isinstance(pricing, dict):
            continue
        fixed = pricing.get("fixed_price")
        if not isinstance(fixed, dict):
            continue
        if str(frequency.get("interval_unit") or "").upper() != "MONTH":
            continue
        if int(frequency.get("interval_count") or 0) != 1:
            continue
        try:
            observed_cents = int(round(float(str(fixed.get("value") or "0")) * 100))
        except ValueError:
            return False
        return (
            observed_cents == price_cents
            and str(fixed.get("currency_code") or "").upper() == currency.upper()
        )
    return False


def _transaction_read(item: PaymentTransaction, tenant_name: str | None) -> PaymentTransactionRead:
    return PaymentTransactionRead(
        id=item.id,
        tenant_id=item.tenant_id,
        tenant_name=tenant_name,
        subscription_id=item.subscription_id,
        provider=item.provider,
        provider_transaction_id=item.provider_transaction_id,
        provider_subscription_id=item.provider_subscription_id,
        transaction_type=item.transaction_type,
        status=item.status,
        currency=item.currency,
        gross_amount_cents=item.gross_amount_cents,
        fee_amount_cents=item.fee_amount_cents,
        refund_amount_cents=item.refund_amount_cents,
        chargeback_amount_cents=item.chargeback_amount_cents,
        net_amount_cents=item.net_amount_cents,
        risk_status=item.risk_status,
        settlement_status=item.settlement_status,
        occurred_at=item.occurred_at,
        created_at=item.created_at,
    )


def _risk_read(item: FraudRiskEvent) -> FraudRiskRead:
    return FraudRiskRead(
        id=item.id,
        tenant_id=item.tenant_id,
        user_id=item.user_id,
        event_type=item.event_type,
        risk_level=item.risk_level,
        risk_score=item.risk_score,
        status=item.status,
        reasons=list(item.reasons or []),
        email_domain=item.email_domain,
        payment_transaction_id=item.payment_transaction_id,
        review_note=item.review_note,
        reviewed_at=item.reviewed_at,
        created_at=item.created_at,
    )


@router.get("/overview", response_model=CommercialOverviewRead)
def overview(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> CommercialOverviewRead:
    _require_platform_admin(access)
    settings = runtime_settings(db)
    return CommercialOverviewRead(
        metrics=commercial_metrics(db, currency=settings.paypal_settlement_currency),
        readiness=_readiness(db),
    )


@router.get("/runtime", response_model=CommercialRuntimeRead)
def get_runtime(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> CommercialRuntimeRead:
    _require_platform_admin(access)
    settings = runtime_settings(db)
    return CommercialRuntimeRead(
        paypal_enabled=settings.paypal_enabled,
        paypal_environment=settings.paypal_environment,
        paypal_merchant_label=settings.paypal_merchant_label,
        paypal_merchant_id_configured=bool(settings.paypal_merchant_id),
        paypal_settlement_currency=settings.paypal_settlement_currency,
        google_auth_enabled=settings.astra_google_auth_enabled,
        turnstile_enabled=settings.astra_turnstile_enabled,
        password_registration_enabled=settings.astra_password_registration_enabled,
        require_google_identity_for_free=settings.astra_require_google_identity_for_free,
        require_google_identity_for_payment=settings.astra_payment_require_google_identity,
    )


@router.put("/runtime", response_model=CommercialRuntimeRead)
def update_runtime(
    payload: CommercialRuntimeUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> CommercialRuntimeRead:
    _require_platform_admin(access)
    current = runtime_settings(db)
    target = runtime_settings(db, paypal_environment=payload.paypal_environment)
    if payload.paypal_enabled:
        required = [
            target.paypal_client_id,
            target.paypal_client_secret,
            target.paypal_webhook_id,
            target.paypal_merchant_id,
        ]
        if not all(required):
            raise HTTPException(
                status_code=409,
                detail="Configure PayPal credentials, webhook ID and merchant ID before enabling billing",
            )
        paid_plans = db.scalars(
            select(SubscriptionPlan).where(
                SubscriptionPlan.code.in_([
                    "astra_pro",
                    "astra_max",
                    "astra_business_os",
                ])
            )
        ).all()
        missing_plan_codes = sorted(
            plan.code
            for plan in paid_plans
            if not paypal_plan_id(plan, "monthly", target)
        )
        if len(paid_plans) != 3 or missing_plan_codes:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Configure monthly PayPal plan IDs for Pro, Max and Business OS "
                    "before enabling billing"
                ),
            )
        if not payload.google_auth_enabled or not payload.turnstile_enabled:
            raise HTTPException(
                status_code=409,
                detail="Google identity verification and Turnstile must be enabled before PayPal billing",
            )
        if payload.password_registration_enabled:
            raise HTTPException(
                status_code=409,
                detail="Password registration must remain disabled while protected Free signup is enforced",
            )
        if not payload.require_google_identity_for_payment:
            raise HTTPException(
                status_code=409,
                detail="Verified Google identity is required before PayPal billing can be enabled",
            )
    if payload.google_auth_enabled and not (
        current.astra_google_client_id and current.astra_google_client_secret
    ):
        raise HTTPException(status_code=409, detail="Configure Google OAuth credentials before enabling Google sign-in")
    if payload.turnstile_enabled and not (
        current.astra_turnstile_site_key and current.astra_turnstile_secret_key
    ):
        raise HTTPException(status_code=409, detail="Configure Turnstile site and secret keys before enabling Turnstile")
    value = {
        "paypal_enabled": payload.paypal_enabled,
        "paypal_environment": payload.paypal_environment,
        "paypal_merchant_label": payload.paypal_merchant_label.strip(),
        "paypal_settlement_currency": payload.paypal_settlement_currency.upper(),
        "paypal_require_exact_amount": True,
        "paypal_require_merchant_match": True,
        "astra_google_auth_enabled": payload.google_auth_enabled,
        "astra_turnstile_enabled": payload.turnstile_enabled,
        "astra_password_registration_enabled": payload.password_registration_enabled,
        "astra_require_google_identity_for_free": payload.require_google_identity_for_free,
        "astra_payment_require_google_identity": payload.require_google_identity_for_payment,
    }
    upsert_setting(db, key="commercial.runtime", value=value, actor_user_id=access.user.id)
    _sync_selected_paypal_plan_ids(db, payload.paypal_environment)
    _audit(
        db,
        access,
        action="commercial.runtime.updated",
        resource_type="platform_setting",
        resource_id="commercial.runtime",
        metadata={**value, "secrets_changed": False},
    )
    db.commit()
    return get_runtime(db, access)


@router.get("/plans", response_model=list[PlanControlRead])
def list_plans(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> list[PlanControlRead]:
    _require_platform_admin(access)
    ensure_plan_catalog(db)
    items = db.scalars(
        select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order, SubscriptionPlan.code)
    ).all()
    settings = runtime_settings(db)
    return [_plan_read(item, settings) for item in items]


@router.put("/plans/{plan_code}", response_model=PlanControlRead)
def update_plan(
    plan_code: str,
    payload: PlanControlUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PlanControlRead:
    _require_platform_admin(access)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    if payload.monthly_price_cents > 0 and payload.monthly_price_cents < payload.target_all_in_cost_cents * 4:
        raise HTTPException(
            status_code=422,
            detail="Monthly price must be at least four times the approved all-in cost to preserve the 3:1 profit target",
        )
    if payload.target_ai_cost_cents > payload.target_all_in_cost_cents:
        raise HTTPException(status_code=422, detail="AI cost reserve cannot exceed the all-in cost ceiling")
    plan.monthly_price_cents = payload.monthly_price_cents
    plan.annual_price_cents = payload.annual_price_cents
    plan.ai_credits_monthly = payload.ai_credits_monthly
    plan.user_limit = payload.user_limit
    plan.agent_limit = payload.agent_limit
    plan.integration_limit = payload.integration_limit
    plan.storage_mb = payload.storage_mb
    plan.is_public = payload.is_public
    plan.status = payload.status
    plan.plan_metadata = {
        **dict(plan.plan_metadata or {}),
        "pricing_status": "launch_ready" if payload.monthly_price_cents >= 0 else "configure_before_launch",
        "target_all_in_cost_cents": payload.target_all_in_cost_cents,
        "target_ai_cost_cents": payload.target_ai_cost_cents,
        "target_margin_bps": payload.target_margin_bps,
        "owner_pricing_locked": True,
    }
    _audit(
        db,
        access,
        action="commercial.plan.updated",
        resource_type="subscription_plan",
        resource_id=plan.id,
        metadata={
            "plan_code": plan.code,
            "monthly_price_cents": plan.monthly_price_cents,
            "target_all_in_cost_cents": payload.target_all_in_cost_cents,
            "target_margin_bps": payload.target_margin_bps,
        },
    )
    db.commit()
    db.refresh(plan)
    return _plan_read(plan, runtime_settings(db))


@router.put("/plans/{plan_code}/paypal", response_model=PlanControlRead)
def update_paypal_plan_ids(
    plan_code: str,
    payload: PayPalPlanIdsUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PlanControlRead:
    _require_platform_admin(access)
    plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))
    if plan is None:
        raise HTTPException(status_code=404, detail="Plan not found")
    environment = runtime_settings(db).paypal_environment
    product_field, monthly_field, annual_field = _paypal_setting_fields(plan)
    current = setting_value(db, paypal_plan_setting_key(environment))
    current[product_field] = payload.product_id.strip()
    current[monthly_field] = payload.monthly_plan_id.strip()
    current[annual_field] = payload.annual_plan_id.strip()
    upsert_setting(
        db,
        key=paypal_plan_setting_key(environment),
        value=current,
        actor_user_id=access.user.id,
    )
    plan.paypal_product_id = payload.product_id.strip() or None
    plan.paypal_monthly_plan_id = payload.monthly_plan_id.strip() or None
    plan.paypal_annual_plan_id = payload.annual_plan_id.strip() or None
    _audit(
        db,
        access,
        action="commercial.paypal_plan.updated",
        resource_type="subscription_plan",
        resource_id=plan.id,
        metadata={
            "plan_code": plan.code,
            "monthly_configured": bool(plan.paypal_monthly_plan_id),
            "annual_configured": bool(plan.paypal_annual_plan_id),
            "raw_plan_ids_in_audit": False,
        },
    )
    db.commit()
    return _plan_read(plan, runtime_settings(db))



@router.post("/paypal/{environment}/bootstrap", response_model=PayPalBootstrapRead)
def bootstrap_paypal_environment(
    environment: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> PayPalBootstrapRead:
    """Create/reuse the selected environment's webhook, products and monthly plans.

    This is owner-only and never enables Live billing automatically. Credentials remain
    environment-isolated and paid entitlements still require a verified completed-payment
    webhook with exact merchant, product, plan, amount and currency matching.
    """
    _require_platform_admin(access)
    if environment not in {"sandbox", "live"}:
        raise HTTPException(status_code=422, detail="PayPal environment must be sandbox or live")

    base = runtime_settings(db, paypal_environment=environment)
    required = {
        "client ID": base.paypal_client_id,
        "client secret": base.paypal_client_secret,
        "merchant ID": base.paypal_merchant_id,
    }
    missing = [label for label, value in required.items() if not str(value or "").strip()]
    if missing:
        raise HTTPException(
            status_code=409,
            detail=f"Configure PayPal {environment} " + ", ".join(missing) + " before setup",
        )

    test_settings = base.model_copy(update={"paypal_enabled": True, "paypal_environment": environment})
    client = PayPalClient(test_settings)
    expected_webhook_url = (
        f"{test_settings.public_base_url.rstrip('/')}{test_settings.api_v1_prefix}"
        "/billing/webhooks/paypal"
    )
    try:
        client.test_connection()
        webhook = client.ensure_webhook(url=expected_webhook_url)
    except PayPalBillingError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    webhook_id = str(webhook.get("id") or "").strip()
    if not webhook_id:
        raise HTTPException(status_code=502, detail="PayPal did not return a webhook listener ID")

    upsert_platform_secret(
        db,
        scope=paypal_secret_scope(environment),
        key="webhook_id",
        value=webhook_id,
        kind="webhook_id",
        actor_user_id=access.user.id,
    )

    plans = ensure_plan_catalog(db)
    plan_settings = setting_value(db, paypal_plan_setting_key(environment))
    products = client.list_products()
    product_count = 0
    monthly_plan_count = 0

    for code in PAYPAL_PLAN_CODES:
        plan = plans.get(code)
        if plan is None or plan.monthly_price_cents is None or plan.monthly_price_cents <= 0:
            raise HTTPException(status_code=409, detail=f"Launch pricing is missing for {code}")

        product_field, monthly_field, _annual_field = _paypal_setting_fields(plan)
        configured_product_id = str(plan_settings.get(product_field) or "").strip()
        product = next(
            (row for row in products if str(row.get("id") or "") == configured_product_id),
            None,
        )
        if product is None:
            product = next(
                (row for row in products if str(row.get("name") or "").strip() == plan.name),
                None,
            )
        if product is None:
            try:
                product = client.create_product(
                    name=plan.name,
                    description=f"{plan.name} monthly subscription for Astra AI and AK World Business OS.",
                    request_id=f"astra-{environment}-{code}-product-{uuid.uuid4()}",
                )
            except PayPalBillingError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            products.append(product)
        product_id = str(product.get("id") or "").strip()
        if not product_id:
            raise HTTPException(status_code=502, detail=f"PayPal product ID missing for {plan.name}")
        product_count += 1

        configured_plan_id = str(plan_settings.get(monthly_field) or "").strip()
        authoritative_plan: dict[str, object] | None = None
        if configured_plan_id:
            try:
                authoritative_plan = client.get_plan(configured_plan_id)
            except PayPalBillingError:
                authoritative_plan = None
        if authoritative_plan is not None and not _paypal_monthly_plan_matches(
            authoritative_plan,
            product_id=product_id,
            price_cents=plan.monthly_price_cents,
            currency=test_settings.paypal_settlement_currency,
        ):
            authoritative_plan = None

        if authoritative_plan is None:
            candidates = client.list_plans(product_id=product_id)
            authoritative_plan = next(
                (
                    row
                    for row in candidates
                    if str(row.get("name") or "").strip() == f"{plan.name} Monthly"
                    and _paypal_monthly_plan_matches(
                        row,
                        product_id=product_id,
                        price_cents=plan.monthly_price_cents,
                        currency=test_settings.paypal_settlement_currency,
                    )
                ),
                None,
            )
        if authoritative_plan is None:
            try:
                authoritative_plan = client.create_monthly_plan(
                    product_id=product_id,
                    name=f"{plan.name} Monthly",
                    description=f"Monthly {plan.name} subscription.",
                    price_cents=plan.monthly_price_cents,
                    currency=test_settings.paypal_settlement_currency,
                    request_id=f"astra-{environment}-{code}-monthly-{uuid.uuid4()}",
                )
            except PayPalBillingError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc

        plan_id = str(authoritative_plan.get("id") or "").strip()
        if not plan_id:
            raise HTTPException(status_code=502, detail=f"PayPal monthly plan ID missing for {plan.name}")
        plan_settings[product_field] = product_id
        plan_settings[monthly_field] = plan_id
        monthly_plan_count += 1

    upsert_setting(
        db,
        key=paypal_plan_setting_key(environment),
        value=plan_settings,
        actor_user_id=access.user.id,
    )
    active_environment = runtime_settings(db).paypal_environment
    if active_environment == environment:
        _sync_selected_paypal_plan_ids(db, environment)

    for key in ("client_id", "client_secret", "webhook_id"):
        mark_secret_test(db, scope=paypal_secret_scope(environment), key=key, ok=True)
    mark_secret_test(
        db,
        scope=paypal_secret_scope(environment),
        key="merchant_id",
        ok=False,
        error="Awaiting authoritative completed-payment merchant match",
    )
    _audit(
        db,
        access,
        action="commercial.paypal_environment.bootstrapped",
        resource_type="paypal_environment",
        resource_id=environment,
        metadata={
            "environment": environment,
            "webhook_configured": True,
            "product_count": product_count,
            "monthly_plan_count": monthly_plan_count,
            "raw_credentials_or_ids_in_audit": False,
            "live_billing_auto_enabled": False,
        },
    )
    db.commit()
    return PayPalBootstrapRead(
        ok=True,
        environment=environment,
        webhook_id=webhook_id[-8:].rjust(len(webhook_id), "•"),
        webhook_url=expected_webhook_url,
        configured_events=len(PAYPAL_REQUIRED_WEBHOOK_EVENTS),
        product_count=product_count,
        monthly_plan_count=monthly_plan_count,
        message=(
            f"PayPal {environment} is configured. Live billing was not enabled automatically; "
            "switch environments only after controlled acceptance testing."
        ),
    )


@router.get("/health", response_model=CommercialSystemHealthRead)
def commercial_system_health(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> CommercialSystemHealthRead:
    _require_platform_admin(access)
    readiness = _readiness(db)
    provider_rows = providers(db, access)
    failed_webhooks = int(
        db.scalar(
            select(func.count())
            .select_from(SubscriptionEvent)
            .where(
                SubscriptionEvent.provider == "paypal",
                SubscriptionEvent.processing_status.in_(["failed", "rejected"]),
            )
        )
        or 0
    )
    provider_failed = sum(row.last_test_status == "failed" for row in provider_rows)
    provider_ready = sum(
        row.configured and row.last_test_status != "failed" for row in provider_rows
    )
    issues: list[OperationalIssueRead] = []
    if not readiness.paypal_ready:
        issues.append(OperationalIssueRead(
            category="billing", severity="warning", title="PayPal needs attention",
            detail="Open Plans & Billing, select the environment, verify credentials, then run PayPal Setup & Repair.",
        ))
    if not readiness.google_auth_enabled or not readiness.google_auth_configured:
        issues.append(OperationalIssueRead(
            category="identity", severity="danger", title="Google Sign-In is not fully ready",
            detail="Free signup and payment identity protection require configured and enabled Google OAuth.",
        ))
    if not readiness.turnstile_enabled or not readiness.turnstile_configured:
        issues.append(OperationalIssueRead(
            category="security", severity="danger", title="Turnstile is not fully ready",
            detail="Bot, duplicate-signup and checkout protection require configured and enabled Turnstile.",
        ))
    if readiness.password_registration_enabled:
        issues.append(OperationalIssueRead(
            category="security", severity="danger", title="Password registration is enabled",
            detail="Protected public signup requires Google identity; disable password registration.",
        ))
    if provider_failed:
        issues.append(OperationalIssueRead(
            category="providers", severity="warning", title=f"{provider_failed} provider test(s) failed",
            detail="Open AI Providers to review the last error, replace credentials or disable/archive the provider.",
        ))
    if failed_webhooks:
        issues.append(OperationalIssueRead(
            category="billing", severity="danger", title=f"{failed_webhooks} PayPal webhook event(s) failed",
            detail="Review the lifecycle and fraud ledgers before retrying or approving any customer access.",
        ))
    return CommercialSystemHealthRead(
        status="healthy" if not any(item.severity == "danger" for item in issues) else "attention",
        database="connected",
        paypal="ready" if readiness.paypal_ready else "attention",
        google_auth="ready" if readiness.google_auth_enabled and readiness.google_auth_configured else "attention",
        turnstile="ready" if readiness.turnstile_enabled and readiness.turnstile_configured else "attention",
        providers_total=len(provider_rows),
        providers_ready=provider_ready,
        providers_failed=provider_failed,
        failed_webhook_events=failed_webhooks,
        issues=issues,
    )


@router.get("/secrets", response_model=list[SecretStateRead])
def secrets(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> list[SecretStateRead]:
    _require_platform_admin(access)
    states = {(item.scope, item.key): item for item in list_secret_states(db)}
    result: list[SecretStateRead] = []
    for scope, key in sorted(DASHBOARD_SECRET_KEYS):
        item = states.get((scope, key))
        if item is None:
            result.append(
                SecretStateRead(
                    scope=scope,
                    key=key,
                    configured=False,
                    fingerprint=None,
                    status="missing",
                    last_test_status="untested",
                    last_tested_at=None,
                    last_error="",
                    rotation_count=0,
                )
            )
        else:
            result.append(SecretStateRead(**item.model_dump()))
    return result


@router.put("/secrets/{scope}/{key}", response_model=SecretStateRead)
def save_secret(
    scope: str,
    key: str,
    payload: SecretUpsert,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> SecretStateRead:
    _require_platform_admin(access)
    if (scope, key) not in ALLOWED_SECRET_KEYS:
        raise HTTPException(status_code=404, detail="Unsupported platform secret")
    item = upsert_platform_secret(
        db,
        scope=scope,
        key=key,
        value=payload.value,
        kind=payload.kind,
        actor_user_id=access.user.id,
    )
    _audit(
        db,
        access,
        action="commercial.secret.rotated",
        resource_type="platform_secret",
        resource_id=item.id,
        metadata={
            "scope": scope,
            "key": key,
            "fingerprint_suffix": item.secret_fingerprint[-12:],
            "plaintext_in_audit": False,
        },
    )
    db.commit()
    return SecretStateRead(
        scope=scope,
        key=key,
        configured=True,
        fingerprint=item.secret_fingerprint[-12:],
        status=item.status,
        last_test_status=item.last_test_status,
        last_tested_at=item.last_tested_at,
        last_error=item.last_error,
        rotation_count=item.rotation_count,
    )


@router.post("/secrets/{scope}/test", response_model=SecretTestRead)
def test_secret_scope(
    scope: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> SecretTestRead:
    _require_platform_admin(access)
    tested_at = datetime.now(UTC)
    ok = False
    message = ""
    try:
        if scope in {"paypal", "paypal:sandbox", "paypal:live"}:
            environment = "live" if scope == "paypal:live" else "sandbox"
            settings = runtime_settings(db, paypal_environment=environment)
            client = PayPalClient(settings)
            result = client.test_connection()
            webhook = client.get_webhook(settings.paypal_webhook_id)
            expected_url = (
                f"{settings.public_base_url.rstrip('/')}{settings.api_v1_prefix}"
                "/billing/webhooks/paypal"
            )
            observed_url = str(webhook.get("url") or "").rstrip("/")
            configured_events = {
                str(item.get("name") or "").strip()
                for item in webhook.get("event_types") or []
                if isinstance(item, dict)
            }
            required_events = PAYPAL_REQUIRED_WEBHOOK_EVENTS
            missing_events = sorted(required_events - configured_events)
            ok = bool(result.get("ok")) and observed_url == expected_url and not missing_events
            if not ok:
                details: list[str] = []
                if observed_url != expected_url:
                    details.append("webhook URL mismatch")
                if missing_events:
                    details.append(f"missing {len(missing_events)} required webhook event types")
                raise ValueError("PayPal OAuth works, but " + "; ".join(details))
            message = (
                f"PayPal {result.get('environment')} OAuth and authoritative webhook "
                "configuration are ready"
            )
            test_scope = paypal_secret_scope(environment)
            for key in ("client_id", "client_secret", "webhook_id"):
                mark_secret_test(db, scope=test_scope, key=key, ok=True)
            # Merchant matching is verified against a real completed Sandbox/Live payment,
            # not inferred from an OAuth token or a configured string.
            mark_secret_test(
                db,
                scope=test_scope,
                key="merchant_id",
                ok=False,
                error="Awaiting authoritative completed-payment merchant match",
            )
        elif scope.startswith("ai:"):
            provider_key = {
                "ai:openai": "openai-adapter",
                "ai:anthropic": "anthropic-adapter",
                "ai:google": "google-ai-adapter",
                "ai:groq": "groq-adapter",
                "ai:cloudflare": "cloudflare-adapter",
                "ai:openrouter": "openrouter-adapter",
            }.get(scope)
            if not provider_key:
                raise ValueError("Unsupported AI provider scope")
            provider = db.scalar(select(AIProvider).where(AIProvider.provider_key == provider_key))
            if provider is None:
                raise ValueError("Provider catalog entry is missing")
            adapters = configured_adapters(db)
            adapter = adapters.get(provider.adapter_type)
            if adapter is None:
                raise ValueError("Provider is disabled or credentials/model are incomplete")
            result = adapter.execute(
                input_text="Reply exactly READY.",
                instruction="Return only the requested readiness word.",
                max_output_tokens=64,
            )
            ok = bool(result.text.strip())
            message = f"{provider.display_name} responded successfully"
            metadata = dict(provider.provider_metadata or {})
            metadata.update({
                "last_test_status": "passed" if ok else "failed",
                "last_tested_at": tested_at.isoformat(),
                "last_error": "",
            })
            provider.provider_metadata = metadata
            key_name = "api_token" if scope == "ai:cloudflare" else "api_key"
            mark_secret_test(db, scope=scope, key=key_name, ok=ok)
        elif scope == "google_auth":
            settings = runtime_settings(db)
            ok = bool(settings.astra_google_client_id and settings.astra_google_client_secret)
            message = "Google OAuth credentials are configured; full verification occurs through the OAuth callback"
            for key in ("client_id", "client_secret"):
                mark_secret_test(db, scope=scope, key=key, ok=ok)
        elif scope == "turnstile":
            settings = runtime_settings(db)
            ok = bool(settings.astra_turnstile_site_key and settings.astra_turnstile_secret_key)
            message = "Turnstile keys are configured; challenge tokens are verified server-side during signup and checkout"
            for key in ("site_key", "secret_key"):
                mark_secret_test(db, scope=scope, key=key, ok=ok)
        else:
            raise ValueError("Unsupported secret scope")
    except (PayPalBillingError, ValueError, RuntimeError) as exc:
        message = str(exc)
        if scope in {"paypal", "paypal:sandbox", "paypal:live"}:
            environment = "live" if scope == "paypal:live" else "sandbox"
            test_scope = paypal_secret_scope(environment)
            for key in ("client_id", "client_secret", "webhook_id"):
                mark_secret_test(db, scope=test_scope, key=key, ok=False, error=message)
            mark_secret_test(
                db,
                scope=test_scope,
                key="merchant_id",
                ok=False,
                error="Awaiting authoritative completed-payment merchant match",
            )
    _audit(
        db,
        access,
        action="commercial.secret_scope.tested",
        resource_type="platform_secret_scope",
        resource_id=scope,
        metadata={"ok": ok, "message": message[:300], "network_test": scope.startswith("paypal") or scope.startswith("ai:")},
    )
    db.commit()
    return SecretTestRead(ok=ok, scope=scope, message=message, tested_at=tested_at)


@router.get("/providers", response_model=list[ProviderControlRead])
def providers(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> list[ProviderControlRead]:
    _require_platform_admin(access)
    ensure_ai_catalog(db, access.membership.tenant)
    since = datetime.now(UTC) - timedelta(days=30)
    result: list[ProviderControlRead] = []
    for provider in db.scalars(select(AIProvider).order_by(AIProvider.display_name)).all():
        model = db.scalar(
            select(AIModelCatalog)
            .where(AIModelCatalog.provider_id == provider.id)
            .order_by(AIModelCatalog.updated_at.desc())
        )
        usage_count, cost = db.execute(
            select(func.count(AIUsageLedger.id), func.coalesce(func.sum(AIUsageLedger.cost_microusd), 0)).where(
                AIUsageLedger.provider_id == provider.id,
                AIUsageLedger.occurred_at >= since,
            )
        ).one()
        metadata = dict(provider.provider_metadata or {})
        result.append(
            ProviderControlRead(
                provider_key=provider.provider_key,
                display_name=provider.display_name,
                adapter_type=provider.adapter_type,
                status=provider.status,
                owner_enabled=bool(metadata.get("owner_enabled", provider.status == "active")),
                configured=bool(metadata.get("configured", not provider.external_execution)),
                external_execution=provider.external_execution,
                model_key=model.model_key if model else None,
                api_base_url=str(metadata.get("api_base_url") or "") or None,
                context_window=model.context_window if model else 0,
                max_output_tokens=model.max_output_tokens if model else 0,
                input_cost_microusd_per_1k=model.input_cost_microusd_per_1k if model else 0,
                output_cost_microusd_per_1k=model.output_cost_microusd_per_1k if model else 0,
                last_test_status=str(metadata.get("last_test_status") or "untested"),
                last_tested_at=(datetime.fromisoformat(str(metadata["last_tested_at"])) if metadata.get("last_tested_at") else None),
                last_error=str(metadata.get("last_error") or ""),
                usage_count_30d=int(usage_count or 0),
                cost_microusd_30d=int(cost or 0),
            )
        )
    return result


@router.put("/providers/{provider_key}", response_model=ProviderControlRead)
def update_provider(
    provider_key: str,
    payload: ProviderControlUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> ProviderControlRead:
    _require_platform_admin(access)
    provider = db.scalar(select(AIProvider).where(AIProvider.provider_key == provider_key))
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    metadata = dict(provider.provider_metadata or {})
    if payload.enabled and provider.external_execution and not bool(metadata.get("configured")):
        raise HTTPException(status_code=409, detail="Configure the provider credentials before enabling it")
    metadata.update({
        "owner_enabled": payload.enabled,
        "api_base_url": payload.api_base_url.strip(),
        "owner_updated_at": datetime.now(UTC).isoformat(),
    })
    provider.provider_metadata = metadata
    provider.status = "active" if payload.enabled and (bool(metadata.get("configured")) or not provider.external_execution) else "disabled"
    model = db.scalar(
        select(AIModelCatalog)
        .where(AIModelCatalog.provider_id == provider.id)
        .order_by(AIModelCatalog.updated_at.desc())
    )
    if model is None:
        model = AIModelCatalog(
            provider_id=provider.id,
            model_key=payload.model_key.strip(),
            display_name=payload.model_key.strip(),
            capability_class="premium_text" if provider.external_execution else "safe_text",
        )
        db.add(model)
    model.model_key = payload.model_key.strip()
    model.display_name = payload.model_key.strip()
    model.status = provider.status
    model.context_window = payload.context_window
    model.max_output_tokens = payload.max_output_tokens
    model.input_cost_microusd_per_1k = payload.input_cost_microusd_per_1k
    model.output_cost_microusd_per_1k = payload.output_cost_microusd_per_1k
    _audit(
        db,
        access,
        action="commercial.provider.updated",
        resource_type="ai_provider",
        resource_id=provider.id,
        metadata={
            "provider_key": provider.provider_key,
            "enabled": payload.enabled,
            "model_key": model.model_key,
            "input_cost_microusd_per_1k": model.input_cost_microusd_per_1k,
            "output_cost_microusd_per_1k": model.output_cost_microusd_per_1k,
            "secret_changed": False,
        },
    )
    db.commit()
    return next(item for item in providers(db, access) if item.provider_key == provider_key)


@router.post("/providers/{provider_key}/test", response_model=ProviderTestRead)
def test_provider(
    provider_key: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> ProviderTestRead:
    _require_platform_admin(access)
    provider = db.scalar(select(AIProvider).where(AIProvider.provider_key == provider_key))
    if provider is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    model = db.scalar(
        select(AIModelCatalog)
        .where(AIModelCatalog.provider_id == provider.id)
        .order_by(AIModelCatalog.updated_at.desc())
    )
    started = datetime.now(UTC)
    try:
        adapter = configured_adapters(db).get(provider.adapter_type)
        if adapter is None:
            raise RuntimeError("Provider is disabled or not fully configured")
        result = adapter.execute(
            input_text="Reply exactly PROVIDER READY.",
            instruction="Return only the requested readiness phrase.",
            max_output_tokens=64,
        )
        ok = bool(result.text.strip())
        preview = result.text.strip()[:160]
        latency_ms = result.latency_ms
        error = ""
    except Exception as exc:
        ok = False
        preview = ""
        latency_ms = max(0, int((datetime.now(UTC) - started).total_seconds() * 1000))
        error = str(exc)[:1000]
    metadata = dict(provider.provider_metadata or {})
    metadata.update({
        "last_test_status": "passed" if ok else "failed",
        "last_tested_at": datetime.now(UTC).isoformat(),
        "last_error": error,
    })
    provider.provider_metadata = metadata
    _audit(
        db,
        access,
        action="commercial.provider.tested",
        resource_type="ai_provider",
        resource_id=provider.id,
        metadata={"provider_key": provider_key, "ok": ok, "latency_ms": latency_ms},
    )
    db.commit()
    return ProviderTestRead(
        ok=ok,
        provider_key=provider_key,
        model_key=model.model_key if model else None,
        response_preview=preview if ok else error,
        latency_ms=latency_ms,
        tested_at=datetime.now(UTC),
    )


@router.get("/routing", response_model=RoutingControlRead)
def routing(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> RoutingControlRead:
    _require_platform_admin(access)
    settings = runtime_settings(db)
    return RoutingControlRead(
        free_provider_order=settings.astra_free_provider_order,
        paid_primary_provider=settings.ai_primary_text_provider,
    )


@router.put("/routing", response_model=RoutingControlRead)
def update_routing(
    payload: RoutingControlUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> RoutingControlRead:
    _require_platform_admin(access)
    allowed = {"groq", "google", "cloudflare", "openrouter", "openai_free", "openai", "anthropic", "internal"}
    order = list(dict.fromkeys(value.strip() for value in payload.free_provider_order if value.strip()))
    if any(value not in allowed for value in order) or payload.paid_primary_provider not in allowed:
        raise HTTPException(status_code=422, detail="Routing contains an unsupported provider key")
    if order != ["groq", "google", "cloudflare", "openrouter", "openai_free"]:
        raise HTTPException(status_code=422, detail="Free routing must preserve the approved commercial provider order")
    upsert_setting(
        db,
        key="ai.routing",
        value={"free_provider_order": order, "paid_primary_provider": payload.paid_primary_provider},
        actor_user_id=access.user.id,
    )
    _audit(
        db,
        access,
        action="commercial.routing.updated",
        resource_type="platform_setting",
        resource_id="ai.routing",
        metadata={"free_provider_order": order, "paid_primary_provider": payload.paid_primary_provider},
    )
    db.commit()
    return routing(db, access)


@router.get("/transactions", response_model=list[PaymentTransactionRead])
def transactions(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[PaymentTransactionRead]:
    _require_platform_admin(access)
    rows = db.execute(
        select(PaymentTransaction, Tenant)
        .outerjoin(Tenant, Tenant.id == PaymentTransaction.tenant_id)
        .order_by(PaymentTransaction.created_at.desc())
        .limit(limit)
    ).all()
    return [_transaction_read(item, tenant.name if tenant else None) for item, tenant in rows]


@router.get("/settlements", response_model=list[SettlementTransferRead])
def settlements(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> list[SettlementTransferRead]:
    _require_platform_admin(access)
    return [
        SettlementTransferRead.model_validate(item, from_attributes=True)
        for item in db.scalars(select(SettlementTransfer).order_by(SettlementTransfer.transferred_at.desc())).all()
    ]


@router.post("/settlements", response_model=SettlementTransferRead, status_code=status.HTTP_201_CREATED)
def create_settlement(
    payload: SettlementTransferCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> SettlementTransferRead:
    _require_platform_admin(access)
    settings = runtime_settings(db)
    item = SettlementTransfer(
        provider="paypal",
        merchant_label=settings.paypal_merchant_label,
        currency=payload.currency,
        amount_cents=payload.amount_cents,
        status="confirmed",
        transfer_reference=payload.transfer_reference.strip(),
        note=payload.note.strip(),
        transferred_at=payload.transferred_at,
        created_by_user_id=access.user.id,
    )
    db.add(item)
    _audit(
        db,
        access,
        action="commercial.settlement.recorded",
        resource_type="settlement_transfer",
        resource_id=item.id,
        metadata={"currency": item.currency, "amount_cents": item.amount_cents, "provider": item.provider},
    )
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Settlement reference already exists or is invalid") from exc
    db.refresh(item)
    return SettlementTransferRead.model_validate(item, from_attributes=True)


@router.get("/risks", response_model=list[FraudRiskRead])
def risks(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[FraudRiskRead]:
    _require_platform_admin(access)
    return [
        _risk_read(item)
        for item in db.scalars(
            select(FraudRiskEvent).order_by(FraudRiskEvent.created_at.desc()).limit(limit)
        ).all()
    ]


@router.post("/risks/{risk_id}/review", response_model=FraudRiskRead)
def review_risk(
    risk_id: str,
    payload: FraudRiskReview,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("billing.manage"))],
) -> FraudRiskRead:
    _require_platform_admin(access)
    item = db.get(FraudRiskEvent, risk_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Risk event not found")
    item.status = payload.status
    item.reviewed_by_user_id = access.user.id
    item.reviewed_at = datetime.now(UTC)
    item.review_note = payload.note.strip()
    if payload.activate_subscription:
        if payload.status != "approved" or not item.payment_transaction_id:
            raise HTTPException(status_code=422, detail="Only an approved completed-payment review can activate a subscription")
        transaction = db.get(PaymentTransaction, item.payment_transaction_id)
        if transaction is None or transaction.transaction_type != "payment" or transaction.status != "completed":
            raise HTTPException(status_code=422, detail="A verified completed payment is required")
        subscription = db.get(TenantSubscription, transaction.subscription_id) if transaction.subscription_id else None
        if subscription is None:
            raise HTTPException(status_code=404, detail="Subscription not found for this payment")
        adverse_count = int(
            db.scalar(
                select(func.count())
                .select_from(PaymentTransaction)
                .where(
                    PaymentTransaction.subscription_id == subscription.id,
                    PaymentTransaction.transaction_type.in_(["refund", "reversal", "dispute"]),
                    PaymentTransaction.status == "completed",
                )
            )
            or 0
        )
        if adverse_count:
            raise HTTPException(
                status_code=409,
                detail="This subscription has refund, reversal or dispute evidence and cannot be manually reactivated",
            )
        subscription.status = "active"
        subscription.risk_status = "normal"
        subscription.entitlement_verified_at = datetime.now(UTC)
        transaction.risk_status = "approved"
    _audit(
        db,
        access,
        action="commercial.risk.reviewed",
        resource_type="fraud_risk_event",
        resource_id=item.id,
        metadata={"status": payload.status, "activate_subscription": payload.activate_subscription},
    )
    db.commit()
    db.refresh(item)
    return _risk_read(item)
