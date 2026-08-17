from __future__ import annotations

from app.services.ai_provider_control import (
    HEALTH_GATED_PROVIDER_KEYS,
    classify_provider_failure,
    discover_provider_models,
    provider_health_metadata,
)


def test_new_router_providers_are_health_gated() -> None:
    assert HEALTH_GATED_PROVIDER_KEYS == {
        "nara-adapter",
        "agentrouter-adapter",
        "bluesminds-adapter",
    }


def test_provider_failure_classification_separates_quota_auth_and_connection() -> None:
    assert classify_provider_failure("weekly usage limit reached")[0] == "quota"
    assert classify_provider_failure("HTTP 401 unauthorized client")[0] == "authentication"
    assert classify_provider_failure("ConnectError connection reset by peer")[0] == "connection"
    assert classify_provider_failure("HTTP 429 rate limit")[0] == "rate_limit"


def test_provider_health_metadata_requires_a_pass_before_routing() -> None:
    failed = provider_health_metadata(ok=False, previous={}, error="HTTP 401 unauthorized")
    assert failed["last_test_status"] == "failed"
    assert failed["routing_ready"] is False
    passed = provider_health_metadata(ok=True, previous=failed)
    assert passed["last_test_status"] == "passed"
    assert passed["routing_ready"] is True
    assert passed["consecutive_failures"] == 0


def test_agentrouter_discovery_keeps_verified_claude_code_transport_without_raw_http() -> None:
    result = discover_provider_models(
        provider_key="agentrouter-adapter",
        api_base_url="https://agentrouter.org",
        api_key="test-key",
        current_model="claude-opus-4-8",
    )
    assert result.ok is True
    assert result.models == ["claude-opus-4-8"]
    assert result.source == "configured_claude_code_transport"
