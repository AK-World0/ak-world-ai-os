from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Callable, Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import AIExecution, AIModelCatalog, AIProvider, AIRoutePolicy, AIUsageLedger, Tenant
from app.services.ai_provider_adapters import provider_timeout_scope
from app.services.ai_provider_adapters import (
    AgentRouterCodexResponsesAdapter,
    AgentRouterClaudeCodeAdapter,
    AnthropicCompatibleMessagesAdapter,
    AnthropicMessagesAdapter,
    GoogleGenerateContentAdapter,
    OpenAICompatibleChatAdapter,
    OpenAIResponsesAdapter,
)
from app.services.audit import record_audit_event
from app.services.ai_provider_control import HEALTH_GATED_PROVIDER_KEYS, classify_provider_failure, provider_capabilities
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    astra_route_profile,
    model_profile_metadata,
    route_preferences,
)
from app.services.platform_secrets import runtime_settings
from app.services.astra_attachments import current_plan_code
from app.services.astra_commercial_policy import openai_emergency_budget_available

SAFE_TASK_TYPES = {
    "text.safe_analysis",
    "text.company_brain_analysis",
    "text.agent_operational_review",
    "text.deep_research",
    "text.executive_analysis",
    "text.builder_blueprint",
    "text.marketing_content_package",
    "text.media_production_package",
    "text.customer_reply_draft",
    "text.finance_operating_summary",
    "text.company_operating_plan",
}


class AIGatewayError(RuntimeError):
    pass


class AIGatewayMeteredGovernanceError(AIGatewayError):
    """A provider call completed and incurred metered usage, but governance rejected its result."""


@dataclass(frozen=True)
class AdapterResult:
    text: str
    data: dict[str, Any]
    input_tokens: int
    output_tokens: int
    latency_ms: int
    additional_cost_microusd: int = 0
    safety_classification: str = "safe_text_only"


class AIAdapter(Protocol):
    def execute(
        self,
        *,
        input_text: str,
        instruction: str | None,
        max_output_tokens: int,
        tool_config: dict[str, Any] | None = None,
        image_inputs: list[dict[str, str]] | None = None,
        stream_callback: Callable[[str], None] | None = None,
    ) -> AdapterResult: ...


def utc_now() -> datetime:
    return datetime.now(UTC)


def _parse_utc_datetime(value: object) -> datetime | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _model_runtime_circuit(model: AIModelCatalog) -> dict[str, Any]:
    metadata = dict(model.model_metadata or {})
    circuit = metadata.get("runtime_circuit")
    return dict(circuit) if isinstance(circuit, dict) else {}


def _model_circuit_open(model: AIModelCatalog, *, now: datetime | None = None) -> bool:
    circuit = _model_runtime_circuit(model)
    cooldown_until = _parse_utc_datetime(circuit.get("cooldown_until"))
    return bool(cooldown_until and cooldown_until > (now or utc_now()))


def _runtime_cooldown_seconds(kind: str, consecutive_failures: int) -> int:
    if kind == "model_retired":
        return 31536000
    if kind == "model_transport":
        return min(900, 120 * max(1, consecutive_failures))
    if kind in {"authentication", "model"}:
        return 900
    if kind == "quota":
        return 1800
    if kind == "rate_limit":
        return min(600, 60 * max(1, consecutive_failures))
    if kind in {"timeout", "connection"}:
        return 120 if consecutive_failures >= 2 else 0
    return 60 if consecutive_failures >= 2 else 0


def _record_model_runtime_success(model: AIModelCatalog) -> None:
    metadata = dict(model.model_metadata or {})
    circuit = _model_runtime_circuit(model)
    circuit.update({
        "consecutive_failures": 0,
        "last_failure_kind": "",
        "last_error": "",
        "cooldown_until": "",
        "last_success_at": utc_now().isoformat(),
    })
    metadata["runtime_circuit"] = circuit
    model.model_metadata = metadata


def _record_model_runtime_failure(model: AIModelCatalog, error: str) -> None:
    metadata = dict(model.model_metadata or {})
    circuit = _model_runtime_circuit(model)
    consecutive = int(circuit.get("consecutive_failures") or 0) + 1
    kind, _health, _quota = classify_provider_failure(error)
    cooldown_seconds = _runtime_cooldown_seconds(kind, consecutive)
    circuit.update({
        "consecutive_failures": consecutive,
        "last_failure_kind": kind,
        "last_error": str(error or "")[:500],
        "last_failure_at": utc_now().isoformat(),
        "cooldown_until": (
            (utc_now() + timedelta(seconds=cooldown_seconds)).isoformat()
            if cooldown_seconds
            else ""
        ),
    })
    if kind == "model_retired":
        metadata["astra_retired_model"] = True
        metadata["astra_retired_at"] = utc_now().isoformat()
        model.status = "disabled"
    metadata["runtime_circuit"] = circuit
    model.model_metadata = metadata


def _provider_runtime_deferred(
    provider: AIProvider,
    *,
    now: datetime | None = None,
) -> bool:
    metadata = dict(provider.provider_metadata or {})
    deferred_until = _parse_utc_datetime(
        metadata.get("runtime_deferred_until")
    )
    return bool(
        deferred_until
        and deferred_until > (now or utc_now())
    )


def _record_provider_runtime_success(
    provider: AIProvider,
) -> None:
    metadata = dict(provider.provider_metadata or {})
    metadata.update({
        "runtime_health_state": "healthy",
        "runtime_quota_state": "available",
        "runtime_failure_kind": "",
        "runtime_consecutive_failures": 0,
        "runtime_last_error": "",
        "runtime_deferred_at": "",
        "runtime_deferred_until": "",
        "runtime_last_success_at": utc_now().isoformat(),
    })
    provider.provider_metadata = metadata


def _record_provider_runtime_failure(
    provider: AIProvider,
    error: str,
) -> None:
    kind, health, quota = classify_provider_failure(error)

    if kind not in {
        "quota",
        "authentication",
        "configuration",
    }:
        return

    metadata = dict(provider.provider_metadata or {})
    consecutive_failures = (
        int(
            metadata.get(
                "runtime_consecutive_failures"
            )
            or 0
        )
        + 1
    )

    if kind == "quota":
        cooldown_seconds = min(
            900,
            120 * max(1, consecutive_failures),
        )
    else:
        cooldown_seconds = min(
            1800,
            300 * max(1, consecutive_failures),
        )

    now = utc_now()

    metadata.update({
        "runtime_health_state": health,
        "runtime_quota_state": quota,
        "runtime_failure_kind": kind,
        "runtime_consecutive_failures": consecutive_failures,
        "runtime_last_error": str(error or "")[:1000],
        "runtime_deferred_at": now.isoformat(),
        "runtime_deferred_until": (
            now + timedelta(
                seconds=cooldown_seconds
            )
        ).isoformat(),
    })

    provider.provider_metadata = metadata


def estimate_tokens(text: str) -> int:
    stripped = text.strip()
    return max(1, (len(stripped) + 3) // 4) if stripped else 0


def calculate_cost_microusd(
    *, input_tokens: int, output_tokens: int, input_rate_per_1k: int, output_rate_per_1k: int
) -> int:
    return int(
        (input_tokens * input_rate_per_1k + 999) // 1000
        + (output_tokens * output_rate_per_1k + 999) // 1000
    )




def _should_preserve_astra_customer_cost_overrun(
    *,
    governance_failure: str | None,
    request_metadata: dict[str, Any] | None,
    web_search_requested: bool,
) -> bool:
    metadata = dict(request_metadata or {})
    return bool(
        governance_failure
        == "Actual metered cost exceeded the governed request cost ceiling"
        and str(metadata.get("surface") or "").strip().lower()
        == "astra-ai"
        and not bool(metadata.get("external_actions"))
        and not web_search_requested
    )


def _metered_governance_failure(
    *,
    web_search_requested: bool,
    observed_web_search_calls: int,
    configured_web_search_call_cap: int,
    actual_cost_microusd: int,
    effective_cost_ceiling_microusd: int,
    metered_pricing_enabled: bool,
) -> str | None:
    if (
        web_search_requested
        and observed_web_search_calls > configured_web_search_call_cap
    ):
        return (
            "Provider exceeded governed web-search tool-call cap: "
            f"observed {observed_web_search_calls}, allowed {configured_web_search_call_cap}"
        )
    if (
        metered_pricing_enabled
        and actual_cost_microusd > effective_cost_ceiling_microusd
    ):
        return "Actual metered cost exceeded the governed request cost ceiling"
    return None


def _sentences(text: str) -> list[str]:
    return [chunk.strip() for chunk in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if chunk.strip()]


def _keywords(text: str) -> list[str]:
    words = re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", text.lower())
    stop = {
        "the", "and", "for", "with", "this", "that", "from", "have", "will", "your", "into",
        "about", "are", "was", "were", "been", "has", "had", "but", "not", "you", "our",
        "their", "they", "them", "can", "could", "should", "would", "what", "when", "where",
        "which", "who", "how", "then", "than",
    }
    counts: dict[str, int] = {}
    for word in words:
        if word not in stop:
            counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:8]]


class MockSafeTextAdapter:
    def execute(
        self,
        *,
        input_text: str,
        instruction: str | None,
        max_output_tokens: int,
        tool_config: dict[str, Any] | None = None,
        image_inputs: list[dict[str, str]] | None = None,
        stream_callback: Callable[[str], None] | None = None,
    ) -> AdapterResult:
        if tool_config:
            raise AIGatewayError("Internal validation adapter does not execute external tools")
        if image_inputs:
            raise AIGatewayError("Internal validation adapter does not process images")
        start = time.perf_counter()
        sentences = _sentences(input_text)
        points = sentences[:4] or [input_text.strip()]
        summary = " ".join(sentences[:2] or [input_text.strip()])
        if len(summary) > 700:
            summary = summary[:697].rstrip() + "..."
        lower = input_text.lower()
        flags_map = {
            "urgent": "Urgency language detected",
            "deadline": "Deadline or timing dependency detected",
            "payment": "Financial subject detected; no payment action is allowed",
            "delete": "Destructive-action language detected; execution remains disabled",
            "publish": "Publishing intent detected; approval would be required",
            "password": "Credential-related content detected; avoid storing secrets in prompts",
            "api key": "Credential-related content detected; avoid storing secrets in prompts",
            "client": "Customer/client context detected",
            "risk": "Risk language detected",
        }
        flags = [message for term, message in flags_map.items() if term in lower]
        focus = instruction.strip() if instruction else "Summarize the text and identify attention points."
        lines = ["Safe text analysis", "", f"Summary: {summary}", "", "Key points:"]
        lines.extend(f"- {point[:280]}" for point in points)
        lines.extend(["", "Attention / governance:"])
        lines.extend([f"- {flag}" for flag in flags] or ["- No obvious high-risk action language detected."])
        lines.extend([
            "",
            f"Requested analysis focus: {focus}",
            "",
            "Execution boundary: analysis only; no external action, message, purchase, publication, deletion or tool call was performed.",
        ])
        output = "\n".join(lines)
        max_chars = max_output_tokens * 4
        if len(output) > max_chars:
            output = output[: max(1, max_chars - 3)].rstrip() + "..."
        return AdapterResult(
            text=output,
            data={
                "summary": summary,
                "key_points": points,
                "attention_flags": flags,
                "keywords": _keywords(input_text),
                "adapter_mode": "deterministic_internal_validation",
            },
            input_tokens=estimate_tokens(input_text + (instruction or "")),
            output_tokens=estimate_tokens(output),
            latency_ms=max(1, int((time.perf_counter() - start) * 1000)),
        )


