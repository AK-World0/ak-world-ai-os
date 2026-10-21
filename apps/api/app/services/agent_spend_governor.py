from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import JobRun
from app.services.audit import record_audit_event


_VOLATILE_EVIDENCE_KEYS = {
    "generated_at",
    "external_ai",
    "external_execution",
    "outbound_enabled",
}


@dataclass(frozen=True)
class AgentSpendSnapshot:
    global_daily_spend_microusd: int
    global_monthly_spend_microusd: int
    agent_daily_spend_microusd: int
    consecutive_failures: int
    seconds_since_last_success: int | None
    last_success_evidence_fingerprint: str | None


@dataclass(frozen=True)
class AgentSpendDecision:
    allowed: bool
    reason: str
    evidence_fingerprint: str
    estimated_run_cost_microusd: int
    manual_override: bool
    snapshot: AgentSpendSnapshot
    limits: dict[str, int | bool]

    def public_metadata(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "manual_override": self.manual_override,
            "evidence_fingerprint": self.evidence_fingerprint,
            "estimated_run_cost_microusd": self.estimated_run_cost_microusd,
            "spend": {
                "global_daily_microusd": self.snapshot.global_daily_spend_microusd,
                "global_monthly_microusd": self.snapshot.global_monthly_spend_microusd,
                "agent_daily_microusd": self.snapshot.agent_daily_spend_microusd,
            },
            "limits": dict(self.limits),
            "consecutive_failures": self.snapshot.consecutive_failures,
            "seconds_since_last_success": self.snapshot.seconds_since_last_success,
        }


def stable_evidence_fingerprint(evidence: dict[str, Any]) -> str:
    stable = {
        key: value
        for key, value in evidence.items()
        if key not in _VOLATILE_EVIDENCE_KEYS
    }
    payload = json.dumps(
        stable,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _agent_key(job: JobRun) -> str:
    return str((job.run_metadata or {}).get("agent_key") or "").strip()


def _provider_metadata(job: JobRun) -> dict[str, Any]:
    result = dict(job.result or {})
    intelligence = dict(result.get("intelligence") or {})
    return dict(intelligence.get("provider") or {})


def _actual_provider_cost(job: JobRun) -> int:
    provider = _provider_metadata(job)
    if provider.get("provider_execution") is not True:
        return 0
    usage = dict(provider.get("usage") or {})
    return max(0, int(usage.get("cost_microusd") or 0))


def _governor_metadata(job: JobRun) -> dict[str, Any]:
    return dict((job.run_metadata or {}).get("ai_spend_governor") or {})


def _reservation_total(job: JobRun) -> int:
    reservations = dict(
        _governor_metadata(job).get("reservations_by_attempt") or {}
    )
    return sum(max(0, int(value or 0)) for value in reservations.values())


def _effective_spend(job: JobRun) -> int:
    actual = _actual_provider_cost(job)
    if job.status == "completed" and actual > 0:
        return actual
    return _reservation_total(job)


def _successful_provider_run(job: JobRun) -> bool:
    provider = _provider_metadata(job)
    return bool(
        job.status == "completed"
        and provider.get("provider_execution") is True
        and provider.get("status") == "completed"
    )


def _completed_at(job: JobRun) -> datetime | None:
    value = job.completed_at
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _created_at(job: JobRun) -> datetime:
    value = job.created_at
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _consecutive_failure_attempts(
    jobs: list[JobRun],
    *,
    agent_key: str,
) -> int:
    failures = 0
    ordered = sorted(jobs, key=_created_at, reverse=True)

    for job in ordered:
        if _agent_key(job) != agent_key:
            continue

        if _successful_provider_run(job):
            break

        reservations = dict(
            _governor_metadata(job).get("reservations_by_attempt") or {}
        )
        if not reservations:
            continue

        # A completed governor skip after failed paid attempts must not erase
        # those failures. Each reserved attempt is counted conservatively.
        if job.error_message or job.status in {
            "failed",
            "scheduled",
            "running",
            "completed",
        }:
            failures += max(1, len(reservations))

    return failures


def build_agent_spend_snapshot(
    jobs: list[JobRun],
    *,
    agent_key: str,
    now: datetime,
) -> AgentSpendSnapshot:
    now_utc = now.astimezone(UTC)
    day_start = now_utc.replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )
    month_start = day_start.replace(day=1)

    global_daily = 0
    global_monthly = 0
    agent_daily = 0

    for job in jobs:
        created_at = _created_at(job)
        spend = _effective_spend(job)

        if created_at >= month_start:
            global_monthly += spend

        if created_at >= day_start:
            global_daily += spend
            if _agent_key(job) == agent_key:
                agent_daily += spend

    successful = [
        job
        for job in jobs
        if _agent_key(job) == agent_key
        and _successful_provider_run(job)
        and _completed_at(job) is not None
    ]
    successful.sort(
        key=lambda item: _completed_at(item) or month_start,
        reverse=True,
    )

    last_success = successful[0] if successful else None
    seconds_since_last_success: int | None = None
    last_fingerprint: str | None = None

    if last_success is not None:
        completed_at = _completed_at(last_success)
        if completed_at is not None:
            seconds_since_last_success = max(
                0,
                int((now_utc - completed_at).total_seconds()),
            )
        last_fingerprint = str(
            _governor_metadata(last_success).get(
                "evidence_fingerprint"
            )
            or ""
        ).strip() or None

    return AgentSpendSnapshot(
        global_daily_spend_microusd=global_daily,
        global_monthly_spend_microusd=global_monthly,
        agent_daily_spend_microusd=agent_daily,
        consecutive_failures=_consecutive_failure_attempts(
            jobs,
            agent_key=agent_key,
        ),
        seconds_since_last_success=seconds_since_last_success,
        last_success_evidence_fingerprint=last_fingerprint,
    )


