from __future__ import annotations

from app.services.astra_commercial_policy import (
    classify_usage_category,
    detect_language,
    is_heavy_free_request,
)


def test_language_detection_supports_product_localization() -> None:
    assert detect_language("mujhe website banani hai aur aap batao") == "roman_ur"
    assert detect_language("मुझे वेबसाइट बनानी है") == "hi"
    assert detect_language("مجھے ویب سائٹ بنانی ہے") == "ur"
    assert detect_language("Help me write a proposal") == "en"


def test_usage_category_prefers_tools_over_plain_text() -> None:
    assert classify_usage_category(content="hello", attachment_ids=[]) == "text"
    assert classify_usage_category(content="visit https://example.com", attachment_ids=[]) == "website"
    assert classify_usage_category(content="read this", attachment_ids=["file-1"]) == "file"
    assert classify_usage_category(content="make a poster", attachment_ids=[], image_requested=True) == "image"


def test_heavy_free_request_becomes_blueprint_instead_of_full_execution() -> None:
    assert is_heavy_free_request(
        content="Build me a complete production website and give the full codebase zip",
        mode="coding",
        attachment_count=0,
        use_company_brain=False,
    )
    assert not is_heavy_free_request(
        content="Rewrite this sentence professionally",
        mode="smart",
        attachment_count=0,
        use_company_brain=False,
    )
    assert not is_heavy_free_request(
        content="Explain this Python function and fix the small bug",
        mode="coding",
        attachment_count=0,
        use_company_brain=False,
    )
    assert not is_heavy_free_request(
        content="Visit https://example.com and review this one website",
        mode="research",
        attachment_count=0,
        use_company_brain=False,
    )
    assert is_heavy_free_request(
        content="Research the latest market and crawl multiple sources",
        mode="research",
        attachment_count=0,
        use_company_brain=False,
    )


def test_language_detection_handles_real_short_roman_urdu_chat() -> None:
    assert detect_language("acha bat sunu") == "roman_ur"
    assert detect_language("roman urdu main answer dain") == "roman_ur"
    assert detect_language("ham kia khe rhy or ap kia khe rhy") == "roman_ur"
    assert detect_language("ham ny earthworm ka faida tu pocha nai") == "roman_ur"
