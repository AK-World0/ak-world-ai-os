from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

HEALTH_GATED_PROVIDER_KEYS = frozenset({
    "nara-adapter",
    "agentrouter-adapter",
    "bluesminds-adapter",
})

PROVIDER_SECRET_SCOPES = {
    "nara-adapter": "ai:nara",
    "agentrouter-adapter": "ai:agentrouter",
    "bluesminds-adapter": "ai:bluesminds",
}

PROVIDER_CAPABILITIES = {
    "nara-adapter": ["fast_text", "summarization", "free_pool", "fallback"],
    "agentrouter-adapter": ["premium_reasoning", "architecture", "quality_review", "coding"],
    "bluesminds-adapter": ["specialist_text", "coding", "fallback"],
}


@dataclass(frozen=True)
class ProviderModelDiscoveryResult:
    ok: bool
    models: list[str]
    source: str
    message: str


def provider_capabilities(provider_key: str) -> list[str]:
    return list(PROVIDER_CAPABILITIES.get(provider_key, []))


def classify_provider_failure(message: str) -> tuple[str, str, str]:
    value = (message or "").lower()
    if any(token in value for token in ("end of life", "reached its end of life", "http 410")):
        return "model_retired", "degraded", "unknown"
    if any(token in value for token in (
        "insufficient credits", "payment required", "top up your balance",
        "top up", "insufficient balance", "weekly usage limit",
        "quota exceeded", "usage limit", "insufficient quota",
        "budget pool quota", "quota has been exhausted", "402 payment required",
    )):
        return "quota", "degraded", "exhausted"
    if any(token in value for token in (
        "returned a non-json response", "returned no text output",
        "invalid json response", "empty response body",
    )):
        return "model_transport", "degraded", "unknown"
    if "429" in value or "rate limit" in value or "too many requests" in value:
        return "rate_limit", "degraded", "throttled"
    if any(token in value for token in ("401", "403", "unauthorized", "unauthenticated", "invalid api key", "forbidden")):
        return "authentication", "blocked", "unknown"
    if any(token in value for token in (
        "model not found", "unknown model", "invalid model", "received model group",
        "not found for account",
    )):
        return "model", "degraded", "unknown"
    if any(token in value for token in ("timeout", "timed out")):
        return "timeout", "degraded", "unknown"
    if any(token in value for token in ("connecterror", "connection reset", "connection refused", "name or service not known", "dns")):
        return "connection", "degraded", "unknown"
    if any(token in value for token in ("disabled or not fully configured", "missing", "not configured")):
        return "configuration", "blocked", "unknown"
    return "provider_error", "degraded", "unknown"


def sanitize_provider_error(message: str, *, secret: str = "") -> str:
    value = (message or "Provider request failed").strip()
    if secret:
        value = value.replace(secret, "[REDACTED]")
    value = value.replace("\x00", " ")
    return value[:1000]


def provider_health_metadata(
    *,
    ok: bool,
    previous: dict[str, Any] | None = None,
    error: str = "",
) -> dict[str, Any]:
    previous = dict(previous or {})
    if ok:
        return {
            "last_test_status": "passed",
            "last_error": "",
            "health_state": "healthy",
            "quota_state": "available",
            "failure_kind": "",
            "consecutive_failures": 0,
            "routing_ready": True,
        }
    kind, health, quota = classify_provider_failure(error)
    return {
        "last_test_status": "failed",
        "last_error": error[:1000],
        "health_state": health,
        "quota_state": quota,
        "failure_kind": kind,
        "consecutive_failures": int(previous.get("consecutive_failures") or 0) + 1,
        "routing_ready": False,
    }


def _openai_models_endpoint(api_base_url: str) -> str:
    base = api_base_url.rstrip("/")
    return f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"


def _model_ids(payload: Any) -> list[str]:
    rows: list[Any]
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        rows = payload["data"]
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    values: set[str] = set()
    for item in rows:
        if isinstance(item, str):
            candidate = item.strip()
        elif isinstance(item, dict):
            candidate = str(item.get("id") or item.get("model") or item.get("name") or "").strip()
        else:
            candidate = ""
        if candidate:
            values.add(candidate)
    return sorted(values, key=str.lower)[:300]


def discover_provider_models(
    *,
    provider_key: str,
    api_base_url: str,
    api_key: str,
    current_model: str,
    timeout_seconds: float = 20.0,
) -> ProviderModelDiscoveryResult:
    if provider_key == "agentrouter-adapter":
        models = [current_model] if current_model else []
        return ProviderModelDiscoveryResult(
            ok=bool(models),
            models=models,
            source="configured_claude_code_transport",
            message=(
                "AgentRouter direct model discovery is intentionally disabled because the verified "
                "integration uses the official Claude Code transport. The configured model remains available."
            ),
        )
    if provider_key not in {"nara-adapter", "bluesminds-adapter"}:
        models = [current_model] if current_model else []
        return ProviderModelDiscoveryResult(
            ok=bool(models),
            models=models,
            source="configured_only",
            message="Automatic model discovery is not enabled for this provider.",
        )
    if not api_key or not api_base_url:
        return ProviderModelDiscoveryResult(False, [], "openai_compatible_models", "Provider credentials are not configured.")

    endpoint = _openai_models_endpoint(api_base_url)
    try:
        response = httpx.get(
            endpoint,
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            timeout=timeout_seconds,
            follow_redirects=True,
        )
    except httpx.HTTPError as exc:
        return ProviderModelDiscoveryResult(
            False,
            [current_model] if current_model else [],
            "openai_compatible_models",
            f"Model discovery connection failed: {type(exc).__name__}: {str(exc)[:300]}",
        )
    if response.status_code >= 400:
        body = response.text.strip().replace("\n", " ")[:400]
        return ProviderModelDiscoveryResult(
            False,
            [current_model] if current_model else [],
            "openai_compatible_models",
            f"Model discovery failed with HTTP {response.status_code}: {body}",
        )
    try:
        models = _model_ids(response.json())
    except ValueError:
        models = []
    if not models:
        return ProviderModelDiscoveryResult(
            False,
            [current_model] if current_model else [],
            "openai_compatible_models",
            "Provider returned no discoverable model IDs.",
        )
    return ProviderModelDiscoveryResult(
        True,
        models,
        "openai_compatible_models",
        f"Discovered {len(models)} model(s).",
    )