def _agentrouter_uses_anthropic_messages(model: str) -> bool:
    return model.strip().lower().startswith("claude-")


def _openai_compatible_v1_base(api_base_url: str) -> str:
    base = api_base_url.rstrip("/")
    return base if base.endswith("/v1") else f"{base}/v1"


def configured_adapters(db: Session | None = None) -> dict[str, AIAdapter]:
    settings = runtime_settings(db) if db is not None else get_settings()
    adapters: dict[str, AIAdapter] = {"mock_safe_text": MockSafeTextAdapter()}
    if settings.ai_external_providers_enabled and settings.openai_enabled:
        adapters["openai_responses"] = OpenAIResponsesAdapter(
            settings, model=settings.openai_model, provider_name="OpenAI Power"
        )
        adapters["openai_free_responses"] = OpenAIResponsesAdapter(
            settings, model=settings.openai_free_model, provider_name="OpenAI Free Emergency"
        )
    if settings.ai_external_providers_enabled and settings.anthropic_enabled:
        adapters["anthropic_messages"] = AnthropicMessagesAdapter(settings)
    if settings.ai_external_providers_enabled and settings.google_ai_enabled:
        adapters["google_generate_content"] = GoogleGenerateContentAdapter(settings)
    if settings.ai_external_providers_enabled and settings.groq_enabled:
        adapters["groq_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="Groq", api_base_url=settings.groq_api_base_url,
            api_key=settings.groq_api_key, model=settings.groq_model,
        )
    if settings.ai_external_providers_enabled and settings.zen_enabled:
        adapters["zen_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="OpenCode Zen", api_base_url=settings.zen_api_base_url,
            api_key=settings.zen_api_key, model=settings.zen_model,
        )
    if settings.ai_external_providers_enabled and settings.cloudflare_workers_ai_enabled:
        cloudflare_base_url = (
            f"{settings.cloudflare_api_base_url.rstrip('/')}/{settings.cloudflare_account_id}/ai/v1"
        )
        adapters["cloudflare_workers_ai_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="Cloudflare Workers AI", api_base_url=cloudflare_base_url,
            api_key=settings.cloudflare_api_token, model=settings.cloudflare_model,
        )
    if settings.ai_external_providers_enabled and settings.openrouter_enabled:
        openrouter_provider_policy: dict[str, Any] = {
            "data_collection": settings.openrouter_data_collection,
            "allow_fallbacks": True,
        }
        if settings.openrouter_require_zdr:
            openrouter_provider_policy["zdr"] = True
        adapters["openrouter_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="OpenRouter", api_base_url=settings.openrouter_api_base_url,
            api_key=settings.openrouter_api_key, model=settings.openrouter_model,
            request_overrides={"provider": openrouter_provider_policy},
        )
    if settings.ai_external_providers_enabled and settings.nara_enabled:
        adapters["nara_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="NaraRouter", api_base_url=settings.nara_api_base_url,
            api_key=settings.nara_api_key, model=settings.nara_model,
        )
    if settings.ai_external_providers_enabled and settings.agentrouter_enabled:
        if _agentrouter_uses_anthropic_messages(settings.agentrouter_model):
            adapters["agentrouter_anthropic_messages"] = AgentRouterClaudeCodeAdapter(
                settings,
                provider_name="AgentRouter",
                api_base_url=settings.agentrouter_api_base_url,
                api_key=settings.agentrouter_api_key,
                model=settings.agentrouter_model,
                auth_mode="bearer",
            )
        else:
            adapters["agentrouter_codex_responses"] = AgentRouterCodexResponsesAdapter(
                settings,
                provider_name="AgentRouter",
                api_base_url=settings.agentrouter_api_base_url,
                api_key=settings.agentrouter_api_key,
                model=settings.agentrouter_model,
            )
    if settings.ai_external_providers_enabled and settings.bluesminds_enabled:
        adapters["bluesminds_chat_completions"] = OpenAICompatibleChatAdapter(
            settings, provider_name="BluesMinds", api_base_url=settings.bluesminds_api_base_url,
            api_key=settings.bluesminds_api_key, model=settings.bluesminds_model,
        )
    return adapters


def configured_adapter_for_route(
    db: Session,
    *,
    provider: AIProvider,
    model: AIModelCatalog,
) -> AIAdapter:
    """Build an adapter for the actual routed model, not the provider default alias."""
    settings = runtime_settings(db)
    if provider.provider_key == "nara-adapter":
        return OpenAICompatibleChatAdapter(
            settings,
            provider_name="NaraRouter",
            api_base_url=settings.nara_api_base_url,
            api_key=settings.nara_api_key,
            model=model.model_key,
        )
    if provider.provider_key == "bluesminds-adapter":
        return OpenAICompatibleChatAdapter(
            settings,
            provider_name="BluesMinds",
            api_base_url=settings.bluesminds_api_base_url,
            api_key=settings.bluesminds_api_key,
            model=model.model_key,
        )
    if provider.provider_key == "agentrouter-adapter":
        if _agentrouter_uses_anthropic_messages(model.model_key):
            return AgentRouterClaudeCodeAdapter(
                settings,
                provider_name="AgentRouter",
                api_base_url=settings.agentrouter_api_base_url,
                api_key=settings.agentrouter_api_key,
                model=model.model_key,
                auth_mode="bearer",
            )
        return AgentRouterCodexResponsesAdapter(
            settings,
            provider_name="AgentRouter",
            api_base_url=settings.agentrouter_api_base_url,
            api_key=settings.agentrouter_api_key,
            model=model.model_key,
        )
    adapters = configured_adapters(db)
    adapter = adapters.get(provider.adapter_type)
    if adapter is None:
        raise AIGatewayError("The provider adapter is not enabled or configured in this environment")
    return adapter


def external_provider_execution_enabled(db: Session | None = None) -> bool:
    settings = runtime_settings(db) if db is not None else get_settings()
    return settings.ai_external_providers_enabled and settings.ai_primary_text_provider != "internal"


def _provider_specs(settings: Settings | None = None) -> list[tuple[str, str, str, str, bool, dict[str, Any]]]:
    settings = settings or get_settings()
    readiness = {
        "openai": settings.ai_external_providers_enabled and settings.openai_enabled and bool(settings.openai_api_key and settings.openai_model),
        "openai_free": settings.ai_external_providers_enabled and settings.openai_enabled and bool(settings.openai_api_key and settings.openai_free_model),
        "anthropic": settings.ai_external_providers_enabled and settings.anthropic_enabled and bool(settings.anthropic_api_key and settings.anthropic_model),
        "google": settings.ai_external_providers_enabled and settings.google_ai_enabled and bool(settings.google_ai_api_key and settings.google_ai_model),
        "groq": settings.ai_external_providers_enabled and settings.groq_enabled and bool(settings.groq_api_key and settings.groq_model),
        "zen": settings.ai_external_providers_enabled and settings.zen_enabled and bool(settings.zen_api_key and settings.zen_model),
        "cloudflare": settings.ai_external_providers_enabled and settings.cloudflare_workers_ai_enabled and bool(
            settings.cloudflare_account_id and settings.cloudflare_api_token and settings.cloudflare_model
        ),
        "openrouter": settings.ai_external_providers_enabled and settings.openrouter_enabled and bool(settings.openrouter_api_key and settings.openrouter_model),
        "nara": settings.ai_external_providers_enabled and settings.nara_enabled and bool(
            settings.nara_api_key and settings.nara_api_base_url and settings.nara_model
        ),
        "agentrouter": settings.ai_external_providers_enabled and settings.agentrouter_enabled and bool(
            settings.agentrouter_api_key and settings.agentrouter_api_base_url and settings.agentrouter_model
        ),
        "bluesminds": settings.ai_external_providers_enabled and settings.bluesminds_enabled and bool(
            settings.bluesminds_api_key and settings.bluesminds_api_base_url and settings.bluesminds_model
        ),
    }
    return [
        (
            "ak-internal-mock", "AK Internal Safe Text Provider", "mock_safe_text", "active", False,
            {"purpose": "routing-and-metering-validation", "credentials_required": False, "configured": True},
        ),
        (
            "openai-adapter", "OpenAI Power", "openai_responses", "active" if readiness["openai"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["openai"], "api_family": "responses", "plan_scope": "paid_power"},
        ),
        (
            "openai-free-adapter", "OpenAI Free Emergency", "openai_free_responses", "active" if readiness["openai_free"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["openai_free"], "api_family": "responses", "plan_scope": "free_emergency", "priority": 5},
        ),
        (
            "anthropic-adapter", "Anthropic", "anthropic_messages", "active" if readiness["anthropic"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["anthropic"], "api_family": "messages"},
        ),
        (
            "google-ai-adapter", "Google AI", "google_generate_content", "active" if readiness["google"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["google"], "api_family": "generateContent", "free_pool_candidate": True},
        ),
        (
            "groq-adapter", "Groq", "groq_chat_completions", "active" if readiness["groq"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["groq"], "api_family": "openai_compatible_chat", "free_pool_candidate": True},
        ),
        (
            "zen-adapter", "OpenCode Zen", "zen_chat_completions", "active" if readiness["zen"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["zen"], "api_family": "openai_compatible_chat", "free_pool_candidate": False, "public_coding_only": settings.zen_free_public_coding_only, "replaced_by": "cloudflare-adapter"},
        ),
        (
            "cloudflare-adapter", "Cloudflare Workers AI", "cloudflare_workers_ai_chat_completions", "active" if readiness["cloudflare"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["cloudflare"], "api_family": "openai_compatible_chat", "free_pool_candidate": True, "priority": 3, "free_allocation_fallback_on_429": True},
        ),
        (
            "openrouter-adapter", "OpenRouter", "openrouter_chat_completions", "active" if readiness["openrouter"] else "disabled", True,
            {"credentials_required": True, "configured": readiness["openrouter"], "api_family": "openai_compatible_chat", "free_pool_candidate": True},
        ),
        (
            "nara-adapter", "NaraRouter", "nara_chat_completions", "active" if readiness["nara"] else "disabled", True,
            {
                "credentials_required": True,
                "configured": readiness["nara"],
                "api_family": "openai_compatible_chat",
                "free_pool_candidate": True,
                "quota_fallback_on_429": True,
                "provider_role": "free-efficient-and-specialist",
            },
        ),
        (
            "agentrouter-adapter",
            "AgentRouter",
            "agentrouter_anthropic_messages" if _agentrouter_uses_anthropic_messages(settings.agentrouter_model) else "agentrouter_codex_responses",
            "active" if readiness["agentrouter"] else "disabled",
            True,
            {
                "credentials_required": True,
                "configured": readiness["agentrouter"],
                "api_family": (
                    "claude_code_cli"
                    if _agentrouter_uses_anthropic_messages(settings.agentrouter_model)
                    else "codex_responses_cli"
                ),
                "transport": (
                    "official_claude_code"
                    if _agentrouter_uses_anthropic_messages(settings.agentrouter_model)
                    else "official_codex_responses"
                ),
                "free_pool_candidate": False,
                "provider_role": "premium-frontier",
            },
        ),
        (
            "bluesminds-adapter", "BluesMinds", "bluesminds_chat_completions", "active" if readiness["bluesminds"] else "disabled", True,
            {
                "credentials_required": True,
                "configured": readiness["bluesminds"],
                "api_family": "openai_compatible_chat",
                "free_pool_candidate": True,
                "provider_role": "specialist-and-fallback",
            },
        ),
    ]


