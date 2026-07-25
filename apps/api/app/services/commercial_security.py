from __future__ import annotations

import hashlib
import ipaddress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import Request
from redis import Redis
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import ExternalIdentity, FraudRiskEvent, Membership, PaymentTransaction, User


class CommercialSecurityError(RuntimeError):
    pass


@dataclass(frozen=True)
class VelocityResult:
    allowed: bool
    count: int
    limit: int
    retry_after_seconds: int


@dataclass(frozen=True)
class PaymentRiskAssessment:
    score: int
    level: str
    action: str
    reasons: list[str]


KNOWN_DISPOSABLE_DOMAINS = frozenset(
    {
        "10minutemail.com",
        "10minutemail.net",
        "20minutemail.com",
        "dispostable.com",
        "emailondeck.com",
        "fakeinbox.com",
        "guerrillamail.com",
        "guerrillamail.net",
        "guerrillamail.org",
        "maildrop.cc",
        "mailinator.com",
        "mailnesia.com",
        "mintemail.com",
        "moakt.com",
        "sharklasers.com",
        "temp-mail.org",
        "tempail.com",
        "tempmail.com",
        "tempmail.net",
        "throwawaymail.com",
        "trashmail.com",
        "yopmail.com",
        "yopmail.fr",
        "yopmail.net",
    }
)


def _settings(settings: Settings | None = None) -> Settings:
    return settings or get_settings()


def secure_hash(value: str, *, settings: Settings | None = None) -> str:
    config = _settings(settings)
    pepper = config.astra_security_hash_pepper or config.integration_secret_key
    return hashlib.sha256(f"{pepper}:{value.strip()}".encode("utf-8")).hexdigest()


def request_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    candidate = forwarded.split(",", 1)[0].strip() if forwarded else ""
    if not candidate:
        candidate = request.client.host if request.client else "unknown"
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return candidate[:128] or "unknown"


def request_device_id(request: Request, explicit: str | None = None) -> str:
    value = (explicit or request.headers.get("x-astra-device-id") or "").strip()
    return value[:200]


def email_domain(email: str) -> str:
    normalized = email.strip().lower()
    return normalized.rsplit("@", 1)[-1] if "@" in normalized else ""


def is_disposable_email(email: str) -> bool:
    domain = email_domain(email)
    return not domain or domain in KNOWN_DISPOSABLE_DOMAINS or domain.endswith(".yopmail.com")


def google_account_allowed(
    *,
    email: str,
    hosted_domain: str | None,
    policy: str,
) -> bool:
    domain = email_domain(email)
    if domain == "gmail.com":
        return True
    if policy == "gmail_only":
        return False
    return bool(hosted_domain and domain == hosted_domain.strip().lower())


def verify_turnstile(
    *,
    token: str,
    remote_ip: str,
    settings: Settings | None = None,
) -> None:
    config = _settings(settings)
    if not config.astra_turnstile_enabled:
        return
    cleaned = token.strip()
    if not cleaned:
        raise CommercialSecurityError("Security verification is required")
    try:
        response = httpx.post(
            config.astra_turnstile_verify_url,
            data={
                "secret": config.astra_turnstile_secret_key,
                "response": cleaned,
                "remoteip": remote_ip,
            },
            timeout=config.astra_turnstile_timeout_seconds,
        )
        payload = response.json()
    except Exception as exc:
        raise CommercialSecurityError("Security verification service is unavailable") from exc
    if response.is_error or not isinstance(payload, dict) or payload.get("success") is not True:
        raise CommercialSecurityError("Security verification failed")


