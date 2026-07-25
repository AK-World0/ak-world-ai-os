from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import (
    AIUsageLedger,
    FraudRiskEvent,
    PaymentTransaction,
    SettlementTransfer,
    SubscriptionEvent,
    SubscriptionPlan,
    TenantSubscription,
)
from app.services.commercial_security import record_risk_event, secure_hash
from app.services.entitlements import ensure_plan_catalog
from app.services.paypal_billing import (
    PayPalBillingError,
    PayPalClient,
    paypal_plan_id,
    paypal_product_id,
)
from app.services.platform_secrets import runtime_settings
from app.services.subscription_lifecycle import process_verified_subscription_event, record_subscription_event


class CommercialBillingError(RuntimeError):
    pass


@dataclass(frozen=True)
class VerifiedPayPalContext:
    subscription: TenantSubscription
    plan: SubscriptionPlan
    authoritative_subscription: dict[str, Any]
    provider_subscription_id: str
    provider_plan_id: str
    tenant_id: str
    billing_cycle: str


@dataclass(frozen=True)
class MoneyEvidence:
    currency: str
    gross_cents: int
    fee_cents: int
    net_cents: int


PAYPAL_COMPLETED_EVENTS = {"PAYMENT.SALE.COMPLETED"}
PAYPAL_REFUND_EVENTS = {"PAYMENT.SALE.REFUNDED"}
PAYPAL_REVERSAL_EVENTS = {"PAYMENT.SALE.REVERSED"}
PAYPAL_DISPUTE_EVENTS = {
    "CUSTOMER.DISPUTE.CREATED",
    "CUSTOMER.DISPUTE.UPDATED",
    "CUSTOMER.DISPUTE.RESOLVED",
}


def utc_now() -> datetime:
    return datetime.now(UTC)


def parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def amount_to_cents(value: Any) -> int:
    try:
        amount = Decimal(str(value or "0").strip())
    except (InvalidOperation, ValueError):
        return 0
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paypal_resource(payload: dict[str, Any]) -> dict[str, Any]:
    resource = payload.get("resource")
    return resource if isinstance(resource, dict) else {}


def paypal_provider_subscription_id(payload: dict[str, Any]) -> str | None:
    resource = paypal_resource(payload)
    candidates: list[Any] = [
        resource.get("billing_agreement_id"),
        resource.get("subscription_id"),
        resource.get("id") if str(payload.get("event_type") or "").startswith("BILLING.SUBSCRIPTION.") else None,
    ]
    supplementary = resource.get("supplementary_data")
    if isinstance(supplementary, dict):
        related = supplementary.get("related_ids")
        if isinstance(related, dict):
            candidates.extend([related.get("subscription_id"), related.get("billing_agreement_id")])
    for candidate in candidates:
        cleaned = str(candidate or "").strip()
        if cleaned:
            return cleaned
    return None


def resolve_paypal_subscription_id(db: Session, payload: dict[str, Any]) -> str | None:
    direct = paypal_provider_subscription_id(payload)
    if direct:
        return direct

    resource = paypal_resource(payload)
    transaction_ids: list[str] = []
    for key in ("disputed_transactions", "dispute_transactions"):
        rows = resource.get(key)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            for field in ("seller_transaction_id", "buyer_transaction_id"):
                cleaned = str(row.get(field) or "").strip()
                if cleaned:
                    transaction_ids.append(cleaned)

    disputed = resource.get("disputed_transaction")
    if isinstance(disputed, dict):
        for field in ("seller_transaction_id", "buyer_transaction_id"):
            cleaned = str(disputed.get(field) or "").strip()
            if cleaned:
                transaction_ids.append(cleaned)

    for transaction_id in dict.fromkeys(transaction_ids):
        prior = db.scalar(
            select(PaymentTransaction).where(
                PaymentTransaction.provider == "paypal",
                PaymentTransaction.provider_transaction_id == transaction_id,
            )
        )
        if prior and prior.provider_subscription_id:
            return prior.provider_subscription_id
    return None


