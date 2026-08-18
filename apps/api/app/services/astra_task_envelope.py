from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


ExecutionTier = Literal["instant", "standard", "deep", "long_task"]


_DEEP_MODES = frozenset({
    "smart_think",
    "smart_pro",
    "research_deep",
    "coding_architect",
})

_DEEP_COMPLEXITY = frozenset({
    "high",
    "complex",
    "deep",
    "max",
    "very_high",
})

_STANDARD_COMPLEXITY = frozenset({
    "medium",
    "moderate",
    "standard",
})


@dataclass(frozen=True)
class AstraTaskEnvelope:
    tier: ExecutionTier
    domain: str
    complexity: str
    route_profile_override: str
    stream_root_answer: bool
    max_quality_attempts: int
    allow_independent_quality_judge: bool
    long_running: bool
    output_token_cap: int | None
    reason: str
    preserve_media_routing: bool = False

    def metadata(self) -> dict[str, object]:
        data: dict[str, object] = {
            "astra_execution_tier": self.tier,
            "astra_execution_domain": self.domain,
            "astra_execution_complexity": self.complexity,
            "astra_stream_root_answer": self.stream_root_answer,
            "astra_quality_attempt_budget": self.max_quality_attempts,
            "astra_independent_quality_judge_allowed":
                self.allow_independent_quality_judge,
            "astra_long_running": self.long_running,
            "astra_task_envelope_reason": self.reason,
        }

        # Attachment/image requests must keep dedicated media/vision routing.
        if (
            self.route_profile_override
            and not self.preserve_media_routing
        ):
            data["astra_route_profile_override"] = (
                self.route_profile_override
            )

        return data


def _profile_for_deep(
    *,
    mode: str,
    capability: str,
) -> str:
    if mode == "smart_pro":
        return "pro"

    if mode == "smart_think":
        return "reasoning"

    if mode.startswith("coding"):
        return "coding"

    if mode.startswith("research") or capability == "research":
        return "research"

    if mode == "business" or capability == "company_ops":
        return "business"

    if capability in {
        "software_builder",
        "website_builder",
    }:
        return "builder"

    return "smart"


