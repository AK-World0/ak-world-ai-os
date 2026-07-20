from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.services.ai_provider_adapters import (
    AnthropicMessagesAdapter,
    GoogleGenerateContentAdapter,
    OpenAIResponsesAdapter,
)


def test_ai_gateway_timeout_default_is_hardened() -> None:
    settings = Settings(app_env="test")
    assert settings.ai_gateway_timeout_seconds == 180


def test_ai_gateway_timeout_is_configurable_with_safe_bounds() -> None:
    assert Settings(
        app_env="test",
        ai_gateway_timeout_seconds=120,
    ).ai_gateway_timeout_seconds == 120

    with pytest.raises(ValidationError):
        Settings(
            app_env="test",
            ai_gateway_timeout_seconds=5,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="test",
            ai_gateway_timeout_seconds=601,
        )


def test_all_external_text_adapters_share_governed_timeout_setting() -> None:
    settings = Settings(
        app_env="test",
        ai_gateway_timeout_seconds=180,
    )

    for adapter_cls in (
        OpenAIResponsesAdapter,
        AnthropicMessagesAdapter,
        GoogleGenerateContentAdapter,
    ):
        adapter = adapter_cls(settings)
        assert adapter.settings.ai_gateway_timeout_seconds == 180


def test_staging_compose_passes_timeout_and_example_documents_it() -> None:
    root = Path(__file__).resolve().parents[3]

    compose = (
        root / "infra" / "docker-compose.staging.yml"
    ).read_text(encoding="utf-8")

    env_example = (
        root / ".env.staging.example"
    ).read_text(encoding="utf-8")

    assert (
        "AI_GATEWAY_TIMEOUT_SECONDS: "
        "${AI_GATEWAY_TIMEOUT_SECONDS:-180}"
    ) in compose

    assert "AI_GATEWAY_TIMEOUT_SECONDS=180" in env_example