def sync_subscription_billing_period(
    subscription: TenantSubscription,
    authoritative_subscription: dict[str, Any],
) -> None:
    """Persist PayPal's authoritative paid-period boundaries when available."""
    billing_info = authoritative_subscription.get("billing_info")
    if not isinstance(billing_info, dict):
        return
    last_payment = billing_info.get("last_payment")
    period_start = parse_datetime(last_payment.get("time")) if isinstance(last_payment, dict) else None
    period_end = parse_datetime(billing_info.get("next_billing_time"))
    if period_start is not None:
        subscription.current_period_start = period_start
    if period_end is not None:
        subscription.current_period_end = period_end


def paypal_transaction_id(payload: dict[str, Any]) -> str:
    resource = paypal_resource(payload)
    resource_id = str(resource.get("id") or "").strip()
    event_id = str(payload.get("id") or "").strip()
    return resource_id or event_id


def _money_object(resource: dict[str, Any], key: str) -> dict[str, Any]:
    value = resource.get(key)
    return value if isinstance(value, dict) else {}


def paypal_money(payload: dict[str, Any]) -> MoneyEvidence:
    resource = paypal_resource(payload)
    event_type = str(payload.get("event_type") or "")

    amount = _money_object(resource, "amount")
    if not amount:
        amount = _money_object(resource, "gross_amount")
    gross_cents = amount_to_cents(amount.get("total") or amount.get("value"))
    currency = str(amount.get("currency") or amount.get("currency_code") or "").upper().strip()

    fee = _money_object(resource, "transaction_fee")
    fee_cents = amount_to_cents(fee.get("value") or fee.get("total"))

    if event_type in PAYPAL_REFUND_EVENTS | PAYPAL_REVERSAL_EVENTS:
        gross_cents = abs(gross_cents)
    net_cents = gross_cents - fee_cents
    return MoneyEvidence(currency=currency, gross_cents=gross_cents, fee_cents=fee_cents, net_cents=net_cents)


def paypal_merchant_id(payload: dict[str, Any]) -> str:
    resource = paypal_resource(payload)
    payee = resource.get("payee")
    if isinstance(payee, dict):
        return str(payee.get("merchant_id") or payee.get("email_address") or "").strip()
    return ""


def paypal_payer_id(payload: dict[str, Any], authoritative: dict[str, Any] | None = None) -> str:
    resource = paypal_resource(payload)
    payer = resource.get("payer")
    if isinstance(payer, dict):
        payer_info = payer.get("payer_info")
        if isinstance(payer_info, dict):
            value = str(payer_info.get("payer_id") or "").strip()
            if value:
                return value
        value = str(payer.get("payer_id") or "").strip()
        if value:
            return value
    subscriber = (authoritative or {}).get("subscriber")
    if isinstance(subscriber, dict):
        return str(subscriber.get("payer_id") or "").strip()
    return ""


def plan_from_paypal_id(
    db: Session,
    provider_plan_id: str,
    *,
    settings: Settings | None = None,
) -> tuple[SubscriptionPlan, str] | None:
    if not provider_plan_id:
        return None
    config = settings or runtime_settings(db)
    plans = ensure_plan_catalog(db)
    for plan in plans.values():
        for cycle in ("monthly", "annual"):
            if paypal_plan_id(plan, cycle, config) == provider_plan_id:
                return plan, cycle
    return None


def checkout_custom_reference(custom_id: str) -> tuple[str, str | None]:
    cleaned = custom_id.strip()
    if ":" not in cleaned:
        return cleaned, None
    tenant_id, token = cleaned.split(":", 1)
    return tenant_id.strip(), token.strip() or None


def expected_price_cents(plan: SubscriptionPlan, billing_cycle: str) -> int | None:
    if billing_cycle == "annual":
        return plan.annual_price_cents
    if billing_cycle == "monthly":
        return plan.monthly_price_cents
    return None


