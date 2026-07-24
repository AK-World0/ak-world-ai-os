from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_external_primary_provider_requires_explicit_pricing() -> None:
    with pytest.raises(ValidationError, match="requires explicit positive input/output pricing rates"):
        Settings(
            ai_external_providers_enabled=True,
            ai_primary_text_provider="openai",
            openai_enabled=True,
            openai_api_key="test-key",
            openai_model="test-model",
            openai_free_model="test-free-model",
        )


def test_external_primary_provider_accepts_positive_pricing() -> None:
    settings = Settings(
        ai_external_providers_enabled=True,
        ai_primary_text_provider="openai",
        openai_enabled=True,
        openai_api_key="test-key",
        openai_model="test-model",
        openai_free_model="test-free-model",
        openai_input_cost_microusd_per_1k=5000,
        openai_output_cost_microusd_per_1k=30000,
    )
    assert settings.ai_primary_text_provider == "openai"


def test_verified_free_primary_provider_can_use_zero_declared_price() -> None:
    settings = Settings(
        ai_external_providers_enabled=True,
        ai_primary_text_provider="groq",
        groq_enabled=True,
        groq_api_key="test-key",
        groq_model="free-test-model",
    )
    assert settings.ai_primary_text_provider == "groq"
    assert settings.groq_input_cost_microusd_per_1k == 0
