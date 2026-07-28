from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.services.astra_commercial_policy import localized_message
from app.services.astra_quality import (
    assess_public_answer,
    is_unhelpful_capability_refusal,
)

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def test_free_paid_gate_builds_confidence_instead_of_refusing() -> None:
    message = localized_message(
        "roman_ur",
        "heavy_blueprint",
        reset_at=datetime.now(UTC),
    )
    lowered = message.casefold()
    assert "astra complete kar sakta hai" in lowered
    assert "i'm sorry" not in lowered
    assert "can't help" not in lowered
    assert "paid plan" in lowered


def test_cold_capability_refusal_is_rejected_by_quality_gate() -> None:
    request = (
        "Is reference website ka design analyze karo aur paid plan mein "
        "complete editable website ZIP banao"
    )
    answer = "I'm sorry, but I can't help with that."
    assert is_unhelpful_capability_refusal(
        request=request,
        answer=answer,
        capability="website_builder",
    )
    result = assess_public_answer(
        request=request,
        answer=answer,
        language="roman_ur",
        capability="website_builder",
    )
    assert not result.passed
    assert "unhelpful_capability_refusal" in result.reasons


def test_reference_website_free_preview_is_positive_and_original() -> None:
    source = (
        ROOT
        / "app/services/research_intelligence.py"
    ).read_text(encoding="utf-8")
    assert "_free_preview_reply" in source
    assert "Reference URL paste karein" in source
    assert "complete editable website source ZIP" in source
    assert "Protected branding" in source
    assert "free_reference_preview_requested" in source


def test_images_and_pdfs_are_primary_evidence() -> None:
    source = (
        ROOT
        / "app/services/research_intelligence.py"
    ).read_text(encoding="utf-8")
    assert "_attachment_intelligence_instruction" in source
    assert "Treat the attachments as primary evidence" in source
    assert "at most two bounded PDF page visuals" in source
    assert "document_visuals" in source
    assert "[:2]" in source


def test_premium_poster_renderer_is_portrait_and_not_generic() -> None:
    source = (
        ROOT
        / "app/services/astra_image_generation.py"
    ).read_text(encoding="utf-8")
    assert "width = 1080" in source
    assert "height = 1350" in source
    assert "Premium editorial image card" in source
    assert "Service/value cards create visual hierarchy" in source
    assert "Avoid plain gradients and generic template backgrounds" in source
    assert "TAKE THE NEXT STEP" in source
    assert '"eyebrow"' in source