def verify_paypal_context(
    db: Session,
    *,
    payload: dict[str, Any],
    settings: Settings | None = None,
) -> VerifiedPayPalContext:
    config = settings or runtime_settings(db)
    provider_subscription_id = resolve_paypal_subscription_id(db, payload)
    if not provider_subscription_id:
        raise CommercialBillingError("PayPal event is missing a subscription identifier")

    try:
        authoritative = PayPalClient(config).get_subscription(provider_subscription_id)
    except PayPalBillingError as exc:
        raise CommercialBillingError(str(exc)) from exc

    authoritative_id = str(authoritative.get("id") or "").strip()
    if authoritative_id != provider_subscription_id:
        raise CommercialBillingError("PayPal authoritative subscription ID mismatch")

    provider_plan_id = str(authoritative.get("plan_id") or "").strip()
    mapped = plan_from_paypal_id(db, provider_plan_id, settings=config)
    if mapped is None:
        raise CommercialBillingError("PayPal subscription uses an unrecognized product plan")
    plan, billing_cycle = mapped

    expected_product_id = str(paypal_product_id(plan, config) or "").strip()
    if not expected_product_id:
        raise CommercialBillingError("PayPal product mapping is missing for the selected plan")
    try:
        authoritative_plan = PayPalClient(config).get_plan(provider_plan_id)
    except PayPalBillingError as exc:
        raise CommercialBillingError(str(exc)) from exc
    observed_product_id = str(authoritative_plan.get("product_id") or "").strip()
    if observed_product_id != expected_product_id:
        raise CommercialBillingError("PayPal subscription product does not match the approved plan mapping")

    custom_id = str(authoritative.get("custom_id") or "").strip()
    tenant_reference, checkout_token = checkout_custom_reference(custom_id)

    subscription = db.scalar(
        select(TenantSubscription).where(
            TenantSubscription.provider_subscription_id == provider_subscription_id
        )
    )
    if subscription is None and tenant_reference:
        candidate = db.scalar(
            select(TenantSubscription).where(
                TenantSubscription.tenant_id == tenant_reference
            )
        )
        if candidate is not None:
            pending = dict(candidate.subscription_metadata or {})
            expected_hash = str(
                pending.get("pending_paypal_checkout_token_hash") or ""
            ).strip()
            expires_at = parse_datetime(
                pending.get("pending_paypal_checkout_expires_at")
            )
            expected_plan_id = str(
                pending.get("pending_paypal_provider_plan_id") or ""
            ).strip()
            token_valid = bool(
                checkout_token
                and expected_hash
                and secure_hash(checkout_token, settings=config) == expected_hash
            )
            not_expired = bool(expires_at and expires_at >= utc_now())
            plan_valid = not expected_plan_id or expected_plan_id == provider_plan_id
            if token_valid and not_expired and plan_valid:
                candidate.provider_subscription_id = provider_subscription_id
                candidate.provider = "paypal_pending"
                db.flush()
                subscription = candidate

    if subscription is None:
        raise CommercialBillingError(
            "PayPal subscription does not match a protected pending workspace checkout"
        )

    if tenant_reference != subscription.tenant_id:
        raise CommercialBillingError(
            "PayPal subscription customer reference does not match the workspace"
        )

    pending = dict(subscription.subscription_metadata or {})
    expected_code = str(pending.get("pending_paypal_plan_code") or "").strip()
    expected_cycle = str(pending.get("pending_paypal_billing_cycle") or "").strip()
    expected_plan_id = str(pending.get("pending_paypal_provider_plan_id") or "").strip()
    if expected_code and expected_code != plan.code:
        raise CommercialBillingError("PayPal subscription plan does not match the requested plan")
    if expected_cycle and expected_cycle != billing_cycle:
        raise CommercialBillingError("PayPal subscription billing cycle does not match the request")
    if expected_plan_id and expected_plan_id != provider_plan_id:
        raise CommercialBillingError("PayPal subscription provider plan does not match the protected checkout")

    status = str(authoritative.get("status") or "").upper().strip()
    if status not in {"ACTIVE", "APPROVAL_PENDING", "APPROVED", "SUSPENDED", "CANCELLED", "EXPIRED"}:
        raise CommercialBillingError(
            f"PayPal returned an unsupported subscription status: {status or 'missing'}"
        )

    return VerifiedPayPalContext(
        subscription=subscription,
        plan=plan,
        authoritative_subscription=authoritative,
        provider_subscription_id=provider_subscription_id,
        provider_plan_id=provider_plan_id,
        tenant_id=subscription.tenant_id,
        billing_cycle=billing_cycle,
    )



