from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.agent_quality_engine import build_agent_execution_plan, public_plan_metadata


@dataclass(frozen=True)
class OperatingReviewProfile:
    capability: str
    quality_mode: str
    required_evidence: tuple[str, ...]


@dataclass(frozen=True)
class OperatingReviewAssessment:
    review_type: str
    capability: str
    quality_mode: str
    passed: bool
    score: int
    checks: dict[str, bool]
    plan: dict[str, Any]
    recommendations: tuple[str, ...]
    execution_mode: str = "deterministic_evidence_quality_gate"


_PROFILES: dict[str, OperatingReviewProfile] = {
    "operations": OperatingReviewProfile(
        capability="company_ops",
        quality_mode="balanced",
        required_evidence=("projects", "tasks", "pending_approvals", "active_jobs"),
    ),
    "lead_research": OperatingReviewProfile(
        capability="research",
        quality_mode="max",
        required_evidence=("revenue_signals", "leads", "brain_sources"),
    ),
    "sales_crm": OperatingReviewProfile(
        capability="company_ops",
        quality_mode="balanced",
        required_evidence=("accounts", "opportunities", "followups", "proposals"),
    ),
    "email_calendar": OperatingReviewProfile(
        capability="company_ops",
        quality_mode="balanced",
        required_evidence=("conversations", "upcoming_calendar_events"),
    ),
    "daily_reporting": OperatingReviewProfile(
        capability="company_ops",
        quality_mode="max",
        required_evidence=(
            "ai_employees",
            "projects",
            "tasks",
            "leads",
            "opportunities",
            "pending_approvals",
            "audit_events",
        ),
    ),
}


def review_profile(review_type: str) -> OperatingReviewProfile:
    normalized = review_type.strip().lower()
    profile = _PROFILES.get(normalized)
    if profile is None:
        raise ValueError(f"Unsupported operating review type: {review_type}")
    return profile


def default_quality_mode(review_type: str) -> str:
    return review_profile(review_type).quality_mode


