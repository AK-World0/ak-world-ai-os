from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import app.services.agent_spend_governor as governor


def _settings(**overrides):
    values = {
        "ai_agent_spend_governor_enabled": True,
        "ai_agent_global_daily_budget_microusd": 300_000,
        "ai_agent_global_monthly_budget_microusd": 3_000_000,
        "ai_agent_per_agent_daily_budget_microusd": 100_000,
        "ai_agent_min_paid_run_interval_seconds": 14_400,
        "ai_agent_skip_unchanged_evidence": True,
        "ai_agent_circuit_breaker_failures": 2,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _snapshot(**overrides):
    values = {
        "global_daily_spend_microusd": 0,
        "global_monthly_spend_microusd": 0,
        "agent_daily_spend_microusd": 0,
        "consecutive_failures": 0,
        "seconds_since_last_success": None,
        "last_success_evidence_fingerprint": None,
    }
    values.update(overrides)
    return governor.AgentSpendSnapshot(**values)


def test_evidence_fingerprint_ignores_volatile_runtime_fields():
    first = governor.stable_evidence_fingerprint(
        {
            "agent_key": "ak-operations-manager",
            "projects": 3,
            "generated_at": "2026-07-20T10:00:00Z",
            "external_ai": False,
            "external_execution": False,
            "outbound_enabled": False,
        }
    )
    second = governor.stable_evidence_fingerprint(
        {
            "agent_key": "ak-operations-manager",
            "projects": 3,
            "generated_at": "2026-07-20T12:00:00Z",
            "external_ai": True,
            "external_execution": False,
            "outbound_enabled": False,
        }
    )
    changed = governor.stable_evidence_fingerprint(
        {
            "agent_key": "ak-operations-manager",
            "projects": 4,
        }
    )

    assert first == second
    assert first != changed


def test_global_daily_budget_fails_closed(monkeypatch):
    monkeypatch.setattr(
        governor,
        "get_settings",
        lambda: _settings(),
    )

    decision = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=60_000,
        evidence_fingerprint="new",
        snapshot=_snapshot(
            global_daily_spend_microusd=250_000,
        ),
        manual_override=False,
    )

    assert decision.allowed is False
    assert decision.reason == "global_daily_budget_exceeded"


def test_per_agent_daily_budget_fails_closed(monkeypatch):
    monkeypatch.setattr(
        governor,
        "get_settings",
        lambda: _settings(),
    )

    decision = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=60_000,
        evidence_fingerprint="new",
        snapshot=_snapshot(
            agent_daily_spend_microusd=50_000,
        ),
        manual_override=False,
    )

    assert decision.allowed is False
    assert decision.reason == "per_agent_daily_budget_exceeded"


def test_cooldown_and_unchanged_evidence_skip_paid_calls(monkeypatch):
    monkeypatch.setattr(
        governor,
        "get_settings",
        lambda: _settings(),
    )

    cooldown = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=50_000,
        evidence_fingerprint="changed",
        snapshot=_snapshot(
            seconds_since_last_success=3_600,
            last_success_evidence_fingerprint="old",
        ),
        manual_override=False,
    )
    assert cooldown.allowed is False
    assert cooldown.reason == "cooldown_active"

    unchanged = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=50_000,
        evidence_fingerprint="same",
        snapshot=_snapshot(
            seconds_since_last_success=20_000,
            last_success_evidence_fingerprint="same",
        ),
        manual_override=False,
    )
    assert unchanged.allowed is False
    assert unchanged.reason == "unchanged_evidence"


def test_circuit_breaker_blocks_until_controlled_override(monkeypatch):
    monkeypatch.setattr(
        governor,
        "get_settings",
        lambda: _settings(),
    )

    blocked = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=50_000,
        evidence_fingerprint="changed",
        snapshot=_snapshot(
            consecutive_failures=2,
        ),
        manual_override=False,
    )
    assert blocked.allowed is False
    assert blocked.reason == "circuit_breaker_open"

    override = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=50_000,
        evidence_fingerprint="changed",
        snapshot=_snapshot(
            consecutive_failures=2,
            seconds_since_last_success=60,
            last_success_evidence_fingerprint="changed",
        ),
        manual_override=True,
    )
    assert override.allowed is True
    assert override.reason == "allowed"


def test_manual_override_never_bypasses_budget(monkeypatch):
    monkeypatch.setattr(
        governor,
        "get_settings",
        lambda: _settings(),
    )

    decision = governor.decide_agent_spend_policy(
        estimated_run_cost_microusd=60_000,
        evidence_fingerprint="changed",
        snapshot=_snapshot(
            global_daily_spend_microusd=250_000,
            consecutive_failures=9,
        ),
        manual_override=True,
    )

    assert decision.allowed is False
    assert decision.reason == "global_daily_budget_exceeded"


def test_effective_spend_uses_actual_for_success_and_reservation_for_failure():
    success = SimpleNamespace(
        status="completed",
        result={
            "intelligence": {
                "provider": {
                    "provider_execution": True,
                    "status": "completed",
                    "usage": {"cost_microusd": 49_000},
                }
            }
        },
        run_metadata={
            "ai_spend_governor": {
                "reservations_by_attempt": {"1": 90_000}
            }
        },
    )
    failed = SimpleNamespace(
        status="failed",
        result={},
        run_metadata={
            "ai_spend_governor": {
                "reservations_by_attempt": {
                    "1": 90_000,
                    "2": 90_000,
                }
            }
        },
    )

    assert governor._effective_spend(success) == 49_000
    assert governor._effective_spend(failed) == 180_000
