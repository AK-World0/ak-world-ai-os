from __future__ import annotations

from pathlib import Path


def test_owner_control_center_contains_required_commercial_surfaces() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    page = (
        repo_root
        / "apps/web/app/(workspace)/app/[workspace]/platform-admin/page.tsx"
    ).read_text(encoding="utf-8")
    for required in (
        "Owner Control Center",
        "Outstanding from friend",
        "Encrypted credential vault",
        "Fraud & Risk Center",
        "Provider routing",
        "Merchant settlement ledger",
        "PayPal plan mapping",
        "Gross profit",
    ):
        assert required in page
    assert "/commercial-admin" in page
    assert "`${commercialBase}/overview`" in page
    assert "`${commercialBase}/providers`" in page
    assert "`${commercialBase}/secrets`" in page
    assert "`${commercialBase}/settlements`" in page
    assert "`${commercialBase}/risks?limit=100`" in page


def test_public_astra_checkout_uses_server_verified_paypal_boundary() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    chat = (repo_root / "apps/web/components/astra/astra-chat.tsx").read_text(
        encoding="utf-8"
    )
    route = (
        repo_root / "apps/web/app/api/astra/google/start/route.ts"
    ).read_text(encoding="utf-8")
    assert "startPayPalCheckout" in chat
    assert "/billing/checkout/paypal" in chat
    assert "turnstile_token" in chat
    assert "X-Astra-Device-ID" in chat
    assert "verified Google" in chat
    assert "Password registration is disabled" in chat
    assert "Pricing before launch" not in chat
    assert "Paid Astra pricing remains disabled" not in chat
    assert "hasTrustedMutationOrigin" in route
    assert "turnstile_token" in route
    assert "device_id" in route


def test_commercial_runtime_defaults_fail_closed() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    env_example = (repo_root / ".env.staging.example").read_text(encoding="utf-8")
    compose = (repo_root / "infra/docker-compose.staging.yml").read_text(
        encoding="utf-8"
    )
    for required in (
        "PAYPAL_ENABLED=false",
        "ASTRA_TURNSTILE_ENABLED=false",
        "ASTRA_PASSWORD_REGISTRATION_ENABLED=false",
        "ASTRA_REQUIRE_GOOGLE_IDENTITY_FOR_FREE=true",
        "ASTRA_PAYMENT_REQUIRE_GOOGLE_IDENTITY=true",
        "PAYPAL_REQUIRE_EXACT_AMOUNT=true",
        "PAYPAL_REQUIRE_MERCHANT_MATCH=true",
    ):
        assert required in env_example
    assert "PAYPAL_MERCHANT_ID" in compose
    assert "ASTRA_TURNSTILE_SECRET_KEY" in compose


def test_paypal_runtime_activation_requires_all_security_gates() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    route = (
        repo_root / "apps/api/app/api/routes/commercial_admin.py"
    ).read_text(encoding="utf-8")
    for required in (
        "Configure monthly PayPal plan IDs for Pro, Max and Business OS",
        "Google identity verification and Turnstile must be enabled",
        "Password registration must remain disabled",
        "Verified Google identity is required",
        "Awaiting authoritative completed-payment merchant match",
    ):
        assert required in route


def test_paypal_webhook_test_checks_url_and_required_events() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    route = (
        repo_root / "apps/api/app/api/routes/commercial_admin.py"
    ).read_text(encoding="utf-8")
    client = (
        repo_root / "apps/api/app/services/paypal_billing.py"
    ).read_text(encoding="utf-8")
    assert "def get_webhook" in client
    assert "/v1/notifications/webhooks/{cleaned}" in client
    assert "/billing/webhooks/paypal" in route
    assert "CUSTOMER.DISPUTE.CREATED" in route
    assert "PAYMENT.SALE.REVERSED" in route


def test_manual_risk_approval_cannot_bypass_refund_or_dispute_evidence() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    route = (
        repo_root / "apps/api/app/api/routes/commercial_admin.py"
    ).read_text(encoding="utf-8")
    assert "refund, reversal or dispute evidence" in route
    assert 'PaymentTransaction.transaction_type.in_(["refund", "reversal", "dispute"])' in route