def _upsert_model(
    db: Session,
    *,
    provider: AIProvider,
    model_key: str,
    display_name: str,
    capability_class: str,
    status: str,
    context_window: int,
    max_output_tokens: int,
    external_provider: bool,
    input_cost_microusd_per_1k: int = 0,
    output_cost_microusd_per_1k: int = 0,
    extra_metadata: dict[str, Any] | None = None,
) -> AIModelCatalog:
    model = db.scalar(
        select(AIModelCatalog).where(
            AIModelCatalog.provider_id == provider.id,
            AIModelCatalog.model_key == model_key,
        )
    )
    if model is None:
        model = AIModelCatalog(
            provider_id=provider.id,
            model_key=model_key,
            display_name=display_name,
            capability_class=capability_class,
            status=status,
            context_window=context_window,
            max_output_tokens=max_output_tokens,
            input_cost_microusd_per_1k=input_cost_microusd_per_1k,
            output_cost_microusd_per_1k=output_cost_microusd_per_1k,
            supports_json=True,
            supports_tools=False,
            model_metadata={
                "external_provider": external_provider,
                "pricing_type": "configure_current_provider_rates_before_cost_reporting" if external_provider else "estimated_internal_compute",
                "production_quality_model": external_provider,
                "tools_enabled": False,
                **dict(extra_metadata or {}),
            },
        )
        db.add(model)
        db.flush()
    else:
        model.display_name = display_name
        model.capability_class = capability_class
        model.status = status
        model.max_output_tokens = max_output_tokens
        model.context_window = context_window
        model.input_cost_microusd_per_1k = input_cost_microusd_per_1k
        model.output_cost_microusd_per_1k = output_cost_microusd_per_1k
        metadata = dict(model.model_metadata or {})
        metadata.update({
            "external_provider": external_provider,
            "production_quality_model": external_provider,
            "tools_enabled": False,
            **dict(extra_metadata or {}),
        })
        model.model_metadata = metadata
    return model


def _ordered_provider_keys(
    *,
    settings: Any,
    plan_code: str,
    active_provider_keys: set[str],
) -> list[str]:
    if str(plan_code).startswith("astra_"):
        active_provider_keys = {
            key
            for key in active_provider_keys
            if key in {"agentrouter", "bluesminds"}
        }

    if plan_code == "astra_free":
        ordered = [key for key in settings.astra_free_provider_order if key in active_provider_keys]
        if not settings.astra_free_openai_emergency_enabled:
            ordered = [key for key in ordered if key != "openai_free"]
        return ordered
    ordered = [settings.ai_primary_text_provider] if settings.ai_primary_text_provider in active_provider_keys else []
    ordered.extend(
        key for key in settings.astra_free_provider_order
        if key in active_provider_keys and key not in ordered
    )
    return ordered


def _sync_astra_discovered_models(
    db: Session,
    *,
    providers: dict[str, AIProvider],
    settings: Any,
) -> None:
    provider_defaults = {
        "nara-adapter": (
            settings.nara_model,
            settings.nara_context_window,
            settings.nara_input_cost_microusd_per_1k,
            settings.nara_output_cost_microusd_per_1k,
        ),
        "agentrouter-adapter": (
            settings.agentrouter_model,
            settings.agentrouter_context_window,
            settings.agentrouter_input_cost_microusd_per_1k,
            settings.agentrouter_output_cost_microusd_per_1k,
        ),
        "bluesminds-adapter": (
            settings.bluesminds_model,
            settings.bluesminds_context_window,
            settings.bluesminds_input_cost_microusd_per_1k,
            settings.bluesminds_output_cost_microusd_per_1k,
        ),
    }
    for provider_key, (default_model, context_window, input_rate, output_rate) in provider_defaults.items():
        provider = providers.get(provider_key)
        if provider is None:
            continue
        provider_metadata = dict(provider.provider_metadata or {})
        if default_model:
            provider_metadata["default_model_key"] = str(
                provider_metadata.get("default_model_key") or default_model
            ).strip()
        discovered = [
            str(value).strip()
            for value in (provider_metadata.get("discovered_models") or [])
            if str(value).strip()
        ]
        # The configured model must remain available even if a provider temporarily
        # omits it from discovery while changing aliases.
        if default_model and default_model not in discovered:
            discovered.append(default_model)

        curated_route_models: list[str] = []
        for route_profile_name in (
            "fast",
            "smart",
            "reasoning",
            "pro",
            "coding",
            "builder",
            "research",
            "business",
            "recovery",
            "quality_judge",
            "vision",
            "creative",
        ):
            for preference in route_preferences(route_profile_name):
                if (
                    preference.provider_key == provider_key
                    and preference.model_key not in curated_route_models
                ):
                    curated_route_models.append(preference.model_key)

        for curated_model_key in curated_route_models:
            if curated_model_key not in discovered:
                discovered.append(curated_model_key)

        provider_metadata["astra_catalog_model_count"] = len(discovered)
        provider_metadata["astra_text_routing_restricted"] = True
        provider.provider_metadata = provider_metadata

        for model_key in discovered:
            profile = model_profile_metadata(provider_key, model_key)
            route_profiles = list(profile.get("astra_route_profiles") or [])
            capability_class = (
                f"astra_{route_profiles[0]}"
                if route_profiles
                else "astra_discovered_model"
            )
            existing_model = db.scalar(
                select(AIModelCatalog).where(
                    AIModelCatalog.provider_id == provider.id,
                    AIModelCatalog.model_key == model_key,
                )
            )
            existing_metadata = dict(existing_model.model_metadata or {}) if existing_model is not None else {}
            retired = bool(existing_metadata.get("astra_retired_model"))
            _upsert_model(
                db,
                provider=provider,
                model_key=model_key,
                display_name=model_key,
                capability_class=capability_class,
                status=(
                    "disabled"
                    if retired
                    else "active" if provider.status == "active" else "disabled"
                ),
                context_window=max(0, int(context_window or 0)),
                max_output_tokens=max(
                    1200,
                    settings.astra_personal_max_output_tokens,
                    settings.astra_code_repair_max_output_tokens,
                ),
                external_provider=True,
                input_cost_microusd_per_1k=max(0, int(input_rate or 0)),
                output_cost_microusd_per_1k=max(0, int(output_rate or 0)),
                extra_metadata={
                    **profile,
                    "pricing_type": "provider_default_rate_until_model_specific_rate_is_configured",
                },
            )


