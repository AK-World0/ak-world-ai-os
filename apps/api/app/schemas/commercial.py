from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class CommercialMetricsRead(BaseModel):
    currency: str
    gross_revenue_cents: int
    paypal_fees_cents: int
    refunds_cents: int
    chargebacks_cents: int
    net_received_cents: int
    settled_to_ak_world_cents: int
    outstanding_from_merchant_cents: int
    provider_cost_cents: int
    gross_profit_cents: int
    gross_margin_bps: int
    transaction_count: int
    subscriptions: dict[str, int]
    open_risk_count: int


class CommercialReadinessRead(BaseModel):
    paypal_enabled: bool
    paypal_environment: str
    paypal_credentials_configured: bool
    paypal_merchant_id_configured: bool
    paypal_plan_count: int
    paypal_ready: bool
    google_auth_enabled: bool
    google_auth_configured: bool
    turnstile_enabled: bool
    turnstile_configured: bool
    password_registration_enabled: bool
    secret_storage_ready: bool = True
    webhook_verification_ready: bool
    payment_entitlement_policy: str = "verified_completed_payment_only"


class CommercialOverviewRead(BaseModel):
    metrics: CommercialMetricsRead
    readiness: CommercialReadinessRead


class PaymentTransactionRead(BaseModel):
    id: str
    tenant_id: str | None
    tenant_name: str | None = None
    subscription_id: str | None
    provider: str
    provider_transaction_id: str
    provider_subscription_id: str | None
    transaction_type: str
    status: str
    currency: str
    gross_amount_cents: int
    fee_amount_cents: int
    refund_amount_cents: int
    chargeback_amount_cents: int
    net_amount_cents: int
    risk_status: str
    settlement_status: str
    occurred_at: datetime | None
    created_at: datetime


class SettlementTransferCreate(BaseModel):
    amount_cents: int = Field(gt=0, le=1_000_000_000)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    transfer_reference: str = Field(min_length=3, max_length=220)
    transferred_at: datetime
    note: str = Field(default="", max_length=1000)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class SettlementTransferRead(BaseModel):
    id: str
    provider: str
    merchant_label: str
    currency: str
    amount_cents: int
    status: str
    transfer_reference: str
    note: str
    transferred_at: datetime
    created_at: datetime


class FraudRiskRead(BaseModel):
    id: str
    tenant_id: str | None
    user_id: str | None
    event_type: str
    risk_level: str
    risk_score: int
    status: str
    reasons: list[str]
    email_domain: str | None
    payment_transaction_id: str | None
    review_note: str
    reviewed_at: datetime | None
    created_at: datetime


class FraudRiskReview(BaseModel):
    status: Literal["approved", "confirmed", "dismissed", "resolved"]
    note: str = Field(min_length=3, max_length=1000)
    activate_subscription: bool = False


class SecretStateRead(BaseModel):
    scope: str
    key: str
    configured: bool
    fingerprint: str | None
    status: str
    last_test_status: str
    last_tested_at: datetime | None
    last_error: str
    rotation_count: int


class SecretUpsert(BaseModel):
    value: str = Field(min_length=3, max_length=8192)
    kind: Literal["api_key", "api_token", "client_id", "client_secret", "webhook_id", "account_id", "site_key", "merchant_id"] = "api_key"


class SecretTestRead(BaseModel):
    ok: bool
    scope: str
    message: str
    tested_at: datetime


class ProviderControlRead(BaseModel):
    provider_key: str
    display_name: str
    adapter_type: str
    status: str
    owner_enabled: bool
    configured: bool
    external_execution: bool
    model_key: str | None
    api_base_url: str | None
    context_window: int
    max_output_tokens: int
    input_cost_microusd_per_1k: int
    output_cost_microusd_per_1k: int
    last_test_status: str
    last_tested_at: datetime | None
    last_error: str
    health_state: str = "unknown"
    quota_state: str = "unknown"
    failure_kind: str = ""
    routing_ready: bool = False
    discovered_models: list[str] = Field(default_factory=list)
    discovered_models_at: datetime | None = None
    model_discovery_status: str = "untested"
    model_discovery_error: str = ""
    model_discovery_source: str = ""
    usage_count_30d: int
    cost_microusd_30d: int


class ProviderControlUpdate(BaseModel):
    enabled: bool
    model_key: str = Field(min_length=1, max_length=180)
    api_base_url: str = Field(min_length=8, max_length=500)
    context_window: int = Field(ge=0, le=2_000_000)
    max_output_tokens: int = Field(ge=64, le=100_000)
    input_cost_microusd_per_1k: int = Field(ge=0, le=100_000_000)
    output_cost_microusd_per_1k: int = Field(ge=0, le=100_000_000)


