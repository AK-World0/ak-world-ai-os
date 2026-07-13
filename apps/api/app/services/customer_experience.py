from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import CustomerActivity, CustomerIdentity


def normalize_email(value: str | None) -> str:
    return (value or "").strip().lower()


def normalize_phone(value: str | None) -> str:
    return re.sub(r"[^0-9+]", "", value or "")


def normalize_name(value: str) -> str:
    return " ".join(value.strip().lower().split())


def customer_duplicate_key(*, display_name: str, email: str | None, phone: str | None, account_id: str | None) -> str:
    email_key = normalize_email(email)
    if email_key:
        return f"email:{email_key}"
    phone_key = normalize_phone(phone)
    if phone_key:
        return f"phone:{phone_key}"
    if account_id:
        return f"account:{account_id}"
    return f"name:{normalize_name(display_name)}"


def record_customer_activity(
    db: Session,
    *,
    customer: CustomerIdentity,
    event_type: str,
    title: str,
    summary: str = "",
    conversation_id: str | None = None,
    support_case_id: str | None = None,
    actor_type: str = "system",
    actor_id: str | None = None,
    evidence: dict | None = None,
) -> CustomerActivity:
    item = CustomerActivity(
        tenant_id=customer.tenant_id,
        customer_id=customer.id,
        conversation_id=conversation_id,
        support_case_id=support_case_id,
        event_type=event_type,
        title=title,
        summary=summary,
        actor_type=actor_type,
        actor_id=actor_id,
        evidence=evidence or {},
        created_at=datetime.now(UTC),
    )
    db.add(item)
    db.flush()
    return item
