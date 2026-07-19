from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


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


class BillingSummary(BaseModel):
    subscription: SubscriptionRead | None
    plan: PlanRead | None
    allowed_modules: list[str]
    limits: dict[str, int | None]
    paypal_enabled: bool
    paypal_environment: str
    paypal_configured: bool
    live_checkout_available: bool


class AdminSubscriptionUpdate(BaseModel):
    plan_code: Literal["starter", "growth", "professional", "business", "enterprise"]
    status: Literal["trialing", "active", "past_due", "suspended", "cancelled"] = "active"
    billing_cycle: Literal["manual", "monthly", "annual"] = "manual"


class PayPalReadiness(BaseModel):
    enabled: bool
    environment: str
    configured: bool
    live_checkout_available: bool
    message: str