class RoutingControlRead(BaseModel):
    free_provider_order: list[str]
    paid_primary_provider: str


class RoutingControlUpdate(BaseModel):
    free_provider_order: list[str] = Field(min_length=1, max_length=8)
    paid_primary_provider: str = Field(min_length=2, max_length=80)


class CommercialRuntimeRead(BaseModel):
    paypal_enabled: bool
    paypal_environment: Literal["sandbox", "live"]
    paypal_merchant_label: str
    paypal_merchant_id_configured: bool
    paypal_settlement_currency: str
    google_auth_enabled: bool
    turnstile_enabled: bool
    password_registration_enabled: bool
    require_google_identity_for_free: bool
    require_google_identity_for_payment: bool


class CommercialRuntimeUpdate(BaseModel):
    paypal_enabled: bool
    paypal_environment: Literal["sandbox", "live"]
    paypal_merchant_label: str = Field(min_length=2, max_length=180)
    paypal_settlement_currency: str = Field(min_length=3, max_length=3)
    google_auth_enabled: bool
    turnstile_enabled: bool
    password_registration_enabled: bool = False
    require_google_identity_for_free: bool = True
    require_google_identity_for_payment: bool = True


class PlanControlRead(BaseModel):
    code: str
    name: str
    description: str
    monthly_price_cents: int | None
    annual_price_cents: int | None
    ai_credits_monthly: int | None
    user_limit: int | None
    agent_limit: int | None
    integration_limit: int | None
    storage_mb: int | None
    is_public: bool
    status: str
    paypal_environment: Literal["sandbox", "live"]
    paypal_product_configured: bool
    paypal_monthly_plan_configured: bool
    paypal_annual_plan_configured: bool
    target_all_in_cost_cents: int
    target_ai_cost_cents: int
    target_margin_bps: int


class PlanControlUpdate(BaseModel):
    monthly_price_cents: int = Field(ge=0, le=100_000_000)
    annual_price_cents: int | None = Field(default=None, ge=0, le=1_000_000_000)
    ai_credits_monthly: int | None = Field(default=None, ge=0, le=100_000_000)
    user_limit: int | None = Field(default=None, ge=1, le=100_000)
    agent_limit: int | None = Field(default=None, ge=0, le=100_000)
    integration_limit: int | None = Field(default=None, ge=0, le=100_000)
    storage_mb: int | None = Field(default=None, ge=0, le=10_000_000)
    is_public: bool
    status: Literal["active", "disabled"] = "active"
    target_all_in_cost_cents: int = Field(ge=0, le=100_000_000)
    target_ai_cost_cents: int = Field(ge=0, le=100_000_000)
    target_margin_bps: int = Field(ge=0, le=10_000)


class PayPalPlanIdsUpdate(BaseModel):
    product_id: str = Field(default="", max_length=180)
    monthly_plan_id: str = Field(default="", max_length=180)
    annual_plan_id: str = Field(default="", max_length=180)


class PayPalBootstrapRead(BaseModel):
    ok: bool
    environment: Literal["sandbox", "live"]
    webhook_id: str
    webhook_url: str
    configured_events: int
    product_count: int
    monthly_plan_count: int
    message: str


class OperationalIssueRead(BaseModel):
    category: str
    severity: Literal["info", "warning", "danger"]
    title: str
    detail: str


class CommercialSystemHealthRead(BaseModel):
    status: Literal["healthy", "attention"]
    database: str
    paypal: str
    google_auth: str
    turnstile: str
    providers_total: int
    providers_ready: int
    providers_failed: int
    failed_webhook_events: int
    issues: list[OperationalIssueRead]


class ProviderTestRead(BaseModel):
    ok: bool
    provider_key: str
    model_key: str | None
    response_preview: str
    latency_ms: int
    tested_at: datetime


class ProviderModelDiscoveryRead(BaseModel):
    ok: bool
    provider_key: str
    models: list[str]
    source: str
    message: str
    discovered_at: datetime


class CommercialAuditEntry(BaseModel):
    action: str
    resource_type: str
    resource_id: str | None
    created_at: datetime
    metadata: dict[str, Any]


class RefundRequestReview(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(min_length=3, max_length=1000)


class OwnerAccountRead(BaseModel):
    email: str
    full_name: str
    is_active: bool
    is_platform_admin: bool
    owner_membership_active: bool
    internal_workspace_plan: str | None
    astra_workspace_slug: str | None
    astra_plan_code: str | None
    subscription_purchase_required: bool
    access_status: str


class LiveAcceptanceRead(BaseModel):
    unlocked: bool
    provider_transaction_id: str | None = None
    provider_subscription_id: str | None = None
    verified_at: datetime | None = None
    message: str