def ensure_ai_catalog(db: Session, tenant: Tenant) -> None:
    settings = runtime_settings(db)
    providers: dict[str, AIProvider] = {}
    for key, name, adapter, provider_status, external, metadata in _provider_specs(settings):
        item = db.scalar(select(AIProvider).where(AIProvider.provider_key == key))
        current_metadata = dict(item.provider_metadata or {}) if item is not None else {}
        owner_fields = {
            field_key: value
            for field_key, value in current_metadata.items()
            if field_key in {
                "owner_enabled",
                "api_base_url",
                "last_test_status",
                "last_tested_at",
                "last_error",
                "health_state",
                "quota_state",
                "failure_kind",
                "consecutive_failures",
                "routing_ready",
                "discovered_models",
                "discovered_models_at",
                "model_discovery_status",
                "model_discovery_error",
                "model_discovery_source",
            }
        }
        merged_metadata = {
            **current_metadata,
            **metadata,
            "capabilities": provider_capabilities(key),
            **owner_fields,
        }
        owner_enabled = bool(merged_metadata.get("owner_enabled", provider_status == "active"))
        merged_metadata["owner_enabled"] = owner_enabled
        if key in HEALTH_GATED_PROVIDER_KEYS:
            routing_ready = bool(
                owner_enabled
                and merged_metadata.get("configured")
                and merged_metadata.get("last_test_status") == "passed"
            )
            merged_metadata["routing_ready"] = routing_ready
            provider_status = "active" if routing_ready else "disabled"
        elif "owner_enabled" in current_metadata:
            provider_status = "active" if owner_enabled and merged_metadata.get("configured") else "disabled"

        if item is None:
            item = AIProvider(
                provider_key=key,
                display_name=name,
                adapter_type=adapter,
                status=provider_status,
                external_execution=external,
                provider_metadata=merged_metadata,
            )
            db.add(item)
            db.flush()
        else:
            item.display_name = name
            item.adapter_type = adapter
            item.status = provider_status
            item.external_execution = external
            item.provider_metadata = merged_metadata
        providers[key] = item

    internal_model = _upsert_model(
        db,
        provider=providers["ak-internal-mock"],
        model_key="safe-business-text-v1",
        display_name="Safe Business Text v1",
        capability_class="fast_low_cost_text",
        status="active",
        context_window=16000,
        max_output_tokens=1200,
        external_provider=False,
        # Internal mock usage is estimated for audit/metering only; it never creates provider billing.
        input_cost_microusd_per_1k=100,
        output_cost_microusd_per_1k=200,
    )

    provider_models: dict[str, AIModelCatalog] = {"internal": internal_model}
    external_specs = [
        (
            "openai", "openai-adapter", settings.openai_model, settings.openai_enabled, settings.openai_context_window,
            settings.openai_input_cost_microusd_per_1k, settings.openai_output_cost_microusd_per_1k,
        ),
        (
            "openai_free", "openai-free-adapter", settings.openai_free_model, settings.openai_enabled, settings.openai_free_context_window,
            settings.openai_free_input_cost_microusd_per_1k, settings.openai_free_output_cost_microusd_per_1k,
        ),
        (
            "anthropic", "anthropic-adapter", settings.anthropic_model, settings.anthropic_enabled, settings.anthropic_context_window,
            settings.anthropic_input_cost_microusd_per_1k, settings.anthropic_output_cost_microusd_per_1k,
        ),
        (
            "google", "google-ai-adapter", settings.google_ai_model, settings.google_ai_enabled, settings.google_ai_context_window,
            settings.google_ai_input_cost_microusd_per_1k, settings.google_ai_output_cost_microusd_per_1k,
        ),
        (
            "groq", "groq-adapter", settings.groq_model, settings.groq_enabled, settings.groq_context_window,
            settings.groq_input_cost_microusd_per_1k, settings.groq_output_cost_microusd_per_1k,
        ),
        (
            "zen", "zen-adapter", settings.zen_model, settings.zen_enabled, settings.zen_context_window,
            settings.zen_input_cost_microusd_per_1k, settings.zen_output_cost_microusd_per_1k,
        ),
        (
            "cloudflare", "cloudflare-adapter", settings.cloudflare_model, settings.cloudflare_workers_ai_enabled, settings.cloudflare_context_window,
            settings.cloudflare_input_cost_microusd_per_1k, settings.cloudflare_output_cost_microusd_per_1k,
        ),
        (
            "openrouter", "openrouter-adapter", settings.openrouter_model, settings.openrouter_enabled, settings.openrouter_context_window,
            settings.openrouter_input_cost_microusd_per_1k, settings.openrouter_output_cost_microusd_per_1k,
        ),
        (
            "nara", "nara-adapter", settings.nara_model, settings.nara_enabled, settings.nara_context_window,
            settings.nara_input_cost_microusd_per_1k, settings.nara_output_cost_microusd_per_1k,
        ),
        (
            "agentrouter", "agentrouter-adapter", settings.agentrouter_model, settings.agentrouter_enabled, settings.agentrouter_context_window,
            settings.agentrouter_input_cost_microusd_per_1k, settings.agentrouter_output_cost_microusd_per_1k,
        ),
        (
            "bluesminds", "bluesminds-adapter", settings.bluesminds_model, settings.bluesminds_enabled, settings.bluesminds_context_window,
            settings.bluesminds_input_cost_microusd_per_1k, settings.bluesminds_output_cost_microusd_per_1k,
        ),
    ]
    for short_key, provider_key, model_key, provider_enabled, context_window, input_rate, output_rate in external_specs:
        if not model_key:
            continue
        provider = providers[provider_key]
        active = settings.ai_external_providers_enabled and provider_enabled and provider.status == "active"
        provider_models[short_key] = _upsert_model(
            db,
            provider=provider,
            model_key=model_key,
            display_name=model_key,
            capability_class=(
                "fast_low_cost_text" if short_key == "nara"
                else "premium_reasoning" if short_key == "agentrouter"
                else "specialist_text" if short_key == "bluesminds"
                else "production_text"
            ),
            status="active" if active else "disabled",
            context_window=context_window,
            max_output_tokens=max(
                1200,
                settings.astra_personal_max_output_tokens,
                settings.astra_code_repair_max_output_tokens,
            ),
            external_provider=True,
            input_cost_microusd_per_1k=input_rate,
            output_cost_microusd_per_1k=output_rate,
        )

    _sync_astra_discovered_models(db, providers=providers, settings=settings)

    plan_code = current_plan_code(db, tenant.id)
    active_external_models = {
        key: model for key, model in provider_models.items()
        if key != "internal" and model.status == "active"
    }
    ordered_keys = _ordered_provider_keys(
        settings=settings,
        plan_code=plan_code,
        active_provider_keys=set(active_external_models),
    )
    ordered_models = [active_external_models[key] for key in ordered_keys]
    if not ordered_models:
        ordered_models = [internal_model]
    selected_model = ordered_models[0]
    fallback_models = ordered_models[1:]
    if selected_model.id != internal_model.id and not plan_code.startswith("astra_"):
        fallback_models.append(internal_model)

    policies = [
        ("text.safe_analysis", False, "governed text analysis"),
        ("text.company_brain_analysis", True, "permission-aware Company Brain analysis with citations"),
        (
            "text.agent_operational_review",
            False,
            "provider-backed operating-agent reasoning with no external actions",
        ),
        (
            "text.deep_research",
            False,
            "provider-backed synthesis over a governed research source packet with traceable citations",
        ),
        (
            "text.executive_analysis",
            False,
            "AI CEO executive analysis over tenant-scoped internal evidence with owner final authority",
        ),
        (
            "text.builder_blueprint",
            False,
            "governed website or software planning blueprint with no code execution, repository writes or deployment",
        ),
        (
            "text.marketing_content_package",
            False,
            "governed marketing, social and creative text package with no publishing, account writes, media generation or ad spend",
        ),
        (
            "text.media_production_package",
            False,
            "governed video or voice text planning package with no rendering, synthesis, transcription, voice cloning, uploads or publishing",
        ),
        (
            "text.customer_reply_draft",
            False,
            "governed customer reply drafting with no outbound delivery or connector credential access",
        ),
        (
            "text.finance_operating_summary",
            False,
            "governed finance operating summary with no payment, refund, subscription or webhook execution",
        ),
        (
            "text.company_operating_plan",
            False,
            "governed cross-company operating plan with no autonomous external action execution",
        ),
    ]
    for task_type, brain_retrieval, purpose in policies:
        policy = db.scalar(
            select(AIRoutePolicy).where(
                AIRoutePolicy.tenant_id == tenant.id,
                AIRoutePolicy.task_type == task_type,
            )
        )
        metadata = {
            "external_actions": False,
            "tools": False,
            "company_brain_retrieval": brain_retrieval,
            "purpose": purpose,
            "configured_primary_provider": settings.ai_primary_text_provider,
            "response_plan_code": plan_code,
            "provider_order": ordered_keys if selected_model.id != internal_model.id else ["internal"],
        }
        if policy is None:
            db.add(AIRoutePolicy(
                tenant_id=tenant.id,
                task_type=task_type,
                capability_class=selected_model.capability_class,
                primary_model_id=selected_model.id,
                fallback_model_ids=[model.id for model in fallback_models],
                max_input_chars=settings.ai_max_input_chars,
                max_output_tokens=max(
                    settings.astra_personal_max_output_tokens,
                    settings.astra_code_repair_max_output_tokens,
                ),
                max_cost_microusd=5_000_000,
                enabled=True,
                policy_metadata=metadata,
            ))
        else:
            policy.primary_model_id = selected_model.id
            policy.capability_class = selected_model.capability_class
            policy.fallback_model_ids = [model.id for model in fallback_models]
            policy.max_input_chars = settings.ai_max_input_chars
            policy.max_output_tokens = max(
                settings.astra_personal_max_output_tokens,
                settings.astra_code_repair_max_output_tokens,
            )
            policy.max_cost_microusd = 5_000_000
            policy.enabled = True
            policy.policy_metadata = {**(policy.policy_metadata or {}), **metadata}
    db.flush()


def select_route(db: Session, *, tenant_id: str, task_type: str) -> tuple[AIRoutePolicy, AIModelCatalog, AIProvider]:
    if task_type not in SAFE_TASK_TYPES:
        raise AIGatewayError("Task type is not enabled in the governed AI gateway")
    policy = db.scalar(
        select(AIRoutePolicy).where(
            AIRoutePolicy.tenant_id == tenant_id,
            AIRoutePolicy.task_type == task_type,
            AIRoutePolicy.enabled.is_(True),
        )
    )
    if policy is None:
        raise AIGatewayError("No enabled routing policy exists for this task type")
    model = db.scalar(
        select(AIModelCatalog).where(
            AIModelCatalog.id == policy.primary_model_id,
            AIModelCatalog.status == "active",
        )
    )
    if model is None:
        raise AIGatewayError("The routed model is unavailable")
    provider = db.scalar(
        select(AIProvider).where(
            AIProvider.id == model.provider_id,
            AIProvider.status == "active",
        )
    )
    if provider is None:
        raise AIGatewayError("The routed provider is unavailable")
    adapters = configured_adapters(db)
    if provider.adapter_type not in adapters:
        raise AIGatewayError("The provider adapter is not enabled or configured in this environment")
    if provider.external_execution and not external_provider_execution_enabled(db):
        raise AIGatewayError("External provider execution is disabled by configuration")
    return policy, model, provider


def select_route_candidates(
    db: Session, *, tenant_id: str, task_type: str
) -> list[tuple[AIRoutePolicy, AIModelCatalog, AIProvider]]:
    policy, primary_model, primary_provider = select_route(db, tenant_id=tenant_id, task_type=task_type)
    candidates: list[tuple[AIRoutePolicy, AIModelCatalog, AIProvider]] = [(policy, primary_model, primary_provider)]
    adapters = configured_adapters(db)
    for model_id in list(policy.fallback_model_ids or []):
        model = db.scalar(select(AIModelCatalog).where(AIModelCatalog.id == model_id, AIModelCatalog.status == "active"))
        if model is None:
            continue
        provider = db.scalar(select(AIProvider).where(AIProvider.id == model.provider_id, AIProvider.status == "active"))
        if provider is None or provider.adapter_type not in adapters:
            continue
        if provider.external_execution and not external_provider_execution_enabled(db):
            continue
        candidates.append((policy, model, provider))
    return [
        candidate
        for candidate in candidates
        if not _model_circuit_open(candidate[1])
    ]


