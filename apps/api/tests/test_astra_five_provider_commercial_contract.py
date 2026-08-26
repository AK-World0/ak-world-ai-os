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



def test_legacy_free_provider_order_cannot_surface_customer_text_routes() -> None:
    settings = Settings(app_env="test")

    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_free",
        active_provider_keys={
            "openai_free",
            "openrouter",
            "cloudflare",
            "google",
            "groq",
            "openai",
        },
    )

    # Legacy provider-order configuration may remain readable for backwards
    # compatibility, but it is not an approved Astra customer text route.
    assert ordered == []




def test_legacy_free_emergency_path_cannot_expose_disabled_text_providers() -> None:
    settings = Settings(
        app_env="test",
        astra_free_openai_emergency_enabled=False,
    )

    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_free",
        active_provider_keys={
            "groq",
            "google",
            "cloudflare",
            "openrouter",
            "openai_free",
            "openai",
        },
    )

    assert ordered == []




def test_legacy_paid_provider_order_cannot_bypass_curated_customer_routes() -> None:
    settings = Settings(
        app_env="test",
        ai_primary_text_provider="openai",
    )

    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_pro",
        active_provider_keys={
            "openai",
            "openai_free",
            "openrouter",
            "cloudflare",
            "google",
            "groq",
        },
    )

    assert ordered == []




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


def test_free_text_count_thresholds_are_retired_in_favor_of_contextual_gating() -> None:
    assert upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=12)) is None
    assert upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=14)) is None
    assert upgrade_nudge(language="roman_ur", snapshot=_snapshot(used=50)) is None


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
