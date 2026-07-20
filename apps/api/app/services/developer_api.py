from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import DeveloperAPIKey, DeveloperAPIRequest, Tenant, User
from app.models.access import utc_now


class DeveloperAPIError(ValueError):
    pass


@dataclass(frozen=True)
class DeveloperAPIPrincipal:
    api_key: DeveloperAPIKey
    tenant: Tenant
    user: User


ALLOWED_SCOPE = "intelligence.command"


def hash_api_key(secret_key: str) -> str:
    return hashlib.sha256(secret_key.encode("utf-8")).hexdigest()


def generate_api_key_secret() -> tuple[str, str, str]:
    environment = "live" if get_settings().app_env == "production" else "test"
    secret_key = f"ak_{environment}_{secrets.token_urlsafe(32)}"
    key_prefix = secret_key[:20]
    return secret_key, key_prefix, hash_api_key(secret_key)


def authenticate_api_key(db: Session, secret_key: str) -> DeveloperAPIPrincipal:
    candidate = secret_key.strip()
    if not candidate.startswith(("ak_test_", "ak_live_")) or len(candidate) < 30:
        raise DeveloperAPIError("Invalid AK World API key")

    candidate_hash = hash_api_key(candidate)
    item = db.scalar(select(DeveloperAPIKey).where(DeveloperAPIKey.key_hash == candidate_hash))
    if item is None or not hmac.compare_digest(item.key_hash, candidate_hash):
        raise DeveloperAPIError("Invalid AK World API key")
    if item.status != "active" or item.revoked_at is not None:
        raise DeveloperAPIError("AK World API key is inactive")
    now = utc_now()
    if item.expires_at is not None and item.expires_at <= now:
        raise DeveloperAPIError("AK World API key has expired")
    if ALLOWED_SCOPE not in (item.scopes or []):
        raise DeveloperAPIError("AK World API key does not include intelligence.command scope")

    tenant = db.get(Tenant, item.tenant_id)
    user = db.get(User, item.created_by_user_id)
    if tenant is None or tenant.status != "active":
        raise DeveloperAPIError("AK World workspace is inactive")
    if user is None or not user.is_active:
        raise DeveloperAPIError("AK World API key owner is inactive")

    item.last_used_at = now
    db.flush()
    return DeveloperAPIPrincipal(api_key=item, tenant=tenant, user=user)


def enforce_api_key_limits(db: Session, item: DeveloperAPIKey) -> None:
    now = datetime.now(UTC)
    minute_start = now - timedelta(minutes=1)
    recent = int(db.scalar(select(func.count(DeveloperAPIRequest.id)).where(
        DeveloperAPIRequest.api_key_id == item.id,
        DeveloperAPIRequest.created_at >= minute_start,
    )) or 0)
    if recent >= item.rate_limit_per_minute:
        raise DeveloperAPIError("AK World API key per-minute rate limit exceeded")

    if item.monthly_request_limit is not None:
        month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
        monthly = int(db.scalar(select(func.count(DeveloperAPIRequest.id)).where(
            DeveloperAPIRequest.api_key_id == item.id,
            DeveloperAPIRequest.created_at >= month_start,
        )) or 0)
        if monthly >= item.monthly_request_limit:
            raise DeveloperAPIError("AK World API key monthly request limit exceeded")
