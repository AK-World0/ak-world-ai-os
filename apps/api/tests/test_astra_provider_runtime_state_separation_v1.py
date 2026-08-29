from __future__ import annotations

from types import SimpleNamespace

from app.services.ai_gateway import (
    _provider_runtime_deferred,
    _record_provider_runtime_failure,
    _record_provider_runtime_success,
)
from app.services.ai_provider_adapters import (
    AgentRouterClaudeCodeAdapter,
    AgentRouterCodexResponsesAdapter,
)
from app.services.ai_provider_control import (
    classify_provider_failure,
)


def test_exact_budget_pool_402_is_quota() -> None:
    assert classify_provider_failure(
        "API Error: 402 Budget pool quota has been exhausted."
    ) == ("quota", "degraded", "exhausted")


def test_runtime_failure_does_not_corrupt_admin_health() -> None:
    provider = SimpleNamespace(
        status="active",
        provider_metadata={
            "owner_enabled": True,
            "configured": True,
            "last_test_status": "passed",
            "routing_ready": True,
        },
    )

    _record_provider_runtime_failure(
        provider,
        "API Error: 402 Budget pool quota has been exhausted.",
    )

    assert provider.status == "active"
    assert provider.provider_metadata["last_test_status"] == "passed"
    assert provider.provider_metadata["routing_ready"] is True
    assert provider.provider_metadata["runtime_failure_kind"] == "quota"
    assert provider.provider_metadata["runtime_quota_state"] == "exhausted"
    assert provider.provider_metadata["runtime_deferred_until"]
    assert _provider_runtime_deferred(provider)


def test_runtime_success_preserves_admin_state() -> None:
    provider = SimpleNamespace(
        status="disabled",
        provider_metadata={
            "owner_enabled": False,
            "configured": True,
            "last_test_status": "passed",
            "routing_ready": False,
            "runtime_failure_kind": "quota",
            "runtime_quota_state": "exhausted",
            "runtime_consecutive_failures": 2,
            "runtime_deferred_until": "2999-01-01T00:00:00+00:00",
        },
    )

    _record_provider_runtime_success(provider)

    assert provider.status == "disabled"
    assert provider.provider_metadata["owner_enabled"] is False
    assert provider.provider_metadata["routing_ready"] is False
    assert provider.provider_metadata["last_test_status"] == "passed"
    assert provider.provider_metadata["runtime_failure_kind"] == ""
    assert provider.provider_metadata["runtime_deferred_until"] == ""
    assert not _provider_runtime_deferred(provider)


def test_codex_nonzero_prefers_structured_stdout() -> None:
    adapter = AgentRouterCodexResponsesAdapter(
        SimpleNamespace(),
        provider_name="AgentRouter",
        api_base_url="https://agentrouter.org",
        api_key="secret",
        model="gpt-5.6-sol",
    )

    stdout = "\n".join([
        '{"type":"thread.started","thread_id":"t1"}',
        '{"type":"error","message":"unexpected status 402 Payment Required: Budget pool quota has been exhausted."}',
        '{"type":"turn.failed","error":{"message":"unexpected status 402 Payment Required: Budget pool quota has been exhausted."}}',
    ])

    detail = adapter._failure_detail(
        stdout=stdout,
        stderr="WARNING: could not create PATH aliases",
        exit_code=1,
    )

    assert "Budget pool quota has been exhausted" in detail
    assert "PATH aliases" not in detail


def test_claude_nonzero_prefers_structured_stdout() -> None:
    adapter = AgentRouterClaudeCodeAdapter(
        SimpleNamespace(),
        provider_name="AgentRouter",
        api_base_url="https://agentrouter.org",
        api_key="secret",
        model="claude-opus-4-8",
    )

    detail = adapter._failure_detail(
        stdout=(
            '{"is_error":true,"api_error_status":402,'
            '"result":"API Error: 402 Budget pool quota has been exhausted."}'
        ),
        stderr="harmless wrapper warning",
        exit_code=1,
    )

    assert "Budget pool quota has been exhausted" in detail
    assert "wrapper warning" not in detail
