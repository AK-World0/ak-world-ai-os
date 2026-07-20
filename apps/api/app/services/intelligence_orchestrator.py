from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.models import AIExecution
from app.services.agent_quality_engine import (
    aggregate_execution_usage,
    build_agent_execution_plan,
    build_critic_input,
    build_revision_input,
    evaluate_quality_gate,
    public_plan_metadata,
    render_plan_instruction,
)
from app.services.ai_gateway import execute_safe_text_analysis


@dataclass(frozen=True)
class IntelligenceResult:
    capability: str
    execution_scope: str
    final_execution: AIExecution
    quality_passes: int
    usage: dict[str, int]
    metadata: dict[str, Any]


_CAPABILITY_HINTS: dict[str, tuple[str, ...]] = {
    "website_builder": (
        "website", "web site", "ecommerce", "e-commerce", "shopify", "woocommerce",
        "landing page", "online store", "web design", "वेबसाइट", "ویب سائٹ", "ویبsite",
    ),
    "software_builder": (
        "software", "saas", "application", "app build", "codebase", "backend", "frontend",
        "api build", "mobile app", "सॉफ्टवेयर", "سافٹ ویئر",
    ),
    "video": ("video", "reel", "short film", "animation", "वीडियो", "ویڈیو"),
    "image": ("image", "poster", "banner", "logo", "graphic", "تصویر", "पोस्टर"),
    "voice": ("voice", "call", "speech", "phone agent", "آواز", "कॉल"),
    "research": ("research", "find latest", "market research", "competitor", "trend", "تحقیق", "रिसर्च"),
    "company_ops": ("crm", "lead", "sales", "company", "employee", "operations", "client", "workflow"),
}


def detect_capability(text: str, requested: str) -> str:
    if requested != "auto":
        return requested
    normalized = text.casefold()
    for capability, hints in _CAPABILITY_HINTS.items():
        if any(hint.casefold() in normalized for hint in hints):
            return capability
    return "chat"


def execution_scope_for(capability: str) -> str:
    if capability in {"chat", "company_ops"}:
        return "text_response"
    if capability == "research":
        return "research_planning_until_live_search_provider"
    if capability in {"website_builder", "software_builder"}:
        return "builder_planning_until_isolated_build_runtime"
    if capability in {"image", "video", "voice"}:
        return "media_planning_until_capability_provider"
    return "text_response"


def _instruction(capability: str, quality_mode: str) -> str:
    base = (
        "You are AK World Intelligence. Understand the user's language automatically and answer in the same language unless they request another. "
        "Be accurate, complete, practical, and explicit about any capability that is not actually connected. Never pretend an external action, live web search, media render, build, test, or deployment happened when it did not."
    )
    capability_rules = {
        "chat": "Solve the request directly with strong reasoning and a concise professional answer.",
        "company_ops": "Act as a senior business operating-system strategist. Produce an actionable, measurable operating response with owners, controls, and next actions where useful.",
        "research": "Create a rigorous research plan and analytical answer from available model knowledge only. Clearly state that live web research requires a connected search provider.",
        "website_builder": "Act as a senior product designer, UX architect, and web engineer. Produce a professional website build specification, information architecture, visual direction, component plan, responsive behavior, data/integration needs, QA plan, and implementation sequence. Do not claim code was built or deployed.",
        "software_builder": "Act as a principal software architect and senior engineer. Produce an implementation-ready software architecture, modules, data model, APIs, security, testing, deployment plan, and build sequence. Do not claim a repository was modified or code executed.",
        "image": "Act as a senior creative director. Produce an implementation-ready image/design brief, composition, typography, brand, asset, and quality-control specification. Do not claim an image was rendered.",
        "video": "Act as a senior video director. Produce an implementation-ready concept, script, shot list, storyboard, voice, subtitle, edit, render, and publishing specification. Do not claim a video was rendered.",
        "voice": "Act as a senior conversational voice-system designer. Produce a safe call/voice flow, prompts, escalation rules, booking logic, and quality criteria. Do not claim a call was placed.",
    }
    quality = {
        "fast": "Prefer speed and directness while preserving correctness.",
        "balanced": "Check completeness, edge cases, and practical implementation quality before finalizing.",
        "max": "Aim for expert-level completeness, use independent critique, and correct weak assumptions before finalizing.",
    }
    return f"{base} {capability_rules[capability]} {quality[quality_mode]}"


