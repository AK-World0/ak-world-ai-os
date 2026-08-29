from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Astra customer text/reasoning/coding traffic is intentionally restricted to
# these two owner-approved providers. Other integrations may stay configured
# for unrelated platform features (for example live voice), but they are never
# candidates for Astra customer answer generation.
ASTRA_APPROVED_PROVIDER_KEYS = frozenset({
    "agentrouter-adapter",
    "bluesminds-adapter",
})

ASTRA_LEGACY_TEXT_PROVIDER_KEYS = frozenset({
    "nara-adapter",
    "openai-adapter",
    "openai-free-adapter",
    "anthropic-adapter",
    "google-ai-adapter",
    "groq-adapter",
    "zen-adapter",
    "cloudflare-adapter",
    "openrouter-adapter",
})


@dataclass(frozen=True)
class AstraModelPreference:
    provider_key: str
    model_key: str


# Quality-first curated choices from the live model inventories discovered on
# the two approved providers. The order is intentional: the first healthy
# model wins, then the gateway falls through only within this approved set.
#
# AgentRouter's Claude/Codex transports remain the primary qualified text routes.
# BluesMinds nvidia/nemotron-3-nano-omni-30b-a3b-reasoning is a real-execution-qualified emergency
# general-text fallback behind AgentRouter. It is intentionally limited to the
# governed Fast/Smart/Reasoning/Pro/Business/Recovery profiles. Coding, Builder,
# Research, Creative, Vision and Quality Judge routing remain unchanged.
ASTRA_ROUTE_MODEL_PREFERENCES: dict[str, tuple[AstraModelPreference, ...]] = {
    "fast": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
    "smart": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
    "reasoning": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
    "pro": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
    "coding": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
    ),
    "builder": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
    ),
    "research": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
    ),
    "business": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
    "creative": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
    ),
    "vision": (
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-nano-12b-v2-vl"),
        AstraModelPreference("bluesminds-adapter", "meta/llama-3.2-11b-vision-instruct"),
    ),
    "quality_judge": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
    ),
    "recovery": (
        AstraModelPreference("agentrouter-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-5"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
    ),
}


def astra_route_profile(
    *,
    task_type: str,
    request_metadata: dict[str, Any] | None,
    has_images: bool,
) -> str:
    metadata = dict(request_metadata or {})

    override = str(
        metadata.get("astra_route_profile_override") or ""
    ).strip().lower()

    capability = str(
        metadata.get("astra_capability") or "chat"
    ).strip().lower()

    mode = str(
        metadata.get("agent_mode")
        or metadata.get("astra_agent_mode")
        or "smart"
    ).strip().lower()

    lightweight = bool(
        metadata.get("astra_lightweight_conversation")
    )

    if has_images:
        return "vision"

    # Internal QA must own its route instead of inheriting a stale/root override.
    if metadata.get("internal_quality_judge"):
        return "quality_judge"

    if (
        metadata.get("internal_quality_revision")
        or metadata.get("internal_quality_retry")
        or metadata.get("internal_numeric_verification")
    ):
        return "recovery"

    # Explicit user-selected specialist modes are immutable routing authority.
    if mode == "smart_fast":
        return "fast"
    if mode == "smart_think":
        return "reasoning"
    if mode == "smart_pro":
        return "pro"
    if mode == "business":
        return "business"
    if mode.startswith("research"):
        return "research"
    if mode.startswith("coding"):
        if override in {"coding", "builder"}:
            return override
        return "coding"

    # Smart/non-specialist mode can still use a governed semantic override.
    if override in ASTRA_ROUTE_MODEL_PREFERENCES:
        return override

    if (
        task_type == "text.builder_blueprint"
        or capability in {"software_builder", "website_builder"}
    ):
        return "builder"

    if capability == "research" or task_type == "text.deep_research":
        return "research"

    if capability == "company_ops" or task_type in {
        "text.company_operating_plan",
        "text.executive_analysis",
        "text.finance_operating_summary",
        "text.agent_operational_review",
    }:
        return "business"

    if capability in {"image", "video"}:
        return "creative"

    if lightweight:
        return "fast"

    return "smart"



def model_profile_metadata(provider_key: str, model_key: str) -> dict[str, Any]:
    """Classify a discovered model without pretending unknown provider specs are known.

    Exact curated models are route-eligible. The broader family tags keep the full
    discovered catalog useful for owner inspection and future routing upgrades.
    """
    value = model_key.casefold()
    profiles = {
        profile
        for profile, preferences in ASTRA_ROUTE_MODEL_PREFERENCES.items()
        if any(item.provider_key == provider_key and item.model_key == model_key for item in preferences)
    }
    supports_vision = any(token in value for token in (
        "vision", "multimodal", "vl-", "-vl",
    ))
    coding = any(token in value for token in (
        "coder", "code", "codestral", "devstral", "claude-opus", "gpt-5.6", "deepseek-v4-pro",
    ))
    reasoning = any(token in value for token in (
        "opus", "pro", "thinking", "reason", "nemotron", "gpt-5.6-sol",
    ))
    fast = any(token in value for token in (
        "flash", "mini", "nano", "luna", "claude-opus-5",
    ))
    multilingual = any(token in value for token in (
        "qwen", "glm", "kimi", "mistral", "sarvam", "gpt", "claude", "deepseek", "nemotron",
    ))
    return {
        "astra_discovered_model": True,
        "astra_routing_eligible": bool(profiles),
        "astra_route_profiles": sorted(profiles),
        "astra_supports_vision": supports_vision,
        "astra_capabilities": [
            name
            for name, enabled in (
                ("coding", coding),
                ("reasoning", reasoning),
                ("fast", fast),
                ("multilingual", multilingual),
                ("vision", supports_vision),
            )
            if enabled
        ],
        "astra_provider_restricted": provider_key in ASTRA_APPROVED_PROVIDER_KEYS,
    }


def route_preferences(profile: str) -> tuple[AstraModelPreference, ...]:
    # One curated matrix is the single routing authority.
    normalized = (profile or "smart").strip().lower()
    return ASTRA_ROUTE_MODEL_PREFERENCES.get(
        normalized,
        ASTRA_ROUTE_MODEL_PREFERENCES["smart"],
    )