def build_task_envelope(
    *,
    text: str,
    capability: str,
    mode: str,
    has_attachments: bool,
    uses_company_brain: bool,
    uses_web_context: bool,
    artifact_requested: bool,
    explicit_long_task: bool,
    correction: bool,
    has_project_context: bool,
    quality_complexity: str,
    semantic_depth_hint: str | None = None,
) -> AstraTaskEnvelope:
    """
    Decide execution depth independently from customer wording.

    Explicit artifacts, tool/context dependencies and specialist modes retain
    structural authority. Semantic response depth is primary over text-shape
    heuristics when the semantic resolver produced a usable decision.
    """

    value = " ".join(
        (
            text
            or ""
        ).split()
    )

    normalized_mode = (
        mode
        or "smart"
    ).strip().lower()

    normalized_capability = (
        capability
        or "chat"
    ).strip().lower() or "chat"

    complexity = (
        quality_complexity
        or "low"
    ).strip().lower() or "low"

    semantic_depth = str(
        semantic_depth_hint
        or "auto"
    ).strip().lower()

    if semantic_depth not in {
        "auto",
        "concise",
        "standard",
        "detailed",
    }:
        semantic_depth = "auto"

    words = len(
        value.split()
    )

    short_shape = bool(
        value
    ) and (
        len(value) <= 220
        and words <= 36
    )

    tool_context = bool(
        has_attachments
        or uses_company_brain
        or uses_web_context
    )

    if (
        explicit_long_task
        or artifact_requested
    ):
        tier: ExecutionTier = "long_task"
        reason = "explicit_artifact_or_long_task"

    # Preserve existing adaptive Think behavior whenever semantic depth
    # itself did not resolve the requested answer depth.
    elif (
        normalized_mode
        == "smart_think"
        and semantic_depth == "auto"
        and short_shape
        and complexity
        in {
            "low",
            "medium",
        }
        and not tool_context
        and not correction
        and not has_project_context
    ):
        tier = "instant"
        reason = "adaptive_think_short_turn"

    # Smart Think may use semantic concise/standard depth; other explicit deep
    # modes remain structurally deep.
    elif (
        normalized_mode
        in _DEEP_MODES
        and not (
            normalized_mode
            == "smart_think"
            and semantic_depth
            in {
                "concise",
                "standard",
            }
        )
    ):
        tier = "deep"
        reason = "explicit_deep_mode"

    elif (
        tool_context
        or correction
        or has_project_context
    ):
        tier = "standard"

        reason = (
            "semantic_requested_depth_with_context_"
            + semantic_depth
            if semantic_depth != "auto"
            else "tool_context_or_conversation_dependency"
        )

    elif semantic_depth == "detailed":
        tier = "deep"
        reason = "semantic_requested_depth_detailed"

    elif semantic_depth == "standard":
        tier = "standard"
        reason = "semantic_requested_depth_standard"

    elif (
        semantic_depth == "concise"
        and normalized_mode
        in {
            "smart",
            "smart_fast",
            "smart_think",
        }
    ):
        tier = "instant"
        reason = "semantic_requested_depth_concise"

    elif (
        normalized_mode
        in {
            "smart",
            "smart_fast",
        }
        and short_shape
    ):
        tier = "instant"
        reason = "short_interactive_turn"

    elif complexity in _DEEP_COMPLEXITY:
        tier = "deep"
        reason = "semantic_deep_work"

    elif complexity in _STANDARD_COMPLEXITY:
        tier = "standard"
        reason = "semantic_standard_work"

    else:
        tier = "standard"
        reason = "ordinary_substantive_turn"

    if tier == "instant":
        route = "fast"
        stream = True
        attempts = 1
        independent_judge = False
        token_cap: int | None = 192

    elif tier == "standard":
        fast_research_preview = bool(
            normalized_capability
            == "research"
            and normalized_mode
            in {
                "smart",
                "smart_fast",
            }
            and tool_context
        )

        route = (
            "fast"
            if (
                fast_research_preview
                or (
                    normalized_mode
                    == "smart_fast"
                    and not tool_context
                )
            )
            else "smart"
        )

        stream = True
        attempts = 2
        independent_judge = False

        token_cap = (
            700
            if fast_research_preview
            else 900
        )

    else:
        route = _profile_for_deep(
            mode=normalized_mode,
            capability=normalized_capability,
        )

        stream = False
        attempts = 3
        independent_judge = True
        token_cap = None

    return AstraTaskEnvelope(
        tier=tier,
        domain=normalized_capability,
        complexity=complexity,
        route_profile_override=route,
        stream_root_answer=stream,
        max_quality_attempts=attempts,
        allow_independent_quality_judge=independent_judge,
        long_running=(
            tier == "long_task"
        ),
        output_token_cap=token_cap,
        reason=reason,
        preserve_media_routing=has_attachments,
    )


def bounded_token_budget(
    *,
    configured_max: int,
    envelope: AstraTaskEnvelope,
    fallback: int,
) -> int:
    configured = max(
        1,
        int(
            configured_max
        ),
    )

    # Explicit semantic response-depth decisions must not be silently reduced
    # again by legacy word-count/output-shape fallback heuristics.
    if str(
        envelope.reason
        or ""
    ).startswith(
        "semantic_requested_depth"
    ):
        if envelope.output_token_cap is None:
            return configured

        return max(
            1,
            min(
                configured,
                int(
                    envelope.output_token_cap
                ),
            ),
        )

    budget = min(
        configured,
        max(
            1,
            int(
                fallback
            ),
        ),
    )

    if envelope.output_token_cap is not None:
        budget = min(
            budget,
            envelope.output_token_cap,
        )

    return max(
        1,
        budget,
    )
