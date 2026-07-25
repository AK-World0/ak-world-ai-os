from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

PlanCode = Literal["astra_free", "astra_pro", "astra_max", "astra_business_os", "starter", "growth", "professional", "business", "enterprise"]
SubscriptionStatus = Literal["pending", "trialing", "active", "past_due", "suspended", "cancelled"]
BillingCycle = Literal["manual", "monthly", "annual"]

class PlanRead(BaseModel):
    code: str
    name: str
    description: str
    status: str
    sort_order: int
    monthly_price_cents: int | None
    annual_price_cents: int | None
    limits: dict[str, int | None]
    allowed_modules: list[str]
    pricing_status: str

class SubscriptionRead(BaseModel):
    id: str
    tenant_id: str
    plan_code: str
    plan_name: str
    status: str
    billing_cycle: str
    provider: str
    provider_customer_id: str | None
    provider_subscription_id: str | None
    current_period_start: datetime | None
    current_period_end: datetime | None
    cancel_at_period_end: bool

class QuotaRead(BaseModel):
    limits: dict[str, int | None]
    usage: dict[str, int]
    remaining: dict[str, int | None]

class BillingSummary(BaseModel):
    subscription: SubscriptionRead | None
    plan: PlanRead | None
    allowed_modules: list[str]
    limits: dict[str, int | None]
    quotas: QuotaRead
    paypal_enabled: bool
    paypal_environment: str
    paypal_configured: bool
    live_checkout_available: bool
    lifecycle_event_ledger_ready: bool
    paypal_webhook_verification_ready: bool

class AdminSubscriptionUpdate(BaseModel):
    plan_code: PlanCode
    status: SubscriptionStatus = "active"
    billing_cycle: BillingCycle = "manual"
    cancel_at_period_end: bool = False
    note: str = Field(default="", max_length=500)

class PlatformTenantRead(BaseModel):
    id: str
    tenant_number: str
    slug: str
    name: str
    tenant_status: str
    owner_email: str | None
    owner_name: str | None
    plan_code: str | None
    plan_name: str | None
    subscription_status: str
    billing_cycle: str | None
    provider: str | None
    cancel_at_period_end: bool
    allowed_module_count: int
    quotas: QuotaRead
    created_at: datetime

class SubscriptionEventRead(BaseModel):
    id: str
    tenant_id: str | None
    subscription_id: str | None
    provider: str
    provider_event_id: str
    event_type: str
    processing_status: str
    payload_hash: str
    occurred_at: datetime | None
    processed_at: datetime | None
    created_at: datetime

class AdminProviderEventRequest(BaseModel):
    tenant_id: str = Field(min_length=36, max_length=36)
    provider_event_id: str = Field(min_length=3, max_length=180)
    event_type: Literal[
        "subscription.trial_started", "subscription.activated", "subscription.payment_failed",
        "subscription.suspended", "subscription.cancelled", "subscription.reactivated",
        "subscription.cancel_at_period_end",
    ]
    plan_code: PlanCode | None = None
    payload: dict[str, Any] = Field(default_factory=dict)

class PayPalReadiness(BaseModel):
    enabled: bool
    environment: str
    configured: bool
    live_checkout_available: bool
    lifecycle_event_ledger_ready: bool
    webhook_verification_ready: bool
    message: str

class PayPalCheckoutCreate(BaseModel):
    plan_code: PlanCode
    billing_cycle: Literal["monthly", "annual"] = "monthly"
    device_id: str = Field(min_length=16, max_length=200)
    turnstile_token: str = Field(default="", max_length=4096)


class PayPalCheckoutRead(BaseModel):
    provider_subscription_id: str
    provider_status: str
    plan_code: str
    billing_cycle: str
    approval_url: str


class PayPalSdkConfigRead(BaseModel):
    enabled: bool
    environment: Literal["sandbox", "live"]
    client_id: str
    currency: str
    merchant_label: str


class PayPalCheckoutPrepareRead(BaseModel):
    plan_code: PlanCode
    plan_name: str
    billing_cycle: Literal["monthly", "annual"]
    provider_plan_id: str
    checkout_token: str
    custom_id: str
    price_cents: int
    currency: str
    environment: Literal["sandbox", "live"]


class PayPalCheckoutApprove(BaseModel):
    provider_subscription_id: str = Field(min_length=3, max_length=180)
    checkout_token: str = Field(min_length=16, max_length=256)


class PayPalCheckoutStatusRead(BaseModel):
    provider_subscription_id: str
    subscription_status: str
    entitlement_verified: bool
    plan_code: str | None
    message: str


class PayPalWebhookAck(BaseModel):
    accepted: bool
    verification_status: str
    provider_event_id: str | None = None
    provider_event_type: str | None = None
    processing_status: str


class PayPalSubscriptionCancel(BaseModel):
    reason: str = Field(default="Customer requested cancellation", min_length=3, max_length=128)


class PayPalSubscriptionActionRead(BaseModel):
    accepted: bool
    provider_subscription_id: str
    status: str
    message: str


class RefundRequestCreate(BaseModel):
    payment_transaction_id: str | None = Field(default=None, min_length=36, max_length=36)
    reason: str = Field(min_length=10, max_length=1000)


class RefundRequestRead(BaseModel):
    id: str
    tenant_id: str
    tenant_name: str | None = None
    payment_transaction_id: str
    provider_transaction_id: str
    provider_subscription_id: str | None = None
    amount_cents: int
    currency: str
    paypal_environment: Literal["sandbox", "live"]
    reason: str
    status: str
    owner_note: str
    provider_refund_id: str | None = None
    provider_refund_state: str | None = None
    created_at: datetime
    resolved_at: datetime | None