def _non_negative_number(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _recommendations(review_type: str, evidence: dict[str, Any]) -> tuple[str, ...]:
    actions: list[str] = []

    if review_type == "operations":
        if int(evidence.get("pending_approvals") or 0) > 0:
            actions.append("Review pending approvals and unblock only policy-compliant work.")
        if int(evidence.get("active_jobs") or 0) > 0:
            actions.append("Monitor active jobs for retries, stalls, and failed completion evidence.")
        if int(evidence.get("tasks") or 0) > 0:
            actions.append("Prioritize open operational work using project impact and risk.")

    elif review_type == "lead_research":
        if int(evidence.get("leads") or 0) == 0:
            actions.append("Prepare the lead-research pipeline for provider-backed discovery once live research is enabled.")
        if int(evidence.get("brain_sources") or 0) > 0:
            actions.append("Use governed Company Brain sources as internal context for future lead qualification.")
        actions.append("Require verified evidence before any lead is marked outreach-ready.")

    elif review_type == "sales_crm":
        if int(evidence.get("followups") or 0) > 0:
            actions.append("Prioritize due follow-ups by opportunity value, urgency, and client stage.")
        if int(evidence.get("opportunities") or 0) > 0:
            actions.append("Review opportunity health and surface stalled deals for human attention.")
        actions.append("Keep all outbound contact approval-gated until outbound execution is enabled.")

    elif review_type == "email_calendar":
        if int(evidence.get("conversations") or 0) > 0:
            actions.append("Surface conversations that require human response or internal escalation.")
        if int(evidence.get("upcoming_calendar_events") or 0) > 0:
            actions.append("Prepare meeting context from read-only synchronized calendar evidence.")
        actions.append("Preserve read-only connector boundaries until write permissions are explicitly activated.")

    elif review_type == "daily_reporting":
        actions.append("Summarize exceptions, risks, approvals, and revenue movement for owner review.")
        if int(evidence.get("pending_approvals") or 0) > 0:
            actions.append("Highlight pending approvals as explicit decision items.")
        if int(evidence.get("opportunities") or 0) > 0:
            actions.append("Include material opportunity movement in the executive briefing.")

    return tuple(actions[:4])


def assess_operating_review(
    *,
    review_type: str,
    evidence: dict[str, Any],
    quality_mode: str | None = None,
) -> OperatingReviewAssessment:
    normalized = review_type.strip().lower()
    profile = review_profile(normalized)
    mode = (quality_mode or profile.quality_mode).strip().lower()
    if mode not in {"fast", "balanced", "max"}:
        raise ValueError(f"Unsupported quality mode: {quality_mode}")

    request_text = (
        f"Perform the governed AK World {normalized.replace('_', ' ')} operating review. "
        f"Use tenant-scoped internal evidence only. Required evidence fields: "
        f"{', '.join(profile.required_evidence)}. "
        "External execution and outbound actions are disabled."
    )
    plan = build_agent_execution_plan(
        capability=profile.capability,
        quality_mode=mode,
        input_text=request_text,
    )

    checks: dict[str, bool] = {
        "known_review_profile": True,
        "required_evidence_present": all(key in evidence for key in profile.required_evidence),
        "evidence_counts_valid": all(
            _non_negative_number(evidence.get(key))
            for key in profile.required_evidence
            if key in evidence
        ),
        "external_execution_disabled": evidence.get("external_execution") is False,
        "external_ai_not_claimed": evidence.get("external_ai") is False,
        "outbound_disabled": evidence.get("outbound_enabled") is False,
        "quality_plan_ready": bool(plan.specialists and plan.acceptance_criteria),
    }
    score = round(100 * sum(1 for value in checks.values() if value) / len(checks))

    return OperatingReviewAssessment(
        review_type=normalized,
        capability=profile.capability,
        quality_mode=mode,
        passed=all(checks.values()),
        score=score,
        checks=checks,
        plan={
            **public_plan_metadata(plan),
            "planned_ai_calls": plan.expected_ai_calls,
            "executed_ai_calls": 0,
            "provider_execution": False,
            "external_actions": False,
        },
        recommendations=_recommendations(normalized, evidence),
    )


def update_agent_quality_kpis(
    *,
    current_kpis: dict[str, Any] | None,
    current_success_rate: int | None,
    assessment: OperatingReviewAssessment,
    provider_execution: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], int]:
    kpis = dict(current_kpis or {})
    provider = dict(provider_execution or {})
    provider_executed = provider.get("provider_execution") is True
    provider_passed = provider.get("quality_passed")
    provider_score_raw = provider.get("quality_score")
    provider_score = (
        max(0, min(100, int(provider_score_raw)))
        if provider_executed and provider_score_raw is not None
        else None
    )
    effective_score = (
        min(assessment.score, provider_score)
        if provider_score is not None
        else assessment.score
    )
    effective_passed = bool(
        assessment.passed
        and (provider_passed is not False)
    )

    samples = max(0, int(kpis.get("quality_samples") or 0))
    previous = max(0, min(100, int(current_success_rate or 0)))
    rolling_score = effective_score if samples == 0 else round(
        ((previous * samples) + effective_score) / (samples + 1)
    )

    kpis.update(
        {
            "intelligence_engine": "agent_quality_engine_v2_provider_ready",
            "quality_engine_connected": True,
            "quality_mode": assessment.quality_mode,
            "quality_samples": samples + 1,
            "last_quality_score": effective_score,
            "last_deterministic_quality_score": assessment.score,
            "last_provider_quality_score": provider_score,
            "last_quality_passed": effective_passed,
            "last_intelligence_capability": assessment.capability,
            "last_execution_mode": (
                "provider_backed_quality_pipeline"
                if provider_executed
                else assessment.execution_mode
            ),
            "planned_ai_calls": int(assessment.plan["planned_ai_calls"]),
            "executed_ai_calls": int(provider.get("executed_ai_calls") or 0),
            "external_ai_connected": provider_executed,
            "provider_execution_status": str(provider.get("status") or "disabled"),
            "provider_keys": list(provider.get("provider_keys") or []),
            "model_keys": list(provider.get("model_keys") or []),
            "last_ai_cost_microusd": int(
                (provider.get("usage") or {}).get("cost_microusd") or 0
            ),
            "outbound_enabled": False,
        }
    )
    return kpis, rolling_score
