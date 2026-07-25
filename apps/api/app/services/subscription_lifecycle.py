from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SubscriptionEvent, SubscriptionPlan, TenantSubscription
from app.services.entitlements import SUBSCRIPTION_LIFECYCLE_STATUSES, ensure_plan_catalog

EVENT_STATUS_MAP: dict[str, str] = {
    "subscription.pending": "pending",
    "subscription.trial_started": "trialing",
    "subscription.activated": "pending",
    "subscription.payment_completed": "active",
    "subscription.payment_failed": "past_due",
    "subscription.suspended": "suspended",
    "subscription.cancelled": "cancelled",
    "subscription.reactivated": "pending",
    "subscription.refunded": "suspended",
    "subscription.reversed": "suspended",
    "subscription.disputed": "suspended",
}

def _utc_now() -> datetime:
    return datetime.now(UTC)

def _payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _event_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Store only lifecycle evidence needed for support/audit; keep full payload out of the database."""
    resource = payload.get("resource") if isinstance(payload.get("resource"), dict) else {}
    return {
        "provider_event_id": str(payload.get("id") or "")[:160],
        "provider_event_type": str(payload.get("event_type") or "")[:160],
        "create_time": str(payload.get("create_time") or "")[:80],
        "resource_id": str(resource.get("id") or "")[:160],
        "resource_status": str(resource.get("status") or "")[:80],
        "resource_plan_id": str(resource.get("plan_id") or "")[:160],
        "resource_custom_id": str(resource.get("custom_id") or "")[:160],
    }

def apply_admin_subscription_update(db: Session, *, tenant_id: str, plan_code: str, status: str, billing_cycle: str, cancel_at_period_end: bool, note: str = "") -> TenantSubscription:
    if status not in SUBSCRIPTION_LIFECYCLE_STATUSES:
        raise ValueError(f"Unsupported subscription status: {status}")
    plans = ensure_plan_catalog(db)
    plan = plans.get(plan_code)
    if plan is None:
        raise ValueError(f"Unknown subscription plan: {plan_code}")
    item = db.scalar(select(TenantSubscription).where(TenantSubscription.tenant_id == tenant_id))
    if item is None:
        item = TenantSubscription(tenant_id=tenant_id, plan_id=plan.id, status=status, billing_cycle=billing_cycle, provider="manual", cancel_at_period_end=cancel_at_period_end, subscription_metadata={"source": "platform_admin", "note": note.strip()})
        db.add(item)
    else:
        item.plan_id = plan.id
        item.status = status
        item.billing_cycle = billing_cycle
        item.provider = "manual"
        item.cancel_at_period_end = cancel_at_period_end
        item.provider_customer_id = None
        item.provider_subscription_id = None
        metadata = dict(item.subscription_metadata or {})
        metadata.update({"source": "platform_admin", "note": note.strip()})
        item.subscription_metadata = metadata
    if item.provider == "manual" and status in {"active", "trialing"}:
        item.entitlement_verified_at = _utc_now()
        item.risk_status = "normal"
    elif status not in {"active", "trialing"}:
        item.entitlement_verified_at = None
    db.flush()
    return item

def record_subscription_event(db: Session, *, provider: str, provider_event_id: str, event_type: str, payload: dict[str, Any], verified: bool, tenant_id: str | None = None, subscription: TenantSubscription | None = None, occurred_at: datetime | None = None) -> SubscriptionEvent:
    existing = db.scalar(select(SubscriptionEvent).where(SubscriptionEvent.provider == provider, SubscriptionEvent.provider_event_id == provider_event_id))
    if existing is not None:
        return existing
    item = SubscriptionEvent(
        tenant_id=tenant_id or (subscription.tenant_id if subscription else None),
        subscription_id=subscription.id if subscription else None,
        provider=provider, provider_event_id=provider_event_id, event_type=event_type,
        processing_status="verified" if verified else "verification_required",
        payload_hash=_payload_hash(payload), event_metadata={"summary": _event_summary(payload), "verified": verified},
        occurred_at=occurred_at,
    )
    db.add(item)
    db.flush()
    return item

def process_verified_subscription_event(db: Session, *, provider: str, provider_event_id: str, event_type: str, payload: dict[str, Any], provider_subscription_id: str | None = None, tenant_id: str | None = None, plan_code: str | None = None, occurred_at: datetime | None = None) -> tuple[SubscriptionEvent, TenantSubscription | None]:
    subscription: TenantSubscription | None = None
    if provider_subscription_id:
        subscription = db.scalar(select(TenantSubscription).where(TenantSubscription.provider_subscription_id == provider_subscription_id))
    if subscription is None and tenant_id:
        subscription = db.scalar(select(TenantSubscription).where(TenantSubscription.tenant_id == tenant_id))
    event = record_subscription_event(db, provider=provider, provider_event_id=provider_event_id, event_type=event_type, payload=payload, verified=True, tenant_id=tenant_id, subscription=subscription, occurred_at=occurred_at)
    if event.processing_status == "processed":
        return event, subscription
    if subscription is None:
        event.processing_status = "unmatched"
        event.processed_at = _utc_now()
        db.flush()
        return event, None
    if plan_code:
        plans = ensure_plan_catalog(db)
        plan: SubscriptionPlan | None = plans.get(plan_code)
        if plan is None:
            event.processing_status = "invalid_plan"
            event.processed_at = _utc_now()
            db.flush()
            return event, subscription
        subscription.plan_id = plan.id
    subscription.provider = provider
    now = _utc_now()
    period_end = subscription.current_period_end
    if period_end is not None and period_end.tzinfo is None:
        period_end = period_end.replace(tzinfo=UTC)

    if event_type == "subscription.cancelled":
        # Customer cancellation stops future renewals but does not refund or erase
        # an already-paid period. Preserve access until the stored paid period ends.
        subscription.cancel_at_period_end = True
        if (
            subscription.entitlement_verified_at is not None
            and period_end is not None
            and period_end > now
            and subscription.risk_status not in {"blocked", "suspended", "refunded", "reversed", "disputed"}
        ):
            subscription.status = "active"
        else:
            subscription.status = "cancelled"
            subscription.entitlement_verified_at = None
    else:
        new_status = EVENT_STATUS_MAP.get(event_type)
        if new_status:
            subscription.status = new_status
        if event_type == "subscription.cancel_at_period_end":
            subscription.cancel_at_period_end = True
        elif event_type == "subscription.payment_completed":
            subscription.cancel_at_period_end = False
            subscription.entitlement_verified_at = now
            subscription.risk_status = "normal"
        elif event_type in {"subscription.payment_failed", "subscription.suspended", "subscription.refunded", "subscription.reversed", "subscription.disputed"}:
            subscription.entitlement_verified_at = None
    metadata = dict(subscription.subscription_metadata or {})
    metadata.update({"last_provider_event_id": provider_event_id, "last_provider_event_type": event_type, "last_provider_event_at": _utc_now().isoformat()})
    subscription.subscription_metadata = metadata
    event.subscription_id = subscription.id
    event.tenant_id = subscription.tenant_id
    event.processing_status = "processed"
    event.processed_at = _utc_now()
    db.flush()
    return event, subscription