def decide_agent_spend_policy(
    *,
    estimated_run_cost_microusd: int,
    evidence_fingerprint: str,
    snapshot: AgentSpendSnapshot,
    manual_override: bool,
) -> AgentSpendDecision:
    settings = get_settings()

    limits: dict[str, int | bool] = {
        "global_daily_budget_microusd": (
            settings.ai_agent_global_daily_budget_microusd
        ),
        "global_monthly_budget_microusd": (
            settings.ai_agent_global_monthly_budget_microusd
        ),
        "per_agent_daily_budget_microusd": (
            settings.ai_agent_per_agent_daily_budget_microusd
        ),
        "min_paid_run_interval_seconds": (
            settings.ai_agent_min_paid_run_interval_seconds
        ),
        "skip_unchanged_evidence": (
            settings.ai_agent_skip_unchanged_evidence
        ),
        "circuit_breaker_failures": (
            settings.ai_agent_circuit_breaker_failures
        ),
    }

    reason = "allowed"
    allowed = True

    if not settings.ai_agent_spend_governor_enabled:
        allowed = False
        reason = "spend_governor_disabled"
    elif (
        snapshot.global_daily_spend_microusd
        + estimated_run_cost_microusd
        > settings.ai_agent_global_daily_budget_microusd
    ):
        allowed = False
        reason = "global_daily_budget_exceeded"
    elif (
        snapshot.global_monthly_spend_microusd
        + estimated_run_cost_microusd
        > settings.ai_agent_global_monthly_budget_microusd
    ):
        allowed = False
        reason = "global_monthly_budget_exceeded"
    elif (
        snapshot.agent_daily_spend_microusd
        + estimated_run_cost_microusd
        > settings.ai_agent_per_agent_daily_budget_microusd
    ):
        allowed = False
        reason = "per_agent_daily_budget_exceeded"
    elif (
        not manual_override
        and snapshot.consecutive_failures
        >= settings.ai_agent_circuit_breaker_failures
    ):
        allowed = False
        reason = "circuit_breaker_open"
    elif (
        not manual_override
        and snapshot.seconds_since_last_success is not None
        and snapshot.seconds_since_last_success
        < settings.ai_agent_min_paid_run_interval_seconds
    ):
        allowed = False
        reason = "cooldown_active"
    elif (
        not manual_override
        and settings.ai_agent_skip_unchanged_evidence
        and snapshot.last_success_evidence_fingerprint
        == evidence_fingerprint
    ):
        allowed = False
        reason = "unchanged_evidence"

    return AgentSpendDecision(
        allowed=allowed,
        reason=reason,
        evidence_fingerprint=evidence_fingerprint,
        estimated_run_cost_microusd=estimated_run_cost_microusd,
        manual_override=manual_override,
        snapshot=snapshot,
        limits=limits,
    )


