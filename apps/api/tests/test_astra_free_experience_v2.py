from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.services.astra_commercial_policy import AstraUsageSnapshot, localized_message, upgrade_nudge
from app.services.astra_image_generation import (
    is_explicit_image_generation_request,
    parse_poster_plan,
)


def _snapshot(used: int) -> AstraUsageSnapshot:
    now = datetime.now(UTC)
    return AstraUsageSnapshot(
        plan_code="astra_free",
        window_started_at=now - timedelta(hours=24),
        reset_at=now + timedelta(hours=4),
        text_used=used,
        text_limit=None,
        text_full_quality_limit=None,
        website_used=0,
        website_limit=1,
        file_used=0,
        file_limit=1,
        image_used=0,
        image_limit=1,
    )


def test_free_plan_keeps_tool_limits_but_text_count_is_not_an_enforcement_boundary() -> None:
    settings = Settings(_env_file=None)
    assert settings.astra_free_daily_image_generations == 2
    assert settings.astra_free_daily_website_analyses == 1
    assert settings.astra_free_daily_file_analyses == 1


def test_free_text_snapshot_has_no_fixed_count_or_lite_downgrade() -> None:
    assert _snapshot(1).text_limit is None
    assert _snapshot(500).text_limit is None
    assert _snapshot(500).text_full_quality_limit is None
    assert _snapshot(500).lite_active is False


def test_count_based_backend_upgrade_notice_is_retired() -> None:
    assert upgrade_nudge(language="en", snapshot=_snapshot(1)) is None
    assert upgrade_nudge(language="en", snapshot=_snapshot(500)) is None


def test_quota_copy_never_exposes_utc_or_approximate_time() -> None:
    message = localized_message(
        "en",
        "daily_limit",
        reset_at=datetime.now(UTC) + timedelta(hours=2),
    )
    assert "UTC" not in message
    assert "around" not in message.lower()
    assert "error" not in message.lower()


def test_poster_requests_route_to_real_image_workflow() -> None:
    assert is_explicit_image_generation_request("Mere liye professional poster bana do PNG mein")
    assert is_explicit_image_generation_request("Create a premium social media banner")
    assert is_explicit_image_generation_request("Poster bana do, code nahi chahiye")
    assert is_explicit_image_generation_request("एक पोस्टर बनाओ")
    assert not is_explicit_image_generation_request("Give me the HTML and CSS code for a poster")
    assert not is_explicit_image_generation_request("Write an image prompt only")


def test_poster_plan_parser_is_bounded_and_safe() -> None:
    plan = parse_poster_plan(
        """```json
        {
          "headline": "Premium Website Development",
          "subheadline": "Fast, modern and responsive websites for growing businesses.",
          "bullets": ["Responsive design", "SEO ready", "Fast performance"],
          "cta": "Get Started",
          "footer": "akworldservice.com",
          "background_prompt": "Corporate technology workspace with a laptop and dashboard",
          "accent_hex": "#FF7A00",
          "dark_hex": "#071A3D"
        }
        ```""",
        "Create a website development poster",
    )
    assert plan["headline"] == "Premium Website Development"
    assert len(plan["bullets"]) == 3
    assert plan["accent_hex"] == "#FF7A00"
    assert "no words" not in plan["background_prompt"].lower()