def execute_intelligence_command(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    input_text: str,
    requested_capability: str,
    quality_mode: str,
    idempotency_key: str | None,
    request_metadata: dict[str, Any] | None = None,
) -> IntelligenceResult:
    capability = detect_capability(input_text, requested_capability)
    scope = execution_scope_for(capability)
    plan = build_agent_execution_plan(
        capability=capability,
        quality_mode=quality_mode,
        input_text=input_text,
    )
    instruction = _instruction(capability, quality_mode) + render_plan_instruction(plan)

    primary, _, _ = execute_safe_text_analysis(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        task_type="text.safe_analysis",
        input_text=input_text,
        instruction=instruction,
        idempotency_key=idempotency_key,
        max_output_tokens=700 if quality_mode == "fast" else 1000,
        request_metadata={
            **(request_metadata or {}),
            "gateway": "ak-world-intelligence-v2",
            "capability": capability,
            "quality_mode": quality_mode,
            "execution_scope": scope,
            "agent_orchestration": True,
            "agent_plan": public_plan_metadata(plan),
            "quality_stage": "specialist_synthesis",
            "provider_hidden_from_public_response": True,
        },
    )

    executions: list[AIExecution] = [primary]
    final_execution = primary
    stage_ids: dict[str, str] = {"specialist_synthesis": primary.id}

    if quality_mode == "balanced" and primary.status == "completed" and primary.output_text:
        review_input = (
            f"ORIGINAL USER REQUEST:\n{input_text}\n\n"
            f"FIRST-PASS DRAFT:\n{primary.output_text}\n\n"
            "Return a corrected final answer only. Preserve the user's language. Independently check the specialist plan and acceptance criteria, "
            "remove unsupported claims, fix material omissions, improve professional quality, and keep all capability boundaries truthful."
        )
        review, _, _ = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type="text.safe_analysis",
            input_text=review_input,
            instruction=(
                "Act as an independent AK World Quality Judge and senior reviewer. "
                "Produce the improved final answer, not a review report."
                + render_plan_instruction(plan)
            ),
            idempotency_key=f"{idempotency_key}:quality" if idempotency_key else None,
            max_output_tokens=1000,
            request_metadata={
                **(request_metadata or {}),
                "gateway": "ak-world-intelligence-v2",
                "capability": capability,
                "quality_mode": quality_mode,
                "quality_stage": "independent_review_and_revision",
                "parent_execution_id": primary.id,
                "provider_hidden_from_public_response": True,
            },
        )
        executions.append(review)
        final_execution = review
        stage_ids["independent_review_and_revision"] = review.id

    if quality_mode == "max" and primary.status == "completed" and primary.output_text:
        critic, _, _ = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type="text.safe_analysis",
            input_text=build_critic_input(
                user_request=input_text,
                draft=primary.output_text,
                plan=plan,
            ),
            instruction=(
                "Act as a strict independent AK World Quality Judge. Review the work against the supplied criteria. "
                "Find material omissions, unsupported claims, weak reasoning, execution-boundary violations, and professional-quality problems. "
                "Return only an actionable critique for the final expert."
            ),
            idempotency_key=f"{idempotency_key}:critic" if idempotency_key else None,
            max_output_tokens=700,
            request_metadata={
                **(request_metadata or {}),
                "gateway": "ak-world-intelligence-v2",
                "capability": capability,
                "quality_mode": quality_mode,
                "quality_stage": "independent_critic",
                "parent_execution_id": primary.id,
                "provider_hidden_from_public_response": True,
            },
        )
        executions.append(critic)
        stage_ids["independent_critic"] = critic.id

        if critic.status == "completed" and critic.output_text:
            revision, _, _ = execute_safe_text_analysis(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type="text.safe_analysis",
                input_text=build_revision_input(
                    user_request=input_text,
                    draft=primary.output_text,
                    critique=critic.output_text,
                    plan=plan,
                ),
                instruction=(
                    "Act as the final AK World senior specialist. Produce only the corrected final work product. "
                    "Resolve the independent critique, satisfy the acceptance criteria, preserve the user's language, "
                    "and never claim an external action happened unless the connected runtime actually performed it."
                    + render_plan_instruction(plan)
                ),
                idempotency_key=f"{idempotency_key}:final" if idempotency_key else None,
                max_output_tokens=1000,
                request_metadata={
                    **(request_metadata or {}),
                    "gateway": "ak-world-intelligence-v2",
                    "capability": capability,
                    "quality_mode": quality_mode,
                    "quality_stage": "self_correction_final",
                    "parent_execution_id": primary.id,
                    "critic_execution_id": critic.id,
                    "provider_hidden_from_public_response": True,
                },
            )
            executions.append(revision)
            final_execution = revision
            stage_ids["self_correction_final"] = revision.id

    gate = evaluate_quality_gate(
        output_text=final_execution.output_text,
        capability=capability,
        execution_scope=scope,
    )
    usage = aggregate_execution_usage(executions)

    return IntelligenceResult(
        capability=capability,
        execution_scope=scope,
        final_execution=final_execution,
        quality_passes=len(executions),
        usage=usage,
        metadata={
            "pipeline_version": "ak-world-intelligence-v2",
            "first_pass_execution_id": primary.id,
            "final_execution_id": final_execution.id,
            "execution_stage_ids": stage_ids,
            "provider_abstraction": "AK World Intelligence",
            "live_external_actions": False,
            "capability_provider_required": scope not in {"text_response"},
            "agent_orchestration": public_plan_metadata(plan),
            "quality_gate": {
                "passed": gate.passed,
                "score": gate.score,
                "checks": gate.checks,
            },
            "self_correction_used": quality_mode == "max" and len(executions) >= 3,
            "usage_includes_all_quality_passes": True,
        },
    )
