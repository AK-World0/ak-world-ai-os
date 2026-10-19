from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AIEmployee, JobRun, JobSchedule, Tenant
from app.services.agent_quality_engine import (
    aggregate_execution_usage,
    build_agent_execution_plan,
    build_critic_input,
    build_revision_input,
    evaluate_quality_gate,
    render_plan_instruction,
)
from app.services.ai_gateway import (
    AIGatewayError,
    calculate_cost_microusd,
    ensure_ai_catalog,
    estimate_tokens,
    execute_safe_text_analysis,
    external_provider_execution_enabled,
    select_route,
)
from app.services.agent_spend_governor import (
    evaluate_agent_spend_policy,
    persist_agent_spend_decision,
)
from app.services.operating_agent_intelligence import OperatingReviewAssessment


class ProviderAgentExecutionError(RuntimeError):
    pass


def _owner_enabled_for_agent(db: Session, *, tenant_id: str, agent_key: str, job_id: str | None = None) -> bool:
    agent = db.query(AIEmployee).filter(
        AIEmployee.tenant_id == tenant_id,
        AIEmployee.agent_key == agent_key,
    ).one_or_none()
    if agent is None or not agent.is_active or agent.status in {"paused", "disabled", "inactive"}:
        return False
    if job_id is not None:
        job = db.get(JobRun, job_id)
        if job is None:
            return False
        if (job.run_metadata or {}).get("companion_plan_id"):
            # An explicit, leased owner plan authorizes this run independently of
            # recurring schedules. Never enable background schedules to run a plan.
            if (job.tenant_id != tenant_id or job.owner_type != "ai_employee"
                or job.owner_id != agent.id or job.handler_key != "internal.agent_operational_review"):
                return False
            from app.services.companion_work import companion_job_allowed
            return companion_job_allowed(db, job)
    schedules = db.query(JobSchedule).filter(
        JobSchedule.tenant_id == tenant_id,
        JobSchedule.handler_key == "internal.agent_operational_review",
    ).all()
    schedule = next(
        (item for item in schedules if str((item.job_payload or {}).get("agent_key") or "") == agent_key),
        None,
    )
    return bool(
        agent is not None
        and agent.is_active
        and agent.status not in {"paused", "disabled", "inactive"}
        and schedule is not None
        and schedule.enabled
    )


@dataclass(frozen=True)
class ProviderBackedReviewResult:
    status: str
    provider_execution: bool
    planned_ai_calls: int
    executed_ai_calls: int
    final_text: str | None
    critic_text: str | None
    quality_passed: bool | None
    quality_score: int | None
    quality_checks: dict[str, bool]
    execution_ids: tuple[str, ...]
    provider_keys: tuple[str, ...]
    model_keys: tuple[str, ...]
    usage: dict[str, int]
    estimated_max_cost_microusd: int
    governor: dict[str, Any]
    external_actions: bool = False

    def public_metadata(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "provider_execution": self.provider_execution,
            "planned_ai_calls": self.planned_ai_calls,
            "executed_ai_calls": self.executed_ai_calls,
            "final_text": self.final_text,
            "critic_text": self.critic_text,
            "quality_passed": self.quality_passed,
            "quality_score": self.quality_score,
            "quality_checks": self.quality_checks,
            "execution_ids": list(self.execution_ids),
            "provider_keys": list(self.provider_keys),
            "model_keys": list(self.model_keys),
            "usage": dict(self.usage),
            "estimated_max_cost_microusd": self.estimated_max_cost_microusd,
            "governor": dict(self.governor),
            "external_actions": False,
        }


def provider_agent_execution_enabled() -> bool:
    settings = get_settings()
    return bool(
        settings.ai_agent_provider_execution_enabled
        and external_provider_execution_enabled()
    )


