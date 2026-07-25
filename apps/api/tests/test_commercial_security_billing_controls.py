from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import PaymentTransaction, SubscriptionPlan, Tenant, TenantSubscription
from app.services.commercial_billing import resolve_paypal_subscription_id
from app.services.commercial_security import google_account_allowed, is_disposable_email
from app.services.entitlements import ensure_plan_catalog, get_entitlement_snapshot


def test_disposable_email_and_google_identity_policy() -> None:
    assert is_disposable_email("person@yopmail.com") is True
    assert is_disposable_email("person@gmail.com") is False
    assert google_account_allowed(email="person@gmail.com", hosted_domain=None, policy="gmail_only") is True
    assert google_account_allowed(
        email="owner@example.com",
        hosted_domain="example.com",
        policy="gmail_or_workspace",
    ) is True
    assert google_account_allowed(
        email="owner@example.com",
        hosted_domain=None,
        policy="gmail_or_workspace",
    ) is False


def test_owner_locked_plan_values_survive_catalog_refresh() -> None:
    with SessionLocal() as db:
        plans = ensure_plan_catalog(db)
        plan = plans["astra_pro"]
        plan.monthly_price_cents = 2300
        plan.ai_credits_monthly = 6100
        plan.plan_metadata = {
            **dict(plan.plan_metadata or {}),
            "owner_pricing_locked": True,
            "target_all_in_cost_cents": 575,
        }
        db.flush()

        refreshed = ensure_plan_catalog(db)["astra_pro"]
        assert refreshed.monthly_price_cents == 2300
        assert refreshed.ai_credits_monthly == 6100
        assert refreshed.plan_metadata["target_all_in_cost_cents"] == 575


def test_paypal_entitlements_require_verified_completed_payment() -> None:
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        assert tenant is not None
        plans = ensure_plan_catalog(db)
        subscription = db.scalar(
            select(TenantSubscription).where(TenantSubscription.tenant_id == tenant.id)
        )
        assert subscription is not None
        subscription.plan_id = plans["astra_business_os"].id
        subscription.provider = "paypal"
        subscription.status = "active"
        subscription.risk_status = "normal"
        subscription.entitlement_verified_at = None
        db.flush()

        unverified = get_entitlement_snapshot(db, tenant.id)
        assert "ai_workspace" not in unverified.allowed_modules
        assert unverified.allowed_modules == {"home", "billing", "governance"}

        subscription.entitlement_verified_at = datetime.now(UTC)
        verified = get_entitlement_snapshot(db, tenant.id)
        assert "ai_workspace" in verified.allowed_modules
        assert "finance" in verified.allowed_modules


def test_dispute_resolves_subscription_from_original_sale_transaction() -> None:
    with SessionLocal() as db:
        transaction = PaymentTransaction(
            provider="paypal",
            provider_transaction_id="SALE-ORIGINAL-001",
            provider_subscription_id="I-SUBSCRIPTION-001",
            transaction_type="payment",
            status="completed",
            currency="USD",
            gross_amount_cents=1900,
            fee_amount_cents=100,
            net_amount_cents=1800,
            risk_status="normal",
            settlement_status="unsettled",
            transaction_metadata={},
        )
        db.add(transaction)
        db.flush()

        payload = {
            "event_type": "CUSTOMER.DISPUTE.CREATED",
            "resource": {
                "id": "PP-D-DISPUTE-001",
                "disputed_transactions": [
                    {"seller_transaction_id": "SALE-ORIGINAL-001"}
                ],
            },
        }
        assert resolve_paypal_subscription_id(db, payload) == "I-SUBSCRIPTION-001"


def test_billing_webhook_exception_uses_dispute_aware_subscription_resolution() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    route = (repo_root / "apps/api/app/api/routes/billing.py").read_text(encoding="utf-8")
    assert "resolve_paypal_subscription_id(db, payload)" in route


def test_cancel_at_period_end_expires_only_after_verified_paid_term() -> None:
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        assert tenant is not None
        plans = ensure_plan_catalog(db)
        subscription = db.scalar(
            select(TenantSubscription).where(TenantSubscription.tenant_id == tenant.id)
        )
        assert subscription is not None
        subscription.plan_id = plans["astra_business_os"].id
        subscription.provider = "paypal"
        subscription.status = "active"
        subscription.risk_status = "normal"
        subscription.entitlement_verified_at = datetime.now(UTC)
        subscription.cancel_at_period_end = True
        subscription.current_period_end = datetime.now(UTC) + timedelta(days=7)
        db.flush()

        active = get_entitlement_snapshot(db, tenant.id)
        assert "ai_workspace" in active.allowed_modules

        subscription.current_period_end = datetime.now(UTC) - timedelta(seconds=1)
        db.flush()
        expired = get_entitlement_snapshot(db, tenant.id)
        assert expired.allowed_modules == {"home", "billing", "governance"}