def authoritative_paypal_merchant_id(
    *,
    payload: dict[str, Any],
    settings: Settings,
) -> str:
    # Some subscription PAYMENT.SALE.COMPLETED webhook payloads omit payee
    # data. Resolve the receiving merchant from PayPal's authoritative sale
    # resource using the same merchant-scoped OAuth credentials.
    direct = str(paypal_merchant_id(payload) or "").strip()
    if direct:
        return direct

    sale_id = str(paypal_transaction_id(payload) or "").strip()
    if not sale_id:
        raise CommercialBillingError(
            "PayPal event is missing the sale identifier required for merchant verification"
        )

    client = PayPalClient(settings)
    try:
        sale_details = client._get(f"/v1/payments/sale/{sale_id}")
    except PayPalBillingError as exc:
        raise CommercialBillingError(
            f"Unable to retrieve authoritative PayPal sale details: {exc}"
        ) from exc

    def merchant_from_payee(value: Any) -> str:
        if not isinstance(value, dict):
            return ""
        return str(value.get("merchant_id") or "").strip()

    def related_sale(transaction: dict[str, Any]) -> dict[str, Any] | None:
        for item in transaction.get("related_resources", []):
            if not isinstance(item, dict):
                continue
            candidate = item.get("sale")
            if (
                isinstance(candidate, dict)
                and str(candidate.get("id") or "").strip() == sale_id
            ):
                return candidate
        return None

    merchant_id = merchant_from_payee(sale_details.get("payee"))
    authoritative_subscription_id = str(
        sale_details.get("billing_agreement_id") or ""
    ).strip()
    parent_payment_id = str(sale_details.get("parent_payment") or "").strip()

    # Be tolerant of a payment-shaped representation and select only the
    # transaction that contains this exact sale ID.
    if not merchant_id:
        for transaction in sale_details.get("transactions", []):
            if not isinstance(transaction, dict):
                continue
            matched_sale = related_sale(transaction)
            if matched_sale is None:
                continue
            merchant_id = merchant_from_payee(transaction.get("payee"))
            authoritative_subscription_id = str(
                matched_sale.get("billing_agreement_id")
                or authoritative_subscription_id
                or ""
            ).strip()
            parent_payment_id = str(
                matched_sale.get("parent_payment")
                or sale_details.get("id")
                or parent_payment_id
                or ""
            ).strip()
            break

    # The Sale resource commonly exposes parent_payment but not payee.
    # Retrieve that merchant-owned payment and select the transaction
    # containing this exact sale.
    if not merchant_id and parent_payment_id:
        try:
            payment = client._get(
                f"/v1/payments/payment/{parent_payment_id}"
            )
        except PayPalBillingError as exc:
            raise CommercialBillingError(
                f"Unable to retrieve authoritative PayPal parent payment: {exc}"
            ) from exc

        for transaction in payment.get("transactions", []):
            if not isinstance(transaction, dict):
                continue
            matched_sale = related_sale(transaction)
            if matched_sale is None:
                continue
            merchant_id = merchant_from_payee(transaction.get("payee"))
            authoritative_subscription_id = str(
                matched_sale.get("billing_agreement_id")
                or authoritative_subscription_id
                or ""
            ).strip()
            break

    expected_subscription_id = str(
        paypal_provider_subscription_id(payload) or ""
    ).strip()
    if (
        expected_subscription_id
        and authoritative_subscription_id
        and authoritative_subscription_id != expected_subscription_id
    ):
        raise CommercialBillingError(
            "PayPal authoritative sale subscription ID mismatch"
        )

    if not merchant_id:
        raise CommercialBillingError(
            "PayPal authoritative sale details did not identify the receiving merchant"
        )

    return merchant_id

