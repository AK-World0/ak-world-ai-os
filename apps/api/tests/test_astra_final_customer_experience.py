from __future__ import annotations

from pathlib import Path

from app.services.astra_image_generation import is_explicit_image_generation_request
from app.services.astra_project_bundle import (
    is_reference_website_bundle_request,
    parse_project_bundle,
)
from app.services.astra_quality import (
    adaptive_output_token_limit,
    assess_public_answer,
    classify_public_capability,
    response_style_instruction,
)

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def test_picture_and_roman_urdu_image_requests_route_to_renderer() -> None:
    prompts = (
        "mujhe ek picture bana ke do",
        "meri shop ki pic bana do",
        "professional photo generate karo",
        "ek premium tasveer banao",
        "Create an image for my company",
    )
    assert all(is_explicit_image_generation_request(item) for item in prompts)
    assert classify_public_capability("mujhe picture bana ke do") == "image"


def test_simple_chat_is_short_natural_and_not_report_shaped() -> None:
    instruction = response_style_instruction(
        text="opaque conversational request",
        language="auto",
        capability="chat",
        mode="smart",
    )

    normalized = " ".join(
        instruction.casefold().split()
    )

    # Validate conversational behavior rather than one exact internal
    # instruction sentence or an arbitrary sentence-count phrase.
    assert "conversation" in normalized
    assert "whole message" in normalized
    assert "requested outcome" in normalized
    assert "answer" in normalized
    assert "first" in normalized

    # The instruction should stop when the user's actual need is satisfied,
    # rather than forcing a long report-shaped response.
    assert (
        "need is satisfied" in normalized
        or "need's satisfied" in normalized
        or "need is met" in normalized
    )

    for report_shape in (
        "executive summary",
        "methodology section",
        "formal report",
        "mandatory headings",
        "report title",
        "table of contents",
    ):
        assert report_shape not in normalized


def test_literal_html_break_is_rejected_by_quality_gate() -> None:
    result = assess_public_answer(
        request="bill online kaise check karte hain",
        answer="Reference number likhein.<br>Official website par check karein.",
        language="roman_ur",
        capability="chat",
    )
    assert not result.passed
    assert "raw_html_visible" in result.reasons


def test_paid_reference_website_bundle_protocol_parses_complete_files() -> None:
    request = "https://example.com is tarah ki complete website bana do"
    assert is_reference_website_bundle_request(request, plan_code="astra_pro")
    assert not is_reference_website_bundle_request(request, plan_code="astra_free")

    project, summary, files = parse_project_bundle(
        """ASTRA_PROJECT_MANIFEST
NAME: sample-site
SUMMARY: Responsive sample
ASTRA_FILE: index.html
ASTRA_CONTENT_BEGIN
<!doctype html><link rel="stylesheet" href="assets/styles.css"><h1>Hello</h1>
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_FILE: assets/styles.css
ASTRA_CONTENT_BEGIN
body { font-family: sans-serif; }
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_FILE: assets/app.js
ASTRA_CONTENT_BEGIN
console.log("ready");
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_FILE: README.md
ASTRA_CONTENT_BEGIN
Open index.html.
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_PROJECT_END"""
    )
    assert project == "sample-site"
    assert summary == "Responsive sample"
    assert set(files) == {"index.html", "assets/styles.css", "assets/app.js", "README.md"}


def test_voice_source_keeps_dictation_alive_and_graces_transient_disconnects() -> None:
    chat = (REPO_ROOT / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    assert "dictationRequestedRef" in chat
    assert "createAndStartRecognition" in chat
    assert "dictationRestartTimerRef" in chat
    assert "liveDisconnectTimerRef" in chat
    assert 'peer.connectionState === "disconnected"' in chat
    assert "10_000" in chat
    assert '["failed", "disconnected", "closed"].includes' not in chat


def test_generated_asset_ui_supports_downloadable_website_zip() -> None:
    chat = (REPO_ROOT / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    assert "Website source ZIP" in chat
    assert "Download ZIP" in chat
    assert 'asset.content_type.startsWith("image/")' in chat
