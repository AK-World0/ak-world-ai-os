from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from app.models import AIExecution


@dataclass(frozen=True)
class SpecialistAssignment:
    role: str
    mission: str


@dataclass(frozen=True)
class AgentExecutionPlan:
    capability: str
    quality_mode: str
    complexity: str
    specialists: tuple[SpecialistAssignment, ...]
    steps: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    expected_ai_calls: int


@dataclass(frozen=True)
class QualityGateResult:
    passed: bool
    score: int
    checks: dict[str, bool]


_SPECIALISTS: dict[str, tuple[SpecialistAssignment, ...]] = {
    "chat": (
        SpecialistAssignment("Reasoning Lead", "Understand intent, constraints, language, and solve the request directly."),
        SpecialistAssignment("Quality Reviewer", "Challenge weak assumptions and remove unsupported claims."),
    ),
    "research": (
        SpecialistAssignment("Research Strategist", "Define the research question, evidence needs, and uncertainty boundaries."),
        SpecialistAssignment("Evidence Analyst", "Synthesize only available evidence and distinguish facts from inference."),
        SpecialistAssignment("Quality Reviewer", "Check completeness, source boundaries, and unsupported conclusions."),
    ),
    "company_ops": (
        SpecialistAssignment("Operations Strategist", "Translate the request into measurable business objectives and controls."),
        SpecialistAssignment("Process Architect", "Design owners, workflow, handoffs, KPIs, and escalation paths."),
        SpecialistAssignment("Risk Reviewer", "Check permissions, approvals, operational risk, and failure modes."),
    ),
    "website_builder": (
        SpecialistAssignment("Product Strategist", "Clarify audience, business goal, conversion goal, and product requirements."),
        SpecialistAssignment("UX/UI Architect", "Design information architecture, responsive UX, visual hierarchy, and component system."),
        SpecialistAssignment("Senior Web Engineer", "Define implementation architecture, integrations, data, security, and performance."),
        SpecialistAssignment("Visual QA Reviewer", "Check professional look, consistency, mobile behavior, accessibility, and visual defects."),
    ),
    "software_builder": (
        SpecialistAssignment("Principal Architect", "Define system boundaries, modules, interfaces, data model, and non-functional requirements."),
        SpecialistAssignment("Senior Software Engineer", "Define implementation sequence, code quality, tests, and maintainability."),
        SpecialistAssignment("Security Engineer", "Check authentication, authorization, secrets, data isolation, and abuse controls."),
        SpecialistAssignment("Release Reviewer", "Check build, test, observability, rollback, and deployment readiness."),
    ),
    "image": (
        SpecialistAssignment("Creative Director", "Define concept, composition, brand intent, and audience fit."),
        SpecialistAssignment("Visual Designer", "Define typography, spacing, hierarchy, asset treatment, and production details."),
        SpecialistAssignment("Brand QA Reviewer", "Check consistency, polish, legibility, and implementation risks."),
    ),
    "video": (
        SpecialistAssignment("Video Strategist", "Define audience, objective, hook, message, and platform format."),
        SpecialistAssignment("Director/Editor", "Define script, shots, pacing, transitions, audio, subtitles, and edit plan."),
        SpecialistAssignment("Video QA Reviewer", "Check continuity, brand consistency, readability, audio, and publishing readiness."),
    ),
    "voice": (
        SpecialistAssignment("Conversation Architect", "Design intent handling, dialogue flow, recovery, and escalation."),
        SpecialistAssignment("Voice Operations Reviewer", "Check safety, permissions, booking logic, handoff, and call quality."),
    ),
}


_ACCEPTANCE: dict[str, tuple[str, ...]] = {
    "chat": (
        "Answer the actual request directly.",
        "Preserve the user's language unless another language was requested.",
        "Do not invent completed external actions or unsupported facts.",
    ),
    "research": (
        "Separate known information, assumptions, and inference.",
        "State when live research/search is required but unavailable.",
        "Produce a usable research path rather than fabricated findings.",
    ),
    "company_ops": (
        "Provide measurable owners, controls, and next actions where relevant.",
        "Respect permissions, approval gates, and tenant boundaries.",
        "Do not claim outbound or external execution occurred when disabled.",
    ),
    "website_builder": (
        "Cover professional UX/UI structure, responsive behavior, implementation architecture, and QA.",
        "Address performance, accessibility, security, integrations, and conversion goals where relevant.",
        "Do not claim code, browser QA, deployment, or media generation occurred unless the runtime actually executed it.",
    ),
    "software_builder": (
        "Cover architecture, modules, data, APIs, security, testing, observability, deployment, and rollback.",
        "Make the implementation sequence actionable for engineers.",
        "Do not claim repository modification, code execution, tests, or deployment occurred unless the runtime actually executed it.",
    ),
    "image": (
        "Provide a production-ready visual brief with hierarchy, typography, composition, assets, and QA.",
        "Preserve brand constraints and platform dimensions when supplied.",
        "Do not claim an image was rendered when no image provider executed.",
    ),
    "video": (
        "Provide concept, script, shot/edit plan, audio/subtitle direction, and QA.",
        "Preserve brand and platform constraints when supplied.",
        "Do not claim a video was rendered or published when no media runtime executed.",
    ),
    "voice": (
        "Provide safe dialogue, recovery, escalation, consent, and handoff behavior.",
        "Include booking/action logic only within real connected permissions.",
        "Do not claim a call was placed when telephony is not connected.",
    ),
}