def validate_completed_payment(
    *,
    context: VerifiedPayPalContext,
    payload: dict[str, Any],
    settings: Settings,
) -> MoneyEvidence:
    authoritative_status = str(context.authoritative_subscription.get("status") or "").upper()
    if authoritative_status != "ACTIVE":
        raise CommercialBillingError("PayPal subscription is not active in the authoritative API")

    money = paypal_money(payload)
    expected_currency = settings.paypal_settlement_currency.strip().upper()
    if not money.currency or money.currency != expected_currency:
        raise CommercialBillingError(
            f"PayPal payment currency mismatch: expected {expected_currency}, received {money.currency or 'missing'}"
        )

    expected_cents = expected_price_cents(context.plan, context.billing_cycle)
    if settings.paypal_require_exact_amount:
        if expected_cents is None or expected_cents <= 0:
            raise CommercialBillingError("The selected plan has no approved launch price")
        if money.gross_cents != expected_cents:
            raise CommercialBillingError(
                f"PayPal payment amount mismatch: expected {expected_cents} cents, received {money.gross_cents} cents"
            )

    if settings.paypal_require_merchant_match:
        expected_merchant = settings.paypal_merchant_id.strip()
        observed_merchant = authoritative_paypal_merchant_id(
            payload=payload,
            settings=settings,
        )
        if not expected_merchant:
            raise CommercialBillingError("PayPal merchant ID must be configured before paid activation")
        if not observed_merchant or observed_merchant != expected_merchant:
            raise CommercialBillingError("PayPal merchant account mismatch")

    return money


def record_payment_transaction(
    db: Session,
    *,
    payload: dict[str, Any],
    context: VerifiedPayPalContext | None,
    event: SubscriptionEvent,
    transaction_type: str,
    status: str,
    risk_status: str,
    money: MoneyEvidence | None = None,
    settings: Settings | None = None,
) -> PaymentTransaction:
    provider_transaction_id = paypal_transaction_id(payload)
    if not provider_transaction_id:
        raise CommercialBillingError("PayPal event is missing a transaction identifier")
    existing = db.scalar(
        select(PaymentTransaction).where(
            PaymentTransaction.provider == "paypal",
            PaymentTransaction.provider_transaction_id == provider_transaction_id,
        )
    )
    if existing is not None:
        return existing

    money = money or paypal_money(payload)
    payer_id = paypal_payer_id(
        payload,
        context.authoritative_subscription if context else None,
    )
    transaction = PaymentTransaction(
        tenant_id=context.tenant_id if context else event.tenant_id,
        subscription_id=context.subscription.id if context else event.subscription_id,
        subscription_event_id=event.id,
        provider="paypal",
        provider_transaction_id=provider_transaction_id,
        provider_subscription_id=context.provider_subscription_id if context else paypal_provider_subscription_id(payload),
        transaction_type=transaction_type,
        status=status,
        currency=money.currency or "USD",
        gross_amount_cents=money.gross_cents if transaction_type == "payment" else 0,
        fee_amount_cents=money.fee_cents if transaction_type == "payment" else 0,
        refund_amount_cents=money.gross_cents if transaction_type == "refund" else 0,
        chargeback_amount_cents=money.gross_cents if transaction_type in {"reversal", "dispute"} else 0,
        net_amount_cents=(
            money.net_cents
            if transaction_type == "payment"
            else -money.gross_cents
            if transaction_type in {"refund", "reversal", "dispute"}
            else 0
        ),
        payer_id_hash=secure_hash(payer_id) if payer_id else None,
        risk_status=risk_status,
        settlement_status="unsettled",
        transaction_metadata={
            "provider_event_type": str(payload.get("event_type") or ""),
            "paypal_environment": (settings or runtime_settings(db)).paypal_environment,
            "merchant_match_required": True,
            "raw_payload_persisted": False,
        },
        occurred_at=parse_datetime(payload.get("create_time")),
    )
    db.add(transaction)
    db.flush()
    return transaction