def select_astra_route_candidates(
    db: Session,
    *,
    tenant_id: str,
    task_type: str,
    request_metadata: dict[str, Any] | None,
    image_inputs: list[dict[str, str]] | None,
) -> tuple[str, list[tuple[AIRoutePolicy, AIModelCatalog, AIProvider]]]:
    if task_type not in SAFE_TASK_TYPES:
        raise AIGatewayError("Task type is not enabled in the governed AI gateway")
    policy = db.scalar(
        select(AIRoutePolicy).where(
            AIRoutePolicy.tenant_id == tenant_id,
            AIRoutePolicy.task_type == task_type,
            AIRoutePolicy.enabled.is_(True),
        )
    )
    if policy is None:
        raise AIGatewayError("No enabled routing policy exists for this task type")

    profile = astra_route_profile(
        task_type=task_type,
        request_metadata=request_metadata,
        has_images=bool(image_inputs),
    )
    candidates: list[tuple[AIRoutePolicy, AIModelCatalog, AIProvider]] = []
    seen: set[tuple[str, str]] = set()
    for preference in route_preferences(profile):
        if preference.provider_key not in ASTRA_APPROVED_PROVIDER_KEYS:
            continue
        provider = db.scalar(
            select(AIProvider).where(
                AIProvider.provider_key == preference.provider_key,
                AIProvider.status == "active",
            )
        )
        if (
            provider is None
            or _provider_runtime_deferred(provider)
        ):
            continue
        model = db.scalar(
            select(AIModelCatalog).where(
                AIModelCatalog.provider_id == provider.id,
                AIModelCatalog.model_key == preference.model_key,
                AIModelCatalog.status == "active",
            )
        )
        if model is None or _model_circuit_open(model):
            continue
        metadata = dict(model.model_metadata or {})
        if image_inputs and not bool(metadata.get("astra_supports_vision")):
            continue
        try:
            configured_adapter_for_route(db, provider=provider, model=model)
        except Exception:
            continue
        key = (provider.provider_key, model.model_key)
        if key in seen:
            continue
        seen.add(key)
        candidates.append((policy, model, provider))

    # Recovery safety: keep Astra inside the approved provider boundary.
    #
    # Fast chat must not become dependent on only one surviving model.
    # If fewer than two preferred Fast candidates survive health,
    # configuration or discovery filters, top up from other active,
    # explicitly Astra-routing-eligible text models.
    minimum_candidate_count = (
        2
        if profile == "fast"
        else 1
    )

    if len(candidates) < minimum_candidate_count:
        models = db.scalars(
            select(AIModelCatalog).where(
                AIModelCatalog.status == "active"
            )
        ).all()

        for model in models:
            metadata = dict(model.model_metadata or {})

            if not bool(
                metadata.get("astra_routing_eligible")
            ):
                continue

            model_profiles = {
                str(value).strip().lower()
                for value in (metadata.get("astra_route_profiles") or [])
                if str(value).strip()
            }

            # Text fallback may borrow another curated text profile, but never
            # a model whose only governed Astra route is Vision.
            if (
                not image_inputs
                and model_profiles
                and model_profiles <= {"vision"}
            ):
                continue

            if (
                image_inputs
                and not bool(metadata.get("astra_supports_vision"))
            ):
                continue

            provider = db.get(
                AIProvider,
                model.provider_id,
            )

            if (
                provider is None
                or provider.status != "active"
                or _provider_runtime_deferred(provider)
                or provider.provider_key
                not in ASTRA_APPROVED_PROVIDER_KEYS
            ):
                continue

            if (
                profile == "fast"
                and provider.provider_key
                not in {
                    "bluesminds-adapter",
                    "agentrouter-adapter",
                }
            ):
                continue

            if _model_circuit_open(model):
                continue

            try:
                configured_adapter_for_route(
                    db,
                    provider=provider,
                    model=model,
                )
            except Exception:
                continue

            key = (
                provider.provider_key,
                model.model_key,
            )

            if key in seen:
                continue

            seen.add(key)

            candidates.append(
                (
                    policy,
                    model,
                    provider,
                )
            )

            if len(candidates) >= minimum_candidate_count:
                break

    # ASTRA BUILDER BOUNDED HALF-OPEN AVAILABILITY
    #
    # A foreground Build request must not fail immediately merely because all
    # otherwise approved Builder models are temporarily cooling down after
    # transient transport failures. If the normal governed selector produced
    # zero candidates, allow exactly one preferred Builder model to receive a
    # half-open probe.
    #
    # This does NOT change the route matrix, provider catalog or provider order.
    # It never bypasses authentication, quota, rate-limit, model-retirement,
    # permanent model/configuration failures, and it never applies to Smart,
    # Fast, Think, Business, Research, Coding or image routes.
    if (
        not candidates
        and profile == "builder"
        and not image_inputs
    ):
        builder_half_open: list[
            tuple[
                datetime,
                int,
                AIModelCatalog,
                AIProvider,
            ]
        ] = []

        now = utc_now()

        for preference_index, preference in enumerate(
            route_preferences(profile)
        ):
            if (
                preference.provider_key
                not in ASTRA_APPROVED_PROVIDER_KEYS
            ):
                continue

            provider = db.scalar(
                select(AIProvider).where(
                    AIProvider.provider_key
                    == preference.provider_key,
                    AIProvider.status == "active",
                )
            )

            if (
                provider is None
                or _provider_runtime_deferred(
                    provider,
                    now=now,
                )
            ):
                continue

            model = db.scalar(
                select(AIModelCatalog).where(
                    AIModelCatalog.provider_id
                    == provider.id,
                    AIModelCatalog.model_key
                    == preference.model_key,
                    AIModelCatalog.status == "active",
                )
            )

            if model is None:
                continue

            if not _model_circuit_open(
                model,
                now=now,
            ):
                # A healthy preferred model would already have been selected
                # by the normal path. Do not duplicate it here.
                continue

            circuit = _model_runtime_circuit(
                model
            )

            failure_kind = str(
                circuit.get(
                    "last_failure_kind"
                )
                or ""
            ).strip()

            if failure_kind not in {
                "timeout",
                "connection",
                "model_transport",
            }:
                continue

            cooldown_until = _parse_utc_datetime(
                circuit.get(
                    "cooldown_until"
                )
            )

            if (
                cooldown_until is None
                or cooldown_until <= now
            ):
                continue

            try:
                configured_adapter_for_route(
                    db,
                    provider=provider,
                    model=model,
                )
            except Exception:
                continue

            key = (
                provider.provider_key,
                model.model_key,
            )

            if key in seen:
                continue

            builder_half_open.append(
                (
                    cooldown_until,
                    preference_index,
                    model,
                    provider,
                )
            )

        if builder_half_open:
            (
                _cooldown_until,
                _preference_index,
                half_open_model,
                half_open_provider,
            ) = min(
                builder_half_open,
                key=lambda item: (
                    item[0],
                    item[1],
                ),
            )

            seen.add(
                (
                    half_open_provider.provider_key,
                    half_open_model.model_key,
                )
            )

            candidates.append(
                (
                    policy,
                    half_open_model,
                    half_open_provider,
                )
            )

    return profile, candidates



# Request-local model controls for Astra Fast.
#
# These are model capabilities, not customer phrase rules. They apply only
# when the gateway has already classified the turn as Fast. Deep/Reasoning
# routes retain the model's normal reasoning behavior.
_ASTRA_FAST_MODEL_REQUEST_OVERRIDES: dict[
    tuple[str, str],
    dict[str, Any],
] = {}


def _apply_astra_generation_overrides(
    adapter: Any,
    *,
    provider: AIProvider,
    model: AIModelCatalog,
    request_metadata: dict[str, Any] | None,
) -> Any:
    metadata = dict(
        request_metadata
        or {}
    )

    if not bool(
        metadata.get(
            "astra_fast_lane"
        )
    ):
        return adapter

    requested = (
        _ASTRA_FAST_MODEL_REQUEST_OVERRIDES.get(
            (
                provider.provider_key,
                model.model_key,
            )
        )
    )

    if not requested:
        return adapter

    current = dict(
        getattr(
            adapter,
            "request_overrides",
            {},
        )
        or {}
    )

    for key, value in requested.items():

        if isinstance(value, dict):
            merged = dict(
                current.get(key)
                or {}
            )
            merged.update(value)
            current[key] = merged
        else:
            current[key] = value

    adapter.request_overrides = current

    return adapter