def evaluate_agent_spend_policy(
    db: Session,
    *,
    tenant_id: str,
    job_id: str,
    agent_key: str,
    evidence: dict[str, Any],
    estimated_run_cost_microusd: int,
) -> AgentSpendDecision:
    settings = get_settings()
    current_job = db.get(JobRun, job_id)
    if current_job is None:
        raise RuntimeError("Agent spend governor could not find the current job")

    manual_override = bool(
        (current_job.run_metadata or {}).get(
            "ai_spend_manual_override"
        )
    )

    now = datetime.now(UTC)
    month_start = now.replace(
        day=1,
        hour=0,
        minute=0,
        second=0,
        microsecond=0,
    )

    jobs = list(
        db.scalars(
            select(JobRun)
            .where(
                JobRun.tenant_id == tenant_id,
                JobRun.handler_key.in_(("internal.agent_operational_review",
                    "internal.companion_static_project")),
                JobRun.created_at >= month_start,
            )
            .order_by(JobRun.created_at.desc())
        ).all()
    )

    fingerprint = stable_evidence_fingerprint(evidence)
    snapshot = build_agent_spend_snapshot(
        jobs,
        agent_key=agent_key,
        now=now,
    )

    # Keep the spend governor fail-closed even when settings are unexpectedly
    # altered at runtime.
    if (
        settings.ai_agent_provider_execution_enabled
        and not settings.ai_agent_spend_governor_enabled
    ):
        raise RuntimeError(
            "Provider-backed agent execution cannot run without the spend governor"
        )

    return decide_agent_spend_policy(
        estimated_run_cost_microusd=estimated_run_cost_microusd,
        evidence_fingerprint=fingerprint,
        snapshot=snapshot,
        manual_override=manual_override,
    )


def persist_agent_spend_decision(
    db: Session,
    *,
    tenant_id: str,
    actor_user_id: str | None,
    job_id: str,
    agent_key: str,
    job_attempt: int,
    decision: AgentSpendDecision,
    reserve: bool,
) -> None:
    job = db.get(JobRun, job_id)
    if job is None:
        raise RuntimeError("Agent spend governor could not persist the current job")

    run_metadata = dict(job.run_metadata or {})
    governor = dict(
        run_metadata.get("ai_spend_governor") or {}
    )

    governor.update(decision.public_metadata())
    governor["reservation_recorded"] = bool(reserve)

    reservations = dict(
        governor.get("reservations_by_attempt") or {}
    )
    attempt_key = str(max(1, int(job_attempt)))

    if reserve:
        reservations.setdefault(
            attempt_key,
            decision.estimated_run_cost_microusd,
        )

    governor["reservations_by_attempt"] = reservations
    run_metadata["ai_spend_governor"] = governor
    job.run_metadata = run_metadata

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action=(
            "ai.agent_spend_governor.reserved"
            if reserve
            else "ai.agent_spend_governor.skipped"
        ),
        resource_type="job_run",
        resource_id=job_id,
        outcome="success" if reserve else "denied",
        metadata={
            "agent_key": agent_key,
            "job_attempt": max(1, int(job_attempt)),
            "reason": decision.reason,
            "manual_override": decision.manual_override,
            "estimated_run_cost_microusd": (
                decision.estimated_run_cost_microusd
            ),
            "evidence_fingerprint": (
                decision.evidence_fingerprint
            ),
            "spend": decision.public_metadata()["spend"],
            "limits": decision.public_metadata()["limits"],
            "external_actions": False,
            "outbound_enabled": False,
        },
    )
    db.commit()