def handle_paypal_transaction_event(
    db: Session,
    *,
    payload: dict[str, Any],
    settings: Settings | None = None,
) -> tuple[SubscriptionEvent, TenantSubscription | None, PaymentTransaction | None]:
    config = settings or runtime_settings(db)
    provider_event_id = str(payload.get("id") or "").strip()
    provider_event_type = str(payload.get("event_type") or "").strip()
    if not provider_event_id or not provider_event_type:
        raise CommercialBillingError("PayPal event ID and event type are required")

    # The event ledger is the first idempotency boundary.
    existing = db.scalar(
        select(SubscriptionEvent).where(
            SubscriptionEvent.provider == "paypal",
            SubscriptionEvent.provider_event_id == provider_event_id,
        )
    )
    if existing is not None and existing.processing_status in {
        "processed",
        "manual_review_required",
        "risk_blocked",
    }:
        transaction = db.scalar(
            select(PaymentTransaction).where(PaymentTransaction.subscription_event_id == existing.id)
        )
        subscription = db.get(TenantSubscription, existing.subscription_id) if existing.subscription_id else None
        return existing, subscription, transaction

    context: VerifiedPayPalContext | None = None
    try:
        context = verify_paypal_context(db, payload=payload, settings=config)
    except CommercialBillingError:
        # Keep verified unmatched evidence without activating anything.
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
        event.processed_at = utc_now()
        db.flush()
        raise

    if provider_event_type in PAYPAL_COMPLETED_EVENTS:
        money = validate_completed_payment(context=context, payload=payload, settings=config)
        sync_subscription_billing_period(context.subscription, context.authoritative_subscription)
        event, subscription = process_verified_subscription_event(
            db,
            provider="paypal",
            provider_event_id=provider_event_id,
            event_type="subscription.payment_completed",
            payload=payload,
            provider_subscription_id=context.provider_subscription_id,
            plan_code=context.plan.code,
            occurred_at=parse_datetime(payload.get("create_time")),
        )
        risk_status = context.subscription.risk_status or "normal"
        transaction = record_payment_transaction(
            db,
            payload=payload,
            context=context,
            event=event,
            transaction_type="payment",
            status="completed",
            risk_status=risk_status,
            money=money,
            settings=config,
        )
        if risk_status in {"review_required", "blocked"}:
            subscription.status = "suspended"
            subscription.entitlement_verified_at = None
            event.processing_status = "manual_review_required" if risk_status == "review_required" else "risk_blocked"
            record_risk_event(
                db,
                event_type="payment_entitlement_held",
                risk_score=55 if risk_status == "review_required" else 90,
                reasons=[f"checkout_{risk_status}"],
                tenant_id=subscription.tenant_id,
                payment_transaction_id=transaction.id,
                provider_payer_id=paypal_payer_id(payload, context.authoritative_subscription),
                metadata={"provider_event_id": provider_event_id},
            )
        else:
            subscription.status = "active"
            subscription.provider = "paypal"
            subscription.billing_cycle = context.billing_cycle
            subscription.entitlement_verified_at = utc_now()
            subscription.risk_status = "normal"
            event.processing_status = "processed"
        db.flush()
        return event, subscription, transaction

    if provider_event_type in PAYPAL_REFUND_EVENTS:
        internal_type = "subscription.refunded"
        transaction_type = "refund"
        risk_status = "refunded"
    elif provider_event_type in PAYPAL_REVERSAL_EVENTS:
        internal_type = "subscription.reversed"
        transaction_type = "reversal"
        risk_status = "reversed"
    elif provider_event_type in PAYPAL_DISPUTE_EVENTS:
        internal_type = "subscription.disputed"
        transaction_type = "dispute"
        risk_status = "disputed"
    else:
        raise CommercialBillingError(f"Unsupported PayPal transaction event: {provider_event_type}")

    event, subscription = process_verified_subscription_event(
        db,
        provider="paypal",
        provider_event_id=provider_event_id,
        event_type=internal_type,
        payload=payload,
        provider_subscription_id=context.provider_subscription_id,
        plan_code=context.plan.code,
        occurred_at=parse_datetime(payload.get("create_time")),
    )
    transaction = record_payment_transaction(
        db,
        payload=payload,
        context=context,
        event=event,
        transaction_type=transaction_type,
        status="completed",
        risk_status=risk_status,
        settings=config,
    )
    if subscription is not None:
        subscription.status = "suspended"
        subscription.risk_status = risk_status
        subscription.entitlement_verified_at = None
        event.processing_status = "processed_access_suspended"
        record_risk_event(
            db,
            event_type=f"payment_{risk_status}",
            risk_score=100 if risk_status in {"reversed", "disputed"} else 80,
            reasons=[risk_status, "paid_access_suspended"],
            tenant_id=subscription.tenant_id,
            payment_transaction_id=transaction.id,
            provider_payer_id=paypal_payer_id(payload, context.authoritative_subscription),
            metadata={"provider_event_id": provider_event_id},
        )
    db.flush()
    return event, subscription, transaction


