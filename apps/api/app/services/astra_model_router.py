from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Astra customer text/reasoning/coding traffic is intentionally restricted to
# these three owner-approved providers. Other integrations may stay configured
# for unrelated platform features (for example live voice), but they are never
# candidates for Astra customer answer generation.
ASTRA_APPROVED_PROVIDER_KEYS = frozenset({
    "nara-adapter",
    "agentrouter-adapter",
    "bluesminds-adapter",
})

ASTRA_LEGACY_TEXT_PROVIDER_KEYS = frozenset({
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
# the three approved providers. The order is intentional: the first healthy
# model wins, then the gateway falls through only within this approved set.
#
# AgentRouter's Claude transport is independently verified but materially slower,
# so Smart/Fast keep it as a strong fallback while Think/Pro/serious builders use
# it first. BluesMinds large Qwen/Nemotron models replace the previous 8B default.
ASTRA_ROUTE_MODEL_PREFERENCES: dict[str, tuple[AstraModelPreference, ...]] = {
    "fast": (
        AstraModelPreference("bluesminds-adapter", "nvidia/llama-3.3-nemotron-super-49b-v1"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "smart": (
        AstraModelPreference("bluesminds-adapter", "nvidia/llama-3.3-nemotron-super-49b-v1"),
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "reasoning": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
        AstraModelPreference("bluesminds-adapter", "nvidia/llama-3.3-nemotron-super-49b-v1"),
    ),
    "pro": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "coding": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "builder": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "research": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "business": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("bluesminds-adapter", "nvidia/llama-3.3-nemotron-super-49b-v1"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "creative": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/llama-3.3-nemotron-super-49b-v1"),
    ),
    "vision": (
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-nano-12b-v2-vl"),
        AstraModelPreference("bluesminds-adapter", "meta/llama-3.2-11b-vision-instruct"),
    ),
    "quality_judge": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
    "recovery": (
        AstraModelPreference("agentrouter-adapter", "claude-opus-4-8"),
        AstraModelPreference("nara-adapter", "gpt-5.6-sol"),
        AstraModelPreference("bluesminds-adapter", "nvidia/nemotron-3-super-120b-a12b"),
    ),
}

def astra_route_profile(
    *,
    task_type: str,
    request_metadata: dict[str, Any] | None,
    has_images: bool,
) -> str:
    metadata = dict(request_metadata or {})
    override = str(metadata.get("astra_route_profile_override") or "").strip().lower()
    if override in ASTRA_ROUTE_MODEL_PREFERENCES:
        return override
    if has_images:
        return "vision"
    if metadata.get("internal_quality_judge"):
        return "quality_judge"
    if metadata.get("internal_quality_revision") or metadata.get("internal_quality_retry"):
        # A retry should be an actual quality step-up, not merely the next cheap provider.
        return "recovery"

    capability = str(metadata.get("astra_capability") or "chat").strip().lower()
    mode = str(metadata.get("agent_mode") or metadata.get("astra_agent_mode") or "smart").strip().lower()
    lightweight = bool(metadata.get("astra_lightweight_conversation"))

    if task_type == "text.builder_blueprint" or capability in {"software_builder", "website_builder"}:
        return "builder"
    if capability == "research" or task_type == "text.deep_research" or mode.startswith("research"):
        return "research"
    if capability == "company_ops" or task_type in {
        "text.company_operating_plan",
        "text.executive_analysis",
        "text.finance_operating_summary",
        "text.agent_operational_review",
    } or mode == "business":
        return "business"
    if mode.startswith("coding"):
        return "coding"
    if capability in {"image", "video"}:
        return "creative"
    if lightweight or mode == "smart_fast":
        return "fast"
    if mode == "smart_think":
        return "reasoning"
    if mode == "smart_pro":
        return "pro"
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
        "flash", "mini", "nano", "luna", "llama-3.3-nemotron-super-49b-v1",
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
    normalized = (
        profile or "smart"
    ).strip().lower()

    # Public Fast/instant chat uses already-verified low-latency,
    # OpenAI-compatible routes. Claude Code CLI remains available to
    # deeper Smart/Think/Pro workflows but not the instant lane.
    if normalized == "fast":
        return (
            # Best current live latency evidence.
            AstraModelPreference(
                "bluesminds-adapter",
                "nvidia/nemotron-3-super-120b-a12b",
            ),

            # Availability rescue when the preferred Fast route fails.
            AstraModelPreference(
                "agentrouter-adapter",
                "claude-opus-4-8",
            ),

            # Final governed availability fallback.
            AstraModelPreference(
                "bluesminds-adapter",
                "nvidia/llama-3.3-nemotron-super-49b-v1",
            ),
        )

    return ASTRA_ROUTE_MODEL_PREFERENCES.get(
        normalized,
        ASTRA_ROUTE_MODEL_PREFERENCES["smart"],
    )