def _execute_safe_text_analysis_once(
    db: Session,
    *,
    tenant_id: str,
    user_id: str | None,
    task_type: str,
    input_text: str,
    instruction: str | None,
    idempotency_key: str | None,
    max_output_tokens: int | None,
    request_metadata: dict[str, Any] | None = None,
    context_text: str | None = None,
    context_metadata: dict[str, Any] | None = None,
    context_output_data: dict[str, Any] | None = None,
    tool_config: dict[str, Any] | None = None,
    request_cost_ceiling_microusd: int | None = None,
    image_inputs: list[dict[str, str]] | None = None,
    stream_callback: Callable[[str], None] | None = None,
    route_override: tuple[AIRoutePolicy, AIModelCatalog, AIProvider] | None = None,
) -> tuple[AIExecution, AIModelCatalog, AIProvider]:
    if idempotency_key:
        existing = db.scalar(
            select(AIExecution).where(
                AIExecution.tenant_id == tenant_id,
                AIExecution.requested_by_user_id == user_id,
                AIExecution.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            model = db.get(AIModelCatalog, existing.model_id) if existing.model_id else None
            provider = db.get(AIProvider, existing.provider_id) if existing.provider_id else None
            if model is None or provider is None:
                raise AIGatewayError("Existing idempotent execution is incomplete")
            return existing, model, provider

    policy, model, provider = route_override or select_route(db, tenant_id=tenant_id, task_type=task_type)
    settings = get_settings()
    web_search_requested = bool(tool_config and tool_config.get("type") == "web_search")
    if tool_config and not web_search_requested:
        raise AIGatewayError("Unsupported governed AI tool configuration")
    if web_search_requested:
        if provider.adapter_type != "openai_responses":
            raise AIGatewayError("Governed live web search currently requires the OpenAI Responses adapter")
        if not settings.openai_web_search_enabled:
            raise AIGatewayError("OpenAI live web search is disabled by configuration")
    normalized = input_text.strip()
    safe_context = (context_text or "").strip()
    adapter_input = normalized
    if safe_context:
        adapter_input = f"USER REQUEST:\n{normalized}\n\nAPPROVED COMPANY BRAIN EVIDENCE:\n{safe_context}"
    if len(adapter_input) > policy.max_input_chars:
        raise AIGatewayError(
            f"Input plus approved context exceeds routing policy limit of {policy.max_input_chars} characters"
        )
    output_limit = min(max_output_tokens or policy.max_output_tokens, policy.max_output_tokens, model.max_output_tokens)
    image_estimated_tokens = sum(max(85, len(item.get("data_base64", "")) * 3 // 4 // 750) for item in (image_inputs or []))
    estimated_cost = calculate_cost_microusd(
        input_tokens=estimate_tokens(adapter_input + (instruction or "")) + image_estimated_tokens,
        output_tokens=output_limit,
        input_rate_per_1k=model.input_cost_microusd_per_1k,
        output_rate_per_1k=model.output_cost_microusd_per_1k,
    )
    if web_search_requested:
        estimated_cost += (
            settings.openai_web_search_max_tool_calls
            * settings.openai_web_search_cost_microusd_per_call
        )
    effective_cost_ceiling = policy.max_cost_microusd
    if request_cost_ceiling_microusd is not None:
        if request_cost_ceiling_microusd < 1:
            raise AIGatewayError("Request cost ceiling must be positive")
        effective_cost_ceiling = min(effective_cost_ceiling, request_cost_ceiling_microusd)
    if model.input_cost_microusd_per_1k or model.output_cost_microusd_per_1k or web_search_requested:
        if estimated_cost > effective_cost_ceiling:
            raise AIGatewayError("Estimated request cost exceeds the governed request cost ceiling")

    execution = AIExecution(
        tenant_id=tenant_id,
        requested_by_user_id=user_id,
        route_policy_id=policy.id,
        provider_id=provider.id,
        model_id=model.id,
        idempotency_key=idempotency_key,
        task_type=task_type,
        status="running",
        input_hash=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        input_preview=normalized[:317] + ("..." if len(normalized) > 317 else ""),
        input_characters=len(normalized),
        safety_classification="safe_text_only",
        external_actions_allowed=False,
        execution_metadata={
            **(request_metadata or {}),
            "instruction_supplied": bool(instruction),
            "router_capability_class": str(
                (request_metadata or {}).get("astra_route_profile") or policy.capability_class
            ),
            "external_tools": web_search_requested,
            "web_search_requested": web_search_requested,
            "web_search_external_access": web_search_requested,
            "governed_request_cost_ceiling_microusd": effective_cost_ceiling,
            "external_provider_execution": provider.external_execution,
            "company_brain_retrieval": bool(safe_context),
            "company_brain_context_characters": len(safe_context),
            "image_input_count": len(image_inputs or []),
            **(context_metadata or {}),
        },
        started_at=utc_now(),
    )
    db.add(execution)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AIGatewayError("Idempotency key already used") from exc

    try:
        adapter = configured_adapter_for_route(
            db,
            provider=provider,
            model=model,
        )

        adapter = _apply_astra_generation_overrides(
            adapter,
            provider=provider,
            model=model,
            request_metadata=request_metadata,
        )

        result = adapter.execute(
            input_text=adapter_input,
            instruction=instruction,
            max_output_tokens=output_limit,
            tool_config=tool_config,
            image_inputs=image_inputs,
            stream_callback=stream_callback,
        )
        _record_model_runtime_success(model)
        _record_provider_runtime_success(provider)
        cost = calculate_cost_microusd(
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            input_rate_per_1k=model.input_cost_microusd_per_1k,
            output_rate_per_1k=model.output_cost_microusd_per_1k,
        ) + int(result.additional_cost_microusd or 0)
        observed_web_search_calls = int(result.data.get("web_search_call_count") or 0)
        configured_web_search_call_cap = (
            int(settings.openai_web_search_max_tool_calls)
            if web_search_requested
            else 0
        )
        web_search_call_cap_exceeded = bool(
            web_search_requested
            and observed_web_search_calls > configured_web_search_call_cap
        )
        actual_cost_ceiling_exceeded = bool(
            (model.input_cost_microusd_per_1k or model.output_cost_microusd_per_1k or web_search_requested)
            and cost > effective_cost_ceiling
        )

        execution.output_text = result.text
        execution.output_data = {
            **result.data,
            "web_search_configured_max_tool_calls": configured_web_search_call_cap,
            "web_search_tool_call_cap_exceeded": web_search_call_cap_exceeded,
            "web_search_tool_call_overrun": max(
                0,
                observed_web_search_calls - configured_web_search_call_cap,
            ),
            **(context_output_data or {}),
        }
        execution.input_tokens = result.input_tokens
        execution.output_tokens = result.output_tokens
        execution.total_tokens = result.input_tokens + result.output_tokens
        execution.cost_microusd = cost
        execution.latency_ms = result.latency_ms
        execution.safety_classification = result.safety_classification
        execution.completed_at = utc_now()
        db.add(AIUsageLedger(
            tenant_id=tenant_id,
            execution_id=execution.id,
            provider_id=provider.id,
            model_id=model.id,
            input_tokens=execution.input_tokens,
            output_tokens=execution.output_tokens,
            total_tokens=execution.total_tokens,
            cost_microusd=execution.cost_microusd,
            cost_type="estimated" if cost else "provider_usage_unpriced",
        ))

        governance_failure = _metered_governance_failure(
            web_search_requested=web_search_requested,
            observed_web_search_calls=observed_web_search_calls,
            configured_web_search_call_cap=configured_web_search_call_cap,
            actual_cost_microusd=cost,
            effective_cost_ceiling_microusd=effective_cost_ceiling,
            metered_pricing_enabled=bool(
                model.input_cost_microusd_per_1k
                or model.output_cost_microusd_per_1k
                or web_search_requested
            ),
        )

        astra_customer_cost_overrun_preserved = (
            _should_preserve_astra_customer_cost_overrun(
                governance_failure=governance_failure,
                request_metadata=request_metadata,
                web_search_requested=web_search_requested,
            )
        )

        if astra_customer_cost_overrun_preserved:
            execution.output_data = {
                **dict(execution.output_data or {}),
                "astra_actual_cost_ceiling_exceeded": True,
                "astra_cost_overrun_preserved": True,
                "governed_request_cost_ceiling_microusd":
                    effective_cost_ceiling,
                "actual_cost_microusd": cost,
            }
            execution.execution_metadata = {
                **dict(execution.execution_metadata or {}),
                "astra_actual_cost_ceiling_exceeded": True,
                "astra_cost_overrun_preserved": True,
                "governed_request_cost_ceiling_microusd":
                    effective_cost_ceiling,
                "actual_cost_microusd": cost,
            }
            governance_failure = None

        if governance_failure:
            execution.status = "failed"
            execution.error_message = governance_failure
            record_audit_event(
                db,
                tenant_id=tenant_id,
                actor_user_id=user_id,
                action="ai.execution.failed",
                resource_type="ai_execution",
                resource_id=execution.id,
                outcome="failure",
                metadata={
                    "task_type": task_type,
                    "error": governance_failure,
                    "provider_key": provider.provider_key,
                    "model_key": model.model_key,
                    "total_tokens": execution.total_tokens,
                    "cost_microusd": execution.cost_microusd,
                    "external_provider_execution": provider.external_execution,
                    "web_search_requested": web_search_requested,
                    "web_search_executed": bool(result.data.get("web_search_executed")),
                    "web_search_call_count": observed_web_search_calls,
                    "web_search_configured_max_tool_calls": configured_web_search_call_cap,
                    "web_search_tool_call_cap_exceeded": web_search_call_cap_exceeded,
                    "additional_tool_cost_microusd": int(result.additional_cost_microusd or 0),
                    "actual_cost_ceiling_exceeded": actual_cost_ceiling_exceeded,
                    "governed_request_cost_ceiling_microusd": effective_cost_ceiling,
                    "metered_usage_preserved": True,
                    "external_actions": False,
                },
            )
            db.commit()
            db.refresh(execution)
            raise AIGatewayMeteredGovernanceError(governance_failure)

        execution.status = "completed"
        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action="ai.execution.completed",
            resource_type="ai_execution",
            resource_id=execution.id,
            metadata={
                "task_type": task_type,
                "provider_key": provider.provider_key,
                "model_key": model.model_key,
                "total_tokens": execution.total_tokens,
                "cost_microusd": execution.cost_microusd,
                "external_provider_execution": provider.external_execution,
                "web_search_executed": bool(result.data.get("web_search_executed")),
                "web_search_call_count": observed_web_search_calls,
                "web_search_configured_max_tool_calls": configured_web_search_call_cap,
                "web_search_tool_call_cap_exceeded": False,
                "additional_tool_cost_microusd": int(result.additional_cost_microusd or 0),
                "external_actions": False,
            },
        )
    except AIGatewayMeteredGovernanceError:
        raise
    except Exception as exc:
        failure_detail = (
            f"{type(exc).__name__} {exc}"
        ).casefold()

        fast_latency_timeout = bool(
            (request_metadata or {}).get(
                "astra_fast_lane"
            )
            and (
                "timeout" in failure_detail
                or "timed out" in failure_detail
            )
        )

        # A deliberately short Fast-mode deadline must not globally mark an
        # otherwise healthy provider as broken for Deep/Research workloads.
        if not fast_latency_timeout:
            _record_model_runtime_failure(
                model,
                str(exc),
            )
            _record_provider_runtime_failure(
                provider,
                str(exc),
            )
        execution.status = "failed"
        execution.error_message = str(exc)
        execution.completed_at = utc_now()
        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=user_id,
            action="ai.execution.failed",
            resource_type="ai_execution",
            resource_id=execution.id,
            outcome="failure",
            metadata={
                "task_type": task_type,
                "error": str(exc),
                "external_provider_execution": provider.external_execution,
                "web_search_requested": web_search_requested,
                "web_search_executed": False,
                "web_search_call_count": 0,
                "additional_tool_cost_microusd": 0,
                "external_actions": False,
            },
        )
        db.commit()
        raise
    db.commit()
    db.refresh(execution)
    return execution, model, provider


def _zen_free_request_allowed(
    *,
    task_type: str,
    request_metadata: dict[str, Any] | None,
    context_text: str | None,
    image_inputs: list[dict[str, str]] | None,
    tool_config: dict[str, Any] | None,
) -> bool:
    mode = str((request_metadata or {}).get("agent_mode") or "smart").lower()
    public_coding_task = mode == "coding" or task_type == "text.builder_blueprint"
    return bool(public_coding_task and not context_text and not image_inputs and not tool_config)



def _rank_fast_candidates_by_recent_runtime(
    db: Session,
    candidates,
):
    """
    Rank Astra Fast candidates using recent real runtime evidence.

    Static model preference remains the cold-start order, but a provider/model
    that has just timed out should not automatically be tried first again on
    every new conversational turn.

    This is request routing only. It does not disable providers, mutate model
    health, change database configuration, or affect Deep/Research routes.
    """
    ordered = list(candidates)

    if len(ordered) <= 1:
        return ordered

    pair_keys = {
        (
            candidate[2].id,
            candidate[1].id,
        )
        for candidate in ordered
    }

    provider_ids = {
        provider_id
        for provider_id, _model_id
        in pair_keys
    }

    model_ids = {
        model_id
        for _provider_id, model_id
        in pair_keys
    }

    recent_executions = list(
        db.scalars(
            select(AIExecution)
            .where(
                AIExecution.provider_id.in_(
                    provider_ids
                ),
                AIExecution.model_id.in_(
                    model_ids
                ),
            )
            .order_by(
                AIExecution.created_at.desc()
            )
            .limit(96)
        ).all()
    )

    history: dict[tuple[str, str], list[AIExecution]] = {
        key: []
        for key in pair_keys
    }

    for execution in recent_executions:
        metadata = dict(
            execution.execution_metadata
            or {}
        )

        # Deep reasoning, Research and other long-running executions must not
        # distort Smart/Fast routing latency history.
        if metadata.get(
            "astra_fast_lane"
        ) is not True:
            continue

        key = (
            execution.provider_id,
            execution.model_id,
        )

        bucket = history.get(key)

        if bucket is None:
            continue

        if len(bucket) < 8:
            bucket.append(execution)

    def median_latency(
        values: list[int],
    ) -> float:
        if not values:
            return 7000.0

        ordered_values = sorted(values)
        midpoint = len(ordered_values) // 2

        if len(ordered_values) % 2:
            return float(
                ordered_values[midpoint]
            )

        return (
            ordered_values[midpoint - 1]
            + ordered_values[midpoint]
        ) / 2.0

    def score(
        indexed_candidate,
    ):
        original_index, candidate = (
            indexed_candidate
        )

        _policy, model, provider = candidate

        recent = history.get(
            (
                provider.id,
                model.id,
            ),
            [],
        )

        if not recent:
            return (
                15000.0
                + original_index * 20.0,
                original_index,
            )

        successful_latencies = [
            int(item.latency_ms)
            for item in recent
            if (
                item.status == "completed"
                and int(
                    item.latency_ms or 0
                ) > 0
            )
        ]

        failures = sum(
            1
            for item in recent
            if item.status != "completed"
        )

        timeout_failures = sum(
            1
            for item in recent
            if (
                item.status != "completed"
                and (
                    "timeout"
                    in str(
                        item.error_message or ""
                    ).casefold()
                    or "timed out"
                    in str(
                        item.error_message or ""
                    ).casefold()
                )
            )
        )

        consecutive_failures = 0

        for item in recent:
            if item.status == "completed":
                break

            consecutive_failures += 1

        latest_success_bonus = (
            -1800.0
            if recent
            and recent[0].status == "completed"
            else 0.0
        )

        runtime_score = (
            median_latency(
                successful_latencies
            )
            + failures * 1400.0
            + timeout_failures * 2200.0
            + consecutive_failures * 2600.0
            + latest_success_bonus
        )

        return (
            runtime_score,
            original_index,
        )

    ranked = [
        candidate
        for _index, candidate
        in sorted(
            enumerate(ordered),
            key=score,
        )
    ]

    # Runtime evidence is authoritative during short Smart/Fast recovery.
    # If the native route has just timed out, a recently successful AgentRouter
    # model may temporarily lead instead of repeatedly paying the same timeout.
    return ranked


def execute_safe_text_analysis(
    db: Session,
    *,
    tenant_id: str,
    user_id: str | None,
    task_type: str,
    input_text: str,
    instruction: str | None,
    idempotency_key: str | None,
    max_output_tokens: int | None,
    request_metadata: dict[str, Any] | None = None,
    context_text: str | None = None,
    context_metadata: dict[str, Any] | None = None,
    context_output_data: dict[str, Any] | None = None,
    tool_config: dict[str, Any] | None = None,
    request_cost_ceiling_microusd: int | None = None,
    image_inputs: list[dict[str, str]] | None = None,
    stream_callback: Callable[[str], None] | None = None,
) -> tuple[AIExecution, AIModelCatalog, AIProvider]:
    plan_code = current_plan_code(db, tenant_id)
    # Only the public Astra surface gets the owner-approved two-provider
    # customer router. Business OS/internal jobs keep their separately governed
    # route policies even when the tenant also owns an Astra subscription.
    is_astra_customer = str((request_metadata or {}).get("surface") or "").startswith("astra")
    astra_profile = ""
    if is_astra_customer:
        astra_profile, candidates = select_astra_route_candidates(
            db,
            tenant_id=tenant_id,
            task_type=task_type,
            request_metadata=request_metadata,
            image_inputs=image_inputs,
        )
    else:
        candidates = select_route_candidates(db, tenant_id=tenant_id, task_type=task_type)
    if not candidates:
        if is_astra_customer:
            raise AIGatewayError("Astra's approved AI models are temporarily unavailable")
        raise AIGatewayError("All governed AI models for this route are temporarily cooling down after recent upstream failures")
    settings = runtime_settings(db)
    excluded_provider_keys = {
        str(value).strip()
        for value in (
            (request_metadata or {}).get(
                "excluded_provider_keys"
            )
            or []
        )
        if str(value).strip()
    }

    excluded_model_keys = {
        str(value).strip()
        for value in (
            (request_metadata or {}).get(
                "excluded_model_keys"
            )
            or []
        )
        if str(value).strip()
    }

    blocked_provider_keys: set[str] = set()
    errors: list[str] = []

    metadata = dict(
        request_metadata or {}
    )

    fast_lane = bool(
        is_astra_customer
        and astra_profile == "fast"
    )

    fast_lane_provider_keys = {
        "bluesminds-adapter",
        "agentrouter-adapter",
    }

    execution_tier = str(
        metadata.get(
            "astra_execution_tier"
        )
        or ""
    ).strip().lower()

    interactive_mode = str(
        metadata.get("agent_mode")
        or metadata.get("astra_agent_mode")
        or "smart"
    ).strip().lower()

    internal_fast_preflight = bool(
        metadata.get(
            "internal_semantic_resolver"
        )
        or metadata.get(
            "internal_attachment_reference_resolver"
        )
    )

    # Foreground Smart chat has a bounded wall-clock budget. Deep Research,
    # explicit Thinking/Pro, coding, builders and background work keep their
    # existing longer provider policy.
    interactive_deadline = bool(
        is_astra_customer
        and (
            internal_fast_preflight
            or fast_lane
            or (
                interactive_mode
                in {
                    "smart",
                    "smart_fast",
                }
                and execution_tier
                in {
                    "instant",
                    "standard",
                }
            )
        )
    )

    if internal_fast_preflight:
        interactive_budget_seconds = 4.0
    elif (
        bool(metadata.get("astra_structured_output_workload"))
        and interactive_mode in {"smart", "smart_fast"}
    ):
        interactive_budget_seconds = 45.0
    elif execution_tier == "instant" or fast_lane:
        # Healthy AgentRouter responses have recently landed around 4-13s.
        # The former 18s total budget could expire after one upstream miss
        # even while another healthy model remained available. This is only
        # a maximum wall-clock ceiling; stable-provider-first routing should
        # normally complete much earlier.
        interactive_budget_seconds = 30.0
    elif interactive_deadline:
        interactive_budget_seconds = 45.0
    else:
        interactive_budget_seconds = None

    deadline_started_raw = (
        metadata.get(
            "astra_interactive_turn_started_monotonic"
        )
        or metadata.get(
            "astra_fast_lane_turn_started_monotonic"
        )
    )

    try:
        deadline_started = float(
            deadline_started_raw
        )
    except (TypeError, ValueError):
        deadline_started = time.monotonic()

    quality_retry_provider_reuse = bool(
        is_astra_customer
        and (request_metadata or {}).get(
            "internal_quality_retry"
        )
        and excluded_provider_keys
    )

    # Normal quality retry prefers a genuinely different provider.
    # If every alternative transport fails, the previously rejected
    # provider may receive the stronger repair prompt as a last-resort
    # availability recovery. This does not accept its old rejected draft.
    candidate_attempts = [
        candidate
        for candidate in candidates
        if candidate[2].provider_key
        not in excluded_provider_keys
    ]

    if quality_retry_provider_reuse:
        candidate_attempts.extend(
            candidate
            for candidate in candidates
            if candidate[2].provider_key
            in excluded_provider_keys
        )

    # Smart/Fast routing reacts to recent observed latency and failure
    # history. This prevents a model that just timed out from being retried
    # first on every fresh user message.
    if fast_lane:
        candidate_attempts = (
            _rank_fast_candidates_by_recent_runtime(
                db,
                candidate_attempts,
            )
        )

        # Keep recent runtime evidence for ordering within the stable provider,
        # but do not allow the intermittently timing-out BluesMinds route to
        # jump ahead of both healthy AgentRouter transports.
        candidate_attempts = [
            *[
                candidate
                for candidate in candidate_attempts
                if candidate[2].provider_key
                == "agentrouter-adapter"
            ],
            *[
                candidate
                for candidate in candidate_attempts
                if candidate[2].provider_key
                != "agentrouter-adapter"
            ],
        ]

    if internal_fast_preflight:
        candidate_attempts = [
            candidate
            for candidate in candidate_attempts
            if candidate[2].provider_key
            == "bluesminds-adapter"
        ][:1]

        metadata[
            "astra_fast_preflight_native_only"
        ] = True

    # Try Again is a genuine alternate attempt, not an identical replay of
    # the same first candidate chain.
    if (
        (request_metadata or {}).get("regenerate")
        and len(candidate_attempts) > 1
    ):
        candidate_attempts = (
            candidate_attempts[1:]
            + candidate_attempts[:1]
        )

    # Interactive root recovery is the backend equivalent of the user's
    # successful manual Try Again. It is deliberately bounded to one duplicate
    # AgentRouter attempt, remains inside the original turn deadline, and runs
    # before the unstable BluesMinds last-resort route. It never creates a new
    # user message or a fresh foreground clock.
    root_auto_recovery = bool(
        is_astra_customer
        and interactive_deadline
        and not internal_fast_preflight
        and execution_tier in {"instant", "standard"}
        and interactive_mode in {"smart", "smart_fast"}
        and not metadata.get("regenerate")
        and not metadata.get("internal_quality_retry")
        and not metadata.get("internal_quality_revision")
        and not metadata.get("internal_quality_judge")
        and not metadata.get("internal_continuation")
    )

    root_recovery_reserve_seconds = (
        9.0
        if root_auto_recovery
        and (execution_tier == "instant" or fast_lane)
        else 10.0
        if root_auto_recovery
        else 0.0
    )

    root_recovery_insert_index: int | None = None

    if root_auto_recovery:
        recovery_model_order = (
            ("claude-opus-4-8", "gpt-5.6-sol")
            if astra_profile == "smart"
            else ("gpt-5.6-sol", "claude-opus-4-8")
        )

        recovery_candidate = next(
            (
                candidate
                for recovery_model_key in recovery_model_order
                for candidate in candidate_attempts
                if (
                    candidate[2].provider_key
                    == "agentrouter-adapter"
                    and candidate[1].model_key
                    == recovery_model_key
                )
            ),
            None,
        )

        if recovery_candidate is not None:
            root_recovery_insert_index = next(
                (
                    candidate_index
                    for candidate_index, candidate
                    in enumerate(candidate_attempts)
                    if candidate[2].provider_key
                    != "agentrouter-adapter"
                ),
                len(candidate_attempts),
            )
            candidate_attempts.insert(
                root_recovery_insert_index,
                recovery_candidate,
            )

    for index, candidate in enumerate(
        candidate_attempts
    ):
        _policy, _model, provider = candidate

        is_root_recovery_attempt = bool(
            root_recovery_insert_index is not None
            and index == root_recovery_insert_index
        )

        if provider.provider_key in blocked_provider_keys:
            errors.append(
                f"{provider.provider_key}: "
                "skipped after provider-wide runtime failure"
            )
            continue

        if _model.model_key in excluded_model_keys:
            errors.append(
                f"{provider.provider_key}/"
                f"{_model.model_key}: "
                "model skipped by governed retry"
            )
            continue

        if (
            fast_lane
            and provider.provider_key
            not in fast_lane_provider_keys
        ):
            errors.append(
                f"{provider.provider_key}: "
                "not eligible for Astra fast lane"
            )
            continue

        reused_rejected_provider = bool(
            provider.provider_key
            in excluded_provider_keys
        )
        if plan_code == "astra_free" and provider.provider_key == "zen-adapter" and settings.zen_free_public_coding_only:
            if not _zen_free_request_allowed(
                task_type=task_type,
                request_metadata=request_metadata,
                context_text=context_text,
                image_inputs=image_inputs,
                tool_config=tool_config,
            ):
                errors.append(f"{provider.provider_key}: skipped because Zen free is restricted to public non-sensitive coding prompts")
                continue
        if image_inputs:
            model_metadata = dict(_model.model_metadata or {})
            if not bool(model_metadata.get("astra_supports_vision")):
                errors.append(f"{provider.provider_key}/{_model.model_key}: image input unsupported")
                continue
        effective_ceiling = request_cost_ceiling_microusd
        if plan_code == "astra_free" and provider.provider_key == "openai-free-adapter":
            allowed, reason = openai_emergency_budget_available(db, user_id=user_id)
            if not allowed:
                errors.append(f"{provider.provider_key}: {reason}")
                continue
            configured_ceiling = settings.astra_free_openai_request_cost_ceiling_microusd
            effective_ceiling = configured_ceiling if effective_ceiling is None else min(effective_ceiling, configured_ceiling)
        provider_timeout_seconds: float | None = None

        if (
            interactive_deadline
            and interactive_budget_seconds
            is not None
        ):
            elapsed_seconds = max(
                0.0,
                time.monotonic()
                - deadline_started,
            )

            remaining_seconds = (
                interactive_budget_seconds
                - elapsed_seconds
            )

            if remaining_seconds <= 0.25:
                errors.append(
                    "Astra interactive turn budget exhausted"
                )
                break

            available_for_attempt_seconds = (
                remaining_seconds
            )

            if (
                root_auto_recovery
                and root_recovery_insert_index is not None
                and index < root_recovery_insert_index
            ):
                # Keep a real rescue slice instead of allowing the first round
                # to spend the whole 30-second foreground ceiling.
                available_for_attempt_seconds = (
                    remaining_seconds
                    - root_recovery_reserve_seconds
                )

                if available_for_attempt_seconds <= 0.25:
                    errors.append(
                        "Astra root recovery reserve reached"
                    )
                    continue

            if internal_fast_preflight:
                attempt_cap_seconds = 2.75

            elif execution_tier == "instant" or fast_lane:
                if (
                    provider.provider_key
                    == "bluesminds-adapter"
                ):
                    if (
                        model.model_key
                        == "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
                    ):
                        # Qualified emergency text fallback. Reliability takes
                        # precedence over the generic 3.5s BluesMinds Fast cap
                        # while AgentRouter is unavailable.
                        attempt_cap_seconds = 15.0
                    else:
                        attempt_cap_seconds = 3.5
                elif (
                    provider.provider_key
                    == "agentrouter-adapter"
                ):
                    # Do not kill a healthy official CLI transport just before
                    # its observed 11-13s completion range.
                    attempt_cap_seconds = 16.0
                else:
                    attempt_cap_seconds = 6.0

            else:
                if (
                    provider.provider_key
                    == "bluesminds-adapter"
                ):
                    attempt_cap_seconds = 15.0
                else:
                    attempt_cap_seconds = 24.0

            if is_root_recovery_attempt:
                # Exactly one bounded automatic rescue. The total foreground
                # budget is unchanged; this uses only the reserved remainder.
                attempt_cap_seconds = min(
                    attempt_cap_seconds,
                    root_recovery_reserve_seconds,
                )
            elif (
                root_auto_recovery
                and (
                    execution_tier == "instant"
                    or fast_lane
                )
                and provider.provider_key
                == "agentrouter-adapter"
            ):
                # Preserve enough time for the second AgentRouter path and the
                # final rescue while still allowing the healthy 6-12s range.
                attempt_cap_seconds = min(
                    attempt_cap_seconds,
                    14.0,
                )

            provider_timeout_seconds = max(
                0.25,
                min(
                    attempt_cap_seconds,
                    available_for_attempt_seconds,
                ),
            )

        if is_root_recovery_attempt:
            attempt_key = (
                f"{(idempotency_key or 'astra')[:135]}"
                ":root-recovery-1"
            )[:180]
        else:
            attempt_key = (
                idempotency_key
                if index == 0
                else (
                    f"{(idempotency_key or 'astra')[:140]}"
                    f"-fallback-{index}"
                )[:180]
            )
        attempt_metadata = {
            **(request_metadata or {}),
            "provider_fallback_attempt": index + 1,
            "provider_fallback_count": len(candidate_attempts),
            "provider_fallback_key": provider.provider_key,
            "astra_root_recovery_eligible":
                root_auto_recovery,
            "astra_root_recovery_attempted":
                is_root_recovery_attempt,
            "astra_root_recovery_attempt": (
                1
                if is_root_recovery_attempt
                else 0
            ),
            "astra_root_recovery_reserve_seconds": (
                root_recovery_reserve_seconds
                if root_auto_recovery
                else None
            ),
            "quality_retry_reused_rejected_provider":
                reused_rejected_provider,
            "response_plan_code": plan_code,
            "astra_route_profile": astra_profile if is_astra_customer else None,
            "astra_two_provider_only": is_astra_customer,
            "astra_fast_lane": fast_lane,
            "astra_fast_thinking_disabled": False,
            "astra_fast_dynamic_routing": fast_lane,
            "astra_fast_dynamic_rank": (
                index + 1
                if fast_lane
                else None
            ),
            "astra_fast_lane_emergency_rescue": bool(
                fast_lane
                and provider.provider_key
                == "agentrouter-adapter"
            ),
            "astra_provider_timeout_seconds":
                provider_timeout_seconds,
            "astra_fast_lane_budget_seconds": (
                interactive_budget_seconds
                if fast_lane
                else None
            ),
            "astra_interactive_deadline": (
                interactive_deadline
            ),
            "astra_interactive_budget_seconds": (
                interactive_budget_seconds
            ),
            "astra_interactive_execution_tier": (
                execution_tier
                or None
            ),
            "astra_internal_fast_preflight": (
                internal_fast_preflight
            ),
        }
        try:
            with provider_timeout_scope(
                provider_timeout_seconds
            ):
                execution, selected_model, selected_provider = _execute_safe_text_analysis_once(
                    db, tenant_id=tenant_id, user_id=user_id, task_type=task_type,
                    input_text=input_text, instruction=instruction, idempotency_key=attempt_key,
                    max_output_tokens=max_output_tokens, request_metadata=attempt_metadata,
                    context_text=context_text, context_metadata=context_metadata,
                    context_output_data=context_output_data, tool_config=tool_config,
                    request_cost_ceiling_microusd=effective_ceiling, image_inputs=image_inputs,
                    stream_callback=stream_callback, route_override=candidate,
                )
            if execution.status == "completed":
                if is_root_recovery_attempt:
                    execution.execution_metadata = {
                        **dict(
                            execution.execution_metadata
                            or {}
                        ),
                        "astra_root_recovery_succeeded":
                            True,
                        "astra_root_recovery_provider":
                            selected_provider.provider_key,
                        "astra_root_recovery_model":
                            selected_model.model_key,
                    }
                return execution, selected_model, selected_provider
            errors.append(f"{provider.provider_key}: execution status {execution.status}")
        except AIGatewayMeteredGovernanceError:
            raise
        except Exception as exc:
            db.rollback()

            # Progressive output is already customer-visible. Once an attempt
            # has released visible text, never append a second provider's
            # answer into the same stream after a mid-generation failure.
            visible_stream_started = bool(
                getattr(
                    stream_callback,
                    "released",
                    False,
                )
            )

            if visible_stream_started:
                raise AIGatewayError(
                    "Astra response stream was interrupted "
                    "after partial output"
                ) from exc

            # If the failed provider had only produced an unreleased guarded
            # prefix, discard it before trying another provider. This prevents
            # fragments from different models being concatenated.
            reset_for_fallback = getattr(
                stream_callback,
                "reset_for_fallback",
                None,
            )

            if callable(reset_for_fallback):
                reset_for_fallback()

            kind, _health, _quota = classify_provider_failure(str(exc))
            if kind in {"quota", "authentication", "configuration"}:
                blocked_provider_keys.add(provider.provider_key)
            errors.append(f"{provider.provider_key}: {type(exc).__name__}: {str(exc)[:240]}")
    detail = "; ".join(errors[-4:]) or "No configured provider was available"
    raise AIGatewayError(f"All governed AI providers were unavailable: {detail}")


def usage_summary(db: Session, *, tenant_id: str, period_days: int) -> dict[str, Any]:
    since = utc_now() - timedelta(days=period_days)
    row = db.execute(
        select(
            func.count(AIExecution.id),
            func.sum(AIExecution.input_tokens),
            func.sum(AIExecution.output_tokens),
            func.sum(AIExecution.total_tokens),
            func.sum(AIExecution.cost_microusd),
        ).where(AIExecution.tenant_id == tenant_id, AIExecution.created_at >= since)
    ).one()
    successful = int(db.scalar(
        select(func.count()).select_from(AIExecution).where(
            AIExecution.tenant_id == tenant_id,
            AIExecution.created_at >= since,
            AIExecution.status == "completed",
        )
    ) or 0)
    failed = int(db.scalar(
        select(func.count()).select_from(AIExecution).where(
            AIExecution.tenant_id == tenant_id,
            AIExecution.created_at >= since,
            AIExecution.status == "failed",
        )
    ) or 0)
    model_rows = db.execute(
        select(
            AIModelCatalog.model_key,
            AIModelCatalog.display_name,
            func.count(AIUsageLedger.id),
            func.sum(AIUsageLedger.total_tokens),
            func.sum(AIUsageLedger.cost_microusd),
        )
        .join(AIUsageLedger, AIUsageLedger.model_id == AIModelCatalog.id)
        .where(AIUsageLedger.tenant_id == tenant_id, AIUsageLedger.occurred_at >= since)
        .group_by(AIModelCatalog.model_key, AIModelCatalog.display_name)
        .order_by(func.sum(AIUsageLedger.cost_microusd).desc())
    ).all()
    cost = int(row[4] or 0)
    return {
        "period_days": period_days,
        "execution_count": int(row[0] or 0),
        "successful_count": successful,
        "failed_count": failed,
        "input_tokens": int(row[1] or 0),
        "output_tokens": int(row[2] or 0),
        "total_tokens": int(row[3] or 0),
        "cost_microusd": cost,
        "cost_usd": round(cost / 1_000_000, 6),
        "by_model": [
            {
                "model_key": r[0],
                "model_name": r[1],
                "execution_count": int(r[2] or 0),
                "total_tokens": int(r[3] or 0),
                "cost_microusd": int(r[4] or 0),
            }
            for r in model_rows
        ],
    }
