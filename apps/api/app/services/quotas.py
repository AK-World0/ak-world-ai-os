from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AIEmployee, AIExecution, IntegrationConnection, KnowledgeDocument, Membership, User
from app.services.entitlements import get_entitlement_snapshot


class QuotaExceededError(ValueError):
    def __init__(self, *, resource: str, used: int, limit: int, increment: int = 1) -> None:
        self.resource = resource
        self.used = used
        self.limit = limit
        self.increment = increment
        super().__init__(f"{resource} quota exceeded: used={used}, requested={increment}, limit={limit}")


@dataclass(frozen=True)
class QuotaSnapshot:
    limits: dict[str, int | None]
    usage: dict[str, int]
    remaining: dict[str, int | None]


def _month_start() -> datetime:
    now = datetime.now(UTC)
    return datetime(now.year, now.month, 1, tzinfo=UTC)


def get_quota_snapshot(db: Session, tenant_id: str) -> QuotaSnapshot:
    entitlement = get_entitlement_snapshot(db, tenant_id)
    users = int(db.scalar(select(func.count(Membership.id)).join(User, User.id == Membership.user_id).where(
        Membership.tenant_id == tenant_id, Membership.status == "active", User.is_active.is_(True), User.is_platform_admin.is_(False)
    )) or 0)
    agents = int(db.scalar(select(func.count(AIEmployee.id)).where(AIEmployee.tenant_id == tenant_id, AIEmployee.is_active.is_(True))) or 0)
    integrations = int(db.scalar(select(func.count(IntegrationConnection.id)).where(IntegrationConnection.tenant_id == tenant_id)) or 0)
    # Reserve a credit while an execution is running, and keep it only after successful completion.
    # Failed provider calls remain auditable but do not consume the customer's usable credits.
    ai_credits_monthly = int(db.scalar(select(func.count(AIExecution.id)).where(
        AIExecution.tenant_id == tenant_id,
        AIExecution.created_at >= _month_start(),
        AIExecution.status.in_(("running", "completed")),
        func.coalesce(AIExecution.execution_metadata["internal_continuation"].as_boolean(), False).is_(False),
    )) or 0)
    storage_bytes = int(db.scalar(select(func.coalesce(func.sum(KnowledgeDocument.byte_size), 0)).where(KnowledgeDocument.tenant_id == tenant_id)) or 0)
    storage_mb = (storage_bytes + (1024 * 1024) - 1) // (1024 * 1024)
    usage = {
        "users": users, "agents": agents, "integrations": integrations,
        "ai_credits_monthly": ai_credits_monthly, "storage_mb": storage_mb,
    }
    remaining: dict[str, int | None] = {}
    for key, used in usage.items():
        limit = entitlement.limits.get(key)
        remaining[key] = None if limit is None else max(0, limit - used)
    return QuotaSnapshot(limits=dict(entitlement.limits), usage=usage, remaining=remaining)


def ensure_quota_available(db: Session, *, tenant_id: str, resource: str, increment: int = 1) -> QuotaSnapshot:
    if increment < 1:
        raise ValueError("Quota increment must be at least 1")
    snapshot = get_quota_snapshot(db, tenant_id)
    if resource not in snapshot.usage:
        raise ValueError(f"Unknown quota resource: {resource}")
    limit = snapshot.limits.get(resource)
    used = snapshot.usage[resource]
    if limit is not None and used + increment > limit:
        raise QuotaExceededError(resource=resource, used=used, limit=limit, increment=increment)
    return snapshot
