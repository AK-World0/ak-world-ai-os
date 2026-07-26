from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import Settings
from app.services.ai_gateway import _ordered_provider_keys, _zen_free_request_allowed
from app.services.astra_attachments import AstraAttachmentError, _enforce_free_pdf_page_limit
from app.services.astra_commercial_policy import AstraUsageSnapshot, upgrade_nudge


def _snapshot(*, used: int, limit: int = 20) -> AstraUsageSnapshot:
    now = datetime.now(UTC)
    return AstraUsageSnapshot(
        plan_code="astra_free",
        window_started_at=now - timedelta(hours=1),
        reset_at=now + timedelta(hours=23),
        text_used=used,
        text_limit=limit,
        text_full_quality_limit=15,
        website_used=0,
        website_limit=1,
        file_used=0,
        file_limit=1,
        image_used=0,
        image_limit=1,
    )


def test_free_provider_order_is_five_layer_cost_first() -> None:
    settings = Settings(app_env="test")
    assert settings.astra_free_provider_order == [
        "groq",
        "google",
        "cloudflare",
        "openrouter",
        "openai_free",
    ]
    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_free",
        active_provider_keys={"openai_free", "openrouter", "cloudflare", "google", "groq", "openai"},
    )
    assert ordered == settings.astra_free_provider_order


def test_free_openai_emergency_can_be_disabled_without_exposing_paid_model() -> None:
    settings = Settings(app_env="test", astra_free_openai_emergency_enabled=False)
    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_free",
        active_provider_keys={"groq", "google", "cloudflare", "openrouter", "openai_free", "openai"},
    )
    assert ordered == ["groq", "google", "cloudflare", "openrouter"]
    assert "openai" not in ordered
    assert "openai_free" not in ordered


def test_paid_plan_prioritizes_power_model_then_keeps_economical_fallbacks() -> None:
    settings = Settings(app_env="test", ai_primary_text_provider="openai")
    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_pro",
        active_provider_keys={"openai", "openai_free", "openrouter", "cloudflare", "google", "groq"},
    )
    assert ordered == ["openai", "groq", "google", "cloudflare", "openrouter", "openai_free"]



def test_cloudflare_workers_ai_is_the_validated_third_provider() -> None:
    settings = Settings(
        app_env="test",
        cloudflare_workers_ai_enabled=True,
        cloudflare_account_id="account-test",
        cloudflare_api_token="token-test",
    )
    assert settings.cloudflare_model == "@cf/openai/gpt-oss-120b"
    assert settings.cloudflare_context_window == 128_000
    assert settings.astra_free_provider_order[2] == "cloudflare"
    assert "zen" not in settings.astra_free_provider_order

def test_zen_free_is_limited_to_public_non_sensitive_coding() -> None:
    assert _zen_free_request_allowed(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "coding"},
        context_text=None,
        image_inputs=None,
        tool_config=None,
    ) is True
    assert _zen_free_request_allowed(
        task_type="text.builder_blueprint",
        request_metadata={"agent_mode": "smart"},
        context_text=None,
        image_inputs=None,
        tool_config=None,
    ) is True
    assert _zen_free_request_allowed(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart"},
        context_text=None,
        image_inputs=None,
        tool_config=None,
    ) is False
    assert _zen_free_request_allowed(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "coding"},
        context_text="private company evidence",
        image_inputs=None,
        tool_config=None,
    ) is False


def test_first_free_response_has_no_upgrade_interruption() -> None:
    assert upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=1)) is None


def test_launch_free_limit_and_reminder_thresholds_are_cost_safe() -> None:
    settings = Settings(app_env="test")
    assert settings.astra_free_daily_text_requests == 20
    assert settings.astra_free_full_quality_requests == 15
    assert settings.astra_free_soft_upgrade_after == 12
    assert settings.astra_free_strong_upgrade_after == 14
    assert settings.astra_free_lite_max_output_tokens == 600

    soft = upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=12))
    assert soft is not None
    assert "Astra Lite" in soft

    strong = upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=14))
    assert strong is not None
    assert "Astra Lite" in strong

    lite = upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=15))
    assert lite is not None
    assert "active" in lite


def test_free_allowances_preserve_one_image_and_one_small_pdf() -> None:
    settings = Settings(app_env="test")
    assert settings.astra_free_daily_image_generations == 2
    assert settings.astra_free_daily_file_analyses == 1
    assert settings.astra_free_max_pdf_pages == 6
    _enforce_free_pdf_page_limit(plan_code="astra_free", page_count=6)
    with pytest.raises(AstraAttachmentError, match="up to 6 pages"):
        _enforce_free_pdf_page_limit(plan_code="astra_free", page_count=7)


def test_openrouter_defaults_to_no_training_provider_policy() -> None:
    settings = Settings(app_env="test")
    assert settings.openrouter_data_collection == "deny"
    assert settings.openrouter_require_zdr is False
