from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_agent_spend_governor_defaults_are_conservative():
    settings = Settings(app_env="test")

    assert settings.ai_agent_spend_governor_enabled is True
    assert settings.ai_agent_global_daily_budget_microusd == 300_000
    assert settings.ai_agent_global_monthly_budget_microusd == 3_000_000
    assert settings.ai_agent_per_agent_daily_budget_microusd == 100_000
    assert settings.ai_agent_min_paid_run_interval_seconds == 14_400
    assert settings.ai_agent_skip_unchanged_evidence is True
    assert settings.ai_agent_circuit_breaker_failures == 2


def test_provider_execution_requires_spend_governor():
    with pytest.raises(ValidationError):
        Settings(
            app_env="test",
            ai_external_providers_enabled=True,
            ai_primary_text_provider="openai",
            ai_agent_provider_execution_enabled=True,
            ai_agent_spend_governor_enabled=False,
            openai_enabled=True,
            openai_api_key="sk-test",
            openai_model="test-model",
            openai_free_model="test-free-model",
            openai_input_cost_microusd_per_1k=1,
            openai_output_cost_microusd_per_1k=1,
        )