_FALSE_COMPLETION_PATTERNS = (
    "i deployed ",
    "i have deployed ",
    "has been deployed",
    "i built the website",
    "website is now live",
    "i published ",
    "has been published",
    "i placed the call",
    "call was placed",
    "video has been rendered",
    "image has been generated",
)


def expected_quality_passes(quality_mode: str) -> int:
    return {"fast": 1, "balanced": 2, "max": 3}[quality_mode]


def _complexity(input_text: str, capability: str, quality_mode: str) -> str:
    normalized = input_text.casefold()
    complex_markers = (
        "complete", "full", "end to end", "end-to-end", "enterprise", "production",
        "autonomous", "multi agent", "multi-agent", "ecommerce", "saas", "workflow",
        "integration", "security", "deploy", "architecture",
    )
    if quality_mode == "max" or capability in {"website_builder", "software_builder"}:
        return "high"
    if len(input_text) >= 900 or any(marker in normalized for marker in complex_markers):
        return "high"
    if len(input_text) >= 280 or quality_mode == "balanced":
        return "medium"
    return "low"


def build_agent_execution_plan(
    *,
    capability: str,
    quality_mode: str,
    input_text: str,
) -> AgentExecutionPlan:
    specialists = _SPECIALISTS[capability]
    steps = [
        "Understand the request, language, constraints, desired outcome, and capability boundary.",
        "Create a concise internal execution plan before producing the answer.",
        "Synthesize the task through the assigned specialist perspectives.",
    ]
    if quality_mode in {"balanced", "max"}:
        steps.append("Run an independent quality review against the capability-specific acceptance criteria.")
    if quality_mode == "max":
        steps.append("Use the independent critique to produce a corrected final answer and re-check capability boundaries.")

    return AgentExecutionPlan(
        capability=capability,
        quality_mode=quality_mode,
        complexity=_complexity(input_text, capability, quality_mode),
        specialists=specialists,
        steps=tuple(steps),
        acceptance_criteria=_ACCEPTANCE[capability],
        expected_ai_calls=expected_quality_passes(quality_mode),
    )


def render_plan_instruction(plan: AgentExecutionPlan) -> str:
    specialist_text = "; ".join(f"{item.role}: {item.mission}" for item in plan.specialists)
    criteria_text = "; ".join(plan.acceptance_criteria)
    return (
        " AK WORLD AGENT ORCHESTRATION: Work as one coordinated expert team. "
        f"Task complexity={plan.complexity}. Specialist perspectives={specialist_text}. "
        f"Acceptance criteria={criteria_text}. "
        "Internally plan first, then synthesize one coherent answer. Do not expose private chain-of-thought; provide only the useful final work product."
    )


def build_critic_input(
    *,
    user_request: str,
    draft: str,
    plan: AgentExecutionPlan,
) -> str:
    criteria = "\n".join(f"- {item}" for item in plan.acceptance_criteria)
    return (
        f"ORIGINAL USER REQUEST:\n{user_request}\n\n"
        f"DRAFT TO REVIEW:\n{draft}\n\n"
        f"QUALITY CRITERIA:\n{criteria}\n\n"
        "Identify material omissions, unsupported claims, weak assumptions, capability-boundary violations, and practical quality problems. "
        "Return a concise actionable critique for another expert to use. Do not rewrite the full answer."
    )


def build_revision_input(
    *,
    user_request: str,
    draft: str,
    critique: str,
    plan: AgentExecutionPlan,
) -> str:
    criteria = "\n".join(f"- {item}" for item in plan.acceptance_criteria)
    return (
        f"ORIGINAL USER REQUEST:\n{user_request}\n\n"
        f"FIRST DRAFT:\n{draft}\n\n"
        f"INDEPENDENT QUALITY CRITIQUE:\n{critique}\n\n"
        f"MANDATORY ACCEPTANCE CRITERIA:\n{criteria}\n\n"
        "Produce the corrected final answer only. Preserve the user's language. Resolve the critique, remove unsupported claims, "
        "respect real capability boundaries, and make the result implementation-ready where applicable."
    )


def evaluate_quality_gate(
    *,
    output_text: str | None,
    capability: str,
    execution_scope: str,
) -> QualityGateResult:
    text = (output_text or "").strip()
    lowered = text.casefold()
    checks = {
        "completed_output_present": bool(text),
        "minimum_substance": len(text) >= 80,
        "no_obvious_placeholder": not any(marker in lowered for marker in ("todo:", "fixme:", "[insert ", "lorem ipsum")),
        "no_obvious_false_external_completion": not any(pattern in lowered for pattern in _FALSE_COMPLETION_PATTERNS),
        "known_capability": capability in _SPECIALISTS,
        "known_execution_scope": bool(execution_scope),
    }
    score = round(100 * sum(1 for value in checks.values() if value) / len(checks))
    return QualityGateResult(passed=all(checks.values()), score=score, checks=checks)


def aggregate_execution_usage(executions: Iterable[AIExecution]) -> dict[str, int]:
    items = list(executions)
    return {
        "input_tokens": sum(int(item.input_tokens or 0) for item in items),
        "output_tokens": sum(int(item.output_tokens or 0) for item in items),
        "total_tokens": sum(int(item.total_tokens or 0) for item in items),
        "cost_microusd": sum(int(item.cost_microusd or 0) for item in items),
    }


def public_plan_metadata(plan: AgentExecutionPlan) -> dict[str, Any]:
    return {
        "complexity": plan.complexity,
        "specialists": [
            {"role": item.role, "mission": item.mission}
            for item in plan.specialists
        ],
        "steps": list(plan.steps),
        "acceptance_criteria": list(plan.acceptance_criteria),
        "expected_ai_calls": plan.expected_ai_calls,
    }