def commercial_metrics(db: Session, *, currency: str = "USD") -> dict[str, Any]:
    currency = currency.upper()
    payment_rows = db.execute(
        select(
            func.coalesce(func.sum(PaymentTransaction.gross_amount_cents), 0),
            func.coalesce(func.sum(PaymentTransaction.fee_amount_cents), 0),
            func.coalesce(func.sum(PaymentTransaction.refund_amount_cents), 0),
            func.coalesce(func.sum(PaymentTransaction.chargeback_amount_cents), 0),
            func.coalesce(func.sum(PaymentTransaction.net_amount_cents), 0),
            func.count(PaymentTransaction.id),
        ).where(PaymentTransaction.currency == currency)
    ).one()
    gross, fees, refunds, chargebacks, net, transaction_count = [int(value or 0) for value in payment_rows]

    remitted = int(
        db.scalar(
            select(func.coalesce(func.sum(SettlementTransfer.amount_cents), 0)).where(
                SettlementTransfer.currency == currency,
                SettlementTransfer.status == "confirmed",
            )
        )
        or 0
    )
    provider_cost_microusd = int(
        db.scalar(select(func.coalesce(func.sum(AIUsageLedger.cost_microusd), 0))) or 0
    )
    provider_cost_cents = int(Decimal(provider_cost_microusd) / Decimal(10_000))

    subscription_counts = {
        status: int(
            db.scalar(
                select(func.count()).select_from(TenantSubscription).where(
                    TenantSubscription.status == status
                )
            )
            or 0
        )
        for status in ("pending", "trialing", "active", "past_due", "suspended", "cancelled")
    }
    open_risk_count = int(
        db.scalar(
            select(func.count()).select_from(FraudRiskEvent).where(
                FraudRiskEvent.status.in_(["open", "confirmed"])
            )
        )
        or 0
    )
    gross_profit_cents = net - provider_cost_cents
    margin_bps = int((Decimal(gross_profit_cents) / Decimal(net) * 10_000)) if net > 0 else 0
    return {
        "currency": currency,
        "gross_revenue_cents": gross,
        "paypal_fees_cents": fees,
        "refunds_cents": refunds,
        "chargebacks_cents": chargebacks,
        "net_received_cents": net,
        "settled_to_ak_world_cents": remitted,
        "outstanding_from_merchant_cents": max(0, net - remitted),
        "provider_cost_cents": provider_cost_cents,
        "gross_profit_cents": gross_profit_cents,
        "gross_margin_bps": margin_bps,
        "transaction_count": transaction_count,
        "subscriptions": subscription_counts,
        "open_risk_count": open_risk_count,
    }