def build_operating_review_prompt(
    *,
    review_type: str,
    evidence: dict[str, Any],
    assessment: OperatingReviewAssessment,
) -> str:
    safe_evidence = {
        key: value
        for key, value in evidence.items()
        if key not in {"external_ai", "outbound_enabled", "external_execution"}
    }
    specialists = assessment.plan.get("specialists") or []
    criteria = assessment.plan.get("acceptance_criteria") or []
    return (
        f"AK WORLD OPERATING REVIEW TYPE: {review_type}\n"
        f"CAPABILITY: {assessment.capability}\n"
        f"QUALITY MODE: {assessment.quality_mode}\n\n"
        "TENANT-SCOPED GOVERNED EVIDENCE:\n"
        f"{json.dumps(safe_evidence, sort_keys=True, ensure_ascii=False)}\n\n"
        "SPECIALIST TEAM:\n"
        f"{json.dumps(specialists, ensure_ascii=False)}\n\n"
        "ACCEPTANCE CRITERIA:\n"
        f"{json.dumps(criteria, ensure_ascii=False)}\n\n"
        "Produce a concise, decision-useful internal operating analysis. "
        "Separate evidence from inference. Identify priorities, risks, and recommended next actions. "
        "Do not invent facts. Do not claim that any email, message, call, payment, publication, deployment, "
        "or other external action occurred. External actions and outbound execution are disabled."
    )


def _estimate_total_run_cost(
    db: Session,
    *,
    tenant_id: str,
    prompt: str,
    planned_calls: int,
) -> int:
    policy, model, provider = select_route(
        db,
        tenant_id=tenant_id,
        task_type="text.agent_operational_review",
    )
    if not provider.external_execution:
        raise ProviderAgentExecutionError(
            "Operating-agent provider execution requires an external routed provider"
        )
    output_limit = min(policy.max_output_tokens, model.max_output_tokens)
    prompt_tokens = estimate_tokens(prompt)
    instruction_tokens = 450
    estimates: list[int] = []
    for index in range(planned_calls):
        prior_output_tokens = output_limit * index
        estimated_input_tokens = prompt_tokens + instruction_tokens + prior_output_tokens
        estimates.append(
            calculate_cost_microusd(
                input_tokens=estimated_input_tokens,
                output_tokens=output_limit,
                input_rate_per_1k=model.input_cost_microusd_per_1k,
                output_rate_per_1k=model.output_cost_microusd_per_1k,
            )
        )
    return sum(estimates)


def _require_completed(execution: Any, *, pass_name: str) -> None:
    if getattr(execution, "status", None) != "completed":
        raise ProviderAgentExecutionError(
            f"Provider-backed operating review {pass_name} did not complete successfully"
        )