def velocity_check(
    *,
    bucket: str,
    identifier: str,
    limit: int,
    window_seconds: int,
    settings: Settings | None = None,
) -> VelocityResult:
    config = _settings(settings)
    digest = secure_hash(identifier or "unknown", settings=config)
    key = f"{config.queue_prefix}:security:{bucket}:{digest}"
    try:
        client = Redis.from_url(
            config.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.ttl(key)
        count, ttl = pipe.execute()
        if int(count) == 1 or int(ttl) < 0:
            client.expire(key, window_seconds)
            ttl = window_seconds
    except Exception as exc:
        raise CommercialSecurityError("Security rate-limit service is unavailable") from exc
    return VelocityResult(
        allowed=int(count) <= limit,
        count=int(count),
        limit=limit,
        retry_after_seconds=max(1, int(ttl)),
    )


def record_risk_event(
    db: Session,
    *,
    event_type: str,
    risk_score: int,
    reasons: list[str],
    tenant_id: str | None = None,
    user_id: str | None = None,
    payment_transaction_id: str | None = None,
    email: str | None = None,
    ip: str | None = None,
    device_id: str | None = None,
    provider_payer_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> FraudRiskEvent:
    if risk_score >= 80:
        risk_level = "critical"
    elif risk_score >= 60:
        risk_level = "high"
    elif risk_score >= 30:
        risk_level = "medium"
    else:
        risk_level = "low"
    item = FraudRiskEvent(
        tenant_id=tenant_id,
        user_id=user_id,
        payment_transaction_id=payment_transaction_id,
        event_type=event_type,
        risk_level=risk_level,
        risk_score=max(0, min(100, risk_score)),
        status="open" if risk_level in {"critical", "high", "medium"} else "observed",
        reasons=list(dict.fromkeys(reason for reason in reasons if reason)),
        email_domain=email_domain(email or "") or None,
        ip_hash=secure_hash(ip) if ip else None,
        device_hash=secure_hash(device_id) if device_id else None,
        provider_payer_id_hash=secure_hash(provider_payer_id) if provider_payer_id else None,
        event_metadata=metadata or {},
    )
    db.add(item)
    db.flush()
    return item


def user_has_verified_google_identity(db: Session, user_id: str) -> bool:
    return (
        db.scalar(
            select(func.count())
            .select_from(ExternalIdentity)
            .where(
                ExternalIdentity.user_id == user_id,
                ExternalIdentity.provider == "google",
                ExternalIdentity.email_verified.is_(True),
            )
        )
        or 0
    ) > 0


def assess_checkout_risk(
    db: Session,
    *,
    user: User,
    ip: str,
    device_id: str,
    settings: Settings | None = None,
) -> PaymentRiskAssessment:
    config = _settings(settings)
    score = 0
    reasons: list[str] = []

    if config.astra_payment_require_google_identity and not user_has_verified_google_identity(db, user.id):
        score += 80
        reasons.append("verified_google_identity_missing")

    age = datetime.now(UTC) - user.created_at
    if age < timedelta(hours=config.astra_payment_new_account_review_hours):
        score += 20
        reasons.append("new_account")

    prior_high_risk = db.scalar(
        select(func.count())
        .select_from(FraudRiskEvent)
        .where(
            FraudRiskEvent.user_id == user.id,
            FraudRiskEvent.risk_level.in_(["high", "critical"]),
            FraudRiskEvent.status.in_(["open", "confirmed"]),
        )
    )
    if int(prior_high_risk or 0) > 0:
        score += 60
        reasons.append("prior_high_risk_event")

    tenant_ids = select(Membership.tenant_id).where(Membership.user_id == user.id)
    disputed = db.scalar(
        select(func.count())
        .select_from(PaymentTransaction)
        .where(
            PaymentTransaction.tenant_id.in_(tenant_ids),
            PaymentTransaction.risk_status.in_(["disputed", "chargeback", "reversed"]),
        )
    )
    if int(disputed or 0) > 0:
        score += 100
        reasons.append("prior_payment_dispute")

    if not device_id:
        score += 15
        reasons.append("device_identifier_missing")
    if not ip or ip == "unknown":
        score += 10
        reasons.append("ip_unavailable")

    score = min(score, 100)
    if score >= config.astra_payment_risk_block_score:
        action = "block"
    elif score >= config.astra_payment_risk_review_score:
        action = "review"
    else:
        action = "allow"
    level = "critical" if score >= 80 else "high" if score >= 60 else "medium" if score >= 30 else "low"
    return PaymentRiskAssessment(score=score, level=level, action=action, reasons=reasons)
