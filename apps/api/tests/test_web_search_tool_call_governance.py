from __future__ import annotations

from pathlib import Path

from app.services.ai_gateway import _metered_governance_failure


def test_metered_governance_rejects_web_search_call_overrun():
    failure = _metered_governance_failure(
        web_search_requested=True,
        observed_web_search_calls=3,
        configured_web_search_call_cap=2,
        actual_cost_microusd=142180,
        effective_cost_ceiling_microusd=250000,
        metered_pricing_enabled=True,
    )
    assert failure == (
        "Provider exceeded governed web-search tool-call cap: observed 3, allowed 2"
    )


def test_metered_governance_rejects_actual_cost_overrun():
    failure = _metered_governance_failure(
        web_search_requested=True,
        observed_web_search_calls=2,
        configured_web_search_call_cap=2,
        actual_cost_microusd=260000,
        effective_cost_ceiling_microusd=250000,
        metered_pricing_enabled=True,
    )
    assert failure == "Actual metered cost exceeded the governed request cost ceiling"


def test_metered_governance_accepts_within_both_caps():
    assert _metered_governance_failure(
        web_search_requested=True,
        observed_web_search_calls=2,
        configured_web_search_call_cap=2,
        actual_cost_microusd=142180,
        effective_cost_ceiling_microusd=250000,
        metered_pricing_enabled=True,
    ) is None


def test_gateway_preserves_metered_usage_before_fail_closed_raise():
    source = Path("app/services/ai_gateway.py").read_text(encoding="utf-8")
    assert "AIGatewayMeteredGovernanceError" in source
    assert "web_search_tool_call_cap_exceeded" in source
    assert "metered_usage_preserved" in source
    assert "db.add(AIUsageLedger(" in source
    assert source.index("db.add(AIUsageLedger(") < source.index("raise AIGatewayMeteredGovernanceError(governance_failure)")


def test_adapter_reports_observed_overrun_without_clamping_cost():
    source = Path("app/services/ai_provider_adapters.py").read_text(encoding="utf-8")
    assert "web_search_configured_max_tool_calls" in source
    assert "web_search_tool_call_cap_exceeded" in source
    assert "web_search_tool_call_overrun" in source
    assert "int(web_metadata[\"web_search_call_count\"])" in source