def execute_provider_backed_operating_review(
    db: Session,
    *,
    tenant: Tenant,
    actor_user_id: str | None,
    job_id: str,
    job_attempt: int,
    agent_key: str,
    review_type: str,
    evidence: dict[str, Any],
    assessment: OperatingReviewAssessment,
) -> ProviderBackedReviewResult:
    planned_calls = int(assessment.plan.get("planned_ai_calls") or 0)
    zero_usage = {
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "cost_microusd": 0,
    }

    provider_enabled = provider_agent_execution_enabled()
    owner_enabled = provider_enabled and _owner_enabled_for_agent(
        db, tenant_id=tenant.id, agent_key=agent_key, job_id=job_id
    )

    if not provider_enabled or not owner_enabled:
        return ProviderBackedReviewResult(
            status="disabled",
            provider_execution=False,
            planned_ai_calls=planned_calls,
            executed_ai_calls=0,
            final_text=None,
            critic_text=None,
            quality_passed=None,
            quality_score=None,
            quality_checks={},
            execution_ids=(),
            provider_keys=(),
            model_keys=(),
            usage=zero_usage,
            estimated_max_cost_microusd=0,
            governor={
                "allowed": False,
                "reason": "owner_disabled_or_provider_execution_disabled",
                "reservation_recorded": False,
            },
        )

    settings = get_settings()
    if planned_calls < 1:
        raise ProviderAgentExecutionError("Operating review has no planned AI calls")
    if planned_calls > settings.ai_agent_max_calls_per_run:
        raise ProviderAgentExecutionError(
            "Quality mode requires more AI calls than AI_AGENT_MAX_CALLS_PER_RUN permits"
        )

    # Preserve an already-valid external operating-agent route across catalog
    # reconciliation. Unit tests intentionally pass db=None with the gateway
    # mocked; production execution always supplies a real Session.
    _preserve_external_route = False
    _policy_before_refresh = None
    _primary_model_id_before_refresh = None
    _fallback_model_ids_before_refresh: list[str] = []
    _capability_class_before_refresh = ""
    if db is not None:
        _policy_before_refresh, _model_before_refresh, _provider_before_refresh = select_route(
            db,
            tenant_id=tenant.id,
            task_type="text.agent_operational_review",
        )
        _preserve_external_route = bool(_provider_before_refresh.external_execution)
        if _preserve_external_route:
            _primary_model_id_before_refresh = _model_before_refresh.id
            _fallback_model_ids_before_refresh = list(
                _policy_before_refresh.fallback_model_ids or []
            )
            _capability_class_before_refresh = _policy_before_refresh.capability_class

    ensure_ai_catalog(db, tenant)

    if _preserve_external_route and _policy_before_refresh is not None:
        _policy_before_refresh.primary_model_id = _primary_model_id_before_refresh
        _policy_before_refresh.fallback_model_ids = _fallback_model_ids_before_refresh
        _policy_before_refresh.capability_class = _capability_class_before_refresh
        db.flush()
    prompt = build_operating_review_prompt(
        review_type=review_type,
        evidence=evidence,
        assessment=assessment,
    )
    estimated_max_cost = _estimate_total_run_cost(
        db,
        tenant_id=tenant.id,
        prompt=prompt,
        planned_calls=planned_calls,
    )
    if estimated_max_cost > settings.ai_agent_max_total_cost_microusd:
        raise ProviderAgentExecutionError(
            "Estimated provider-backed agent run cost exceeds AI_AGENT_MAX_TOTAL_COST_MICROUSD"
        )

    try:
        governor_decision = evaluate_agent_spend_policy(
            db,
            tenant_id=tenant.id,
            job_id=job_id,
            agent_key=agent_key,
            evidence=evidence,
            estimated_run_cost_microusd=estimated_max_cost,
        )
        persist_agent_spend_decision(
            db,
            tenant_id=tenant.id,
            actor_user_id=actor_user_id,
            job_id=job_id,
            agent_key=agent_key,
            job_attempt=job_attempt,
            decision=governor_decision,
            reserve=governor_decision.allowed,
        )
    except Exception as exc:
        raise ProviderAgentExecutionError(
            f"Agent spend governor failed closed: {exc}"
        ) from exc

    governor_metadata = {
        **governor_decision.public_metadata(),
        "reservation_recorded": governor_decision.allowed,
    }

    if not governor_decision.allowed:
        return ProviderBackedReviewResult(
            status="governor_skipped",
            provider_execution=False,
            planned_ai_calls=planned_calls,
            executed_ai_calls=0,
            final_text=None,
            critic_text=None,
            quality_passed=None,
            quality_score=None,
            quality_checks={},
            execution_ids=(),
            provider_keys=(),
            model_keys=(),
            usage=zero_usage,
            estimated_max_cost_microusd=estimated_max_cost,
            governor=governor_metadata,
        )

    plan = build_agent_execution_plan(
        capability=assessment.capability,
        quality_mode=assessment.quality_mode,
        input_text=prompt,
    )
    executions: list[Any] = []
    provider_keys: list[str] = []
    model_keys: list[str] = []

    def run_pass(*, pass_name: str, input_text: str, instruction: str) -> Any:
        if db is not None:
            from app.services.companion_work import companion_job_allowed
            job=db.get(JobRun,job_id)
            if job is not None and not companion_job_allowed(db,job):
                raise ProviderAgentExecutionError("Companion plan stopped or authorization revoked")
        try:
            execution, model, provider = execute_safe_text_analysis(
                db,
                tenant_id=tenant.id,
                user_id=actor_user_id,
                task_type="text.agent_operational_review",
                input_text=input_text,
                instruction=instruction,
                idempotency_key=(
                    f"operating-agent:{job_id}:attempt:{max(1, int(job_attempt))}:{pass_name}"
                ),
                max_output_tokens=700,
                request_metadata={
                    "job_id": job_id,
                    "agent_key": agent_key,
                    "review_type": review_type,
                    "quality_mode": assessment.quality_mode,
                    "pass_name": pass_name,
                    "spend_governor_reason": governor_decision.reason,
                    "spend_governor_evidence_fingerprint": (
                        governor_decision.evidence_fingerprint
                    ),
                    "spend_governor_estimated_run_cost_microusd": (
                        estimated_max_cost
                    ),
                    "external_actions": False,
                    "outbound_enabled": False,
                },
            )
        except AIGatewayError as exc:
            raise ProviderAgentExecutionError(str(exc)) from exc
        _require_completed(execution, pass_name=pass_name)
        executions.append(execution)
        provider_keys.append(provider.provider_key)
        model_keys.append(model.model_key)
        usage = aggregate_execution_usage(executions)
        if usage["cost_microusd"] > settings.ai_agent_max_total_cost_microusd:
            raise ProviderAgentExecutionError(
                "Actual provider-backed agent run cost exceeded AI_AGENT_MAX_TOTAL_COST_MICROUSD"
            )
        return execution

    draft_execution = run_pass(
        pass_name="draft",
        input_text=prompt,
        instruction=(
            "Create the first expert operating analysis."
            + render_plan_instruction(plan)
            + " External actions are disabled."
        ),
    )
    draft = str(draft_execution.output_text or "")

    critique = ""
    if planned_calls >= 2:
        critic_execution = run_pass(
            pass_name="critic",
            input_text=build_critic_input(
                user_request=prompt,
                draft=draft,
                plan=plan,
            ),
            instruction=(
                "Act as an independent AK World Quality Critic. "
                "Identify material omissions, unsupported claims, weak prioritization, and governance violations. "
                "Do not perform or claim external actions."
            ),
        )
        critique = str(critic_execution.output_text or "")

    final_text = draft
    if planned_calls >= 3:
        revision_execution = run_pass(
            pass_name="revision",
            input_text=build_revision_input(
                user_request=prompt,
                draft=draft,
                critique=critique,
                plan=plan,
            ),
            instruction=(
                "Produce the corrected final internal operating analysis only. "
                "Resolve the independent critique and preserve evidence boundaries. "
                "No external actions or outbound execution are allowed."
            ),
        )
        final_text = str(revision_execution.output_text or "")

    gate = evaluate_quality_gate(
        output_text=final_text,
        capability=assessment.capability,
        execution_scope="provider_backed_text_reasoning_no_external_actions",
    )
    quality_checks = dict(gate.checks)
    if planned_calls >= 2:
        quality_checks["independent_critique_present"] = len(critique.strip()) >= 80
    if planned_calls >= 3:
        quality_checks["self_correction_completed"] = (
            len(final_text.strip()) >= 80 and final_text.strip() != draft.strip()
        )
    quality_score = round(
        100
        * sum(1 for value in quality_checks.values() if value)
        / len(quality_checks)
    )
    quality_passed = all(quality_checks.values())
    if not quality_passed:
        failed = [key for key, value in quality_checks.items() if not value]
        raise ProviderAgentExecutionError(
            "Provider-backed operating review quality gate failed: " + ", ".join(failed)
        )

    usage = aggregate_execution_usage(executions)
    return ProviderBackedReviewResult(
        status="completed",
        provider_execution=True,
        planned_ai_calls=planned_calls,
        executed_ai_calls=len(executions),
        final_text=final_text,
        critic_text=critique or None,
        quality_passed=quality_passed,
        quality_score=quality_score,
        quality_checks=quality_checks,
        execution_ids=tuple(str(item.id) for item in executions),
        provider_keys=tuple(dict.fromkeys(provider_keys)),
        model_keys=tuple(dict.fromkeys(model_keys)),
        usage=usage,
        estimated_max_cost_microusd=estimated_max_cost,
        governor=governor_metadata,
    )


