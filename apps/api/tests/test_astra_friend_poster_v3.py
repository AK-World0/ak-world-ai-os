from __future__ import annotations

from pathlib import Path

from app.services.astra_image_generation import (
    is_explicit_image_generation_request,
    parse_poster_plan,
    poster_copy_is_meta_conversation,
)
from app.services.astra_quality import (
    assess_public_answer,
    deterministic_control_reply,
    is_correction_message,
    response_style_instruction,
)
from app.services.research_intelligence import resolve_poster_request_from_history

ROOT = Path(__file__).resolve().parents[1]


def test_real_pdf_poster_phrasing_routes_to_image_workflow() -> None:
    samples = (
        "mujh poster bnana",
        "poster",
        "poster chaye ik bna dain gy ap kia",
        "code nai chaey png main image chaey",
        "mean k free main ap k pas access nai image ko png main generate krny ki",
    )
    for sample in samples:
        assert is_explicit_image_generation_request(sample), sample


def test_short_poster_request_collects_details_without_paid_gate() -> None:
    action, brief = resolve_poster_request_from_history("mujh poster bnana", [])
    assert action == "collect_details"
    assert brief == ""


def test_user_wait_instruction_does_not_generate_early() -> None:
    prior = [
        "Astra AI ke liye professional social media poster chahiye, blue orange colour aur website astraai.pro ke sath"
    ]
    action, brief = resolve_poster_request_from_history(
        "ruky ham btaty hamey kaisa poster chaye",
        prior,
    )
    assert action == "wait"
    assert brief == ""


def test_followup_uses_previous_creative_brief_not_user_complaint() -> None:
    brief = (
        "Astra AI ke liye professional social media poster chahiye. Blue, white aur orange premium look ho, "
        "image generation, video creation aur virtual employee features hon, website astraai.pro ho."
    )
    action, resolved = resolve_poster_request_from_history(
        "code nai chaey png main image chaey",
        [brief],
    )
    assert action == "generate"
    assert resolved == brief
    assert "code nai" not in resolved.casefold()


def test_hindi_script_creative_brief_is_preserved() -> None:
    brief = (
        "मुझे सोशल मीडिया के लिए एक प्रोफेशनल पोस्टर चाहिए जिसमें Astra AI की image, video और virtual employee services हों"
    )
    action, resolved = resolve_poster_request_from_history(
        "code nai chaey png main image chaey",
        [brief],
    )
    assert action == "generate"
    assert resolved == brief


def test_disliked_poster_requests_revision_details_not_random_regeneration() -> None:
    brief = (
        "Astra AI ke liye professional social media poster chahiye, royal blue white aur orange colours ke sath"
    )
    action, resolved = resolve_poster_request_from_history(
        "ap hamy psnd nai aya",
        [brief],
    )
    assert action == "collect_revision"
    assert resolved == brief


def test_specific_revision_is_appended_as_instruction_not_visible_complaint() -> None:
    brief = (
        "Astra AI ke liye professional social media poster chahiye, image video aur virtual employee features ke sath"
    )
    action, resolved = resolve_poster_request_from_history(
        "poster ko modern dark blue aur orange kar do, logo left side ho",
        [brief],
    )
    assert action == "generate"
    assert "LATEST REVISION INSTRUCTION" in resolved
    assert "logo left side" in resolved


def test_meta_conversation_can_never_become_poster_headline() -> None:
    raw = (
        '{"headline":"mean k free main ap k pas access nai",'
        '"subheadline":"code q dy rhy ho",'
        '"bullets":["sawal ka exact jawab q nai dy rhy"],'
        '"cta":"paid plan ko filhal chory"}'
    )
    plan = parse_poster_plan(
        raw,
        "mean k free main ap k pas access nai image ko png main generate krny ki",
    )
    assert not poster_copy_is_meta_conversation(plan["headline"])
    assert not poster_copy_is_meta_conversation(plan["subheadline"])
    assert not poster_copy_is_meta_conversation(plan["cta"])
    assert plan["bullets"] == []


def test_correction_is_not_replaced_by_generic_acknowledgement() -> None:
    text = "hamry sawal ka exact jawab q nai dy rhy p"
    assert is_correction_message(text)
    assert deterministic_control_reply(text, "roman_ur") is None


def test_friend_style_requires_exact_outcome_first() -> None:
    instruction = response_style_instruction(
        text="bijli ka bill online kaise check karte hain",
        language="roman_ur",
        capability="chat",
        mode="smart",
    )
    assert "direct answer first" in instruction or "direct answer" in instruction
    default_instruction = response_style_instruction(
        text="multani mitti kya hoti hai",
        language="roman_ur",
        capability="chat",
        mode="smart",
    )
    default_normalized = " ".join(
        default_instruction.casefold().split()
    )

    assert "whole message" in default_normalized
    assert "requested outcome" in default_normalized
    assert "answer" in default_normalized
    assert "first" in default_normalized
    assert "answer that outcome first" in default_instruction


def test_textual_preview_is_rejected_when_user_asked_for_png() -> None:
    result = assess_public_answer(
        request="mujh actual PNG poster banao",
        answer="Free Preview Visual Blueprint: yeh layout structure hai; paid deliverable mein PNG milega.",
        language="roman_ur",
        capability="image",
    )
    assert not result.passed
    assert "image_asset_replaced_with_description" in result.reasons


def test_runtime_source_locks_image_before_blueprint_and_skips_web_search() -> None:
    source = (ROOT / "app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert "and not explicit_image_request" in source
    assert '"Create one ACTUAL PNG poster.' in source
    assert "AUTHORITATIVE CREATIVE BRIEF" in source
    assert "poster_action" in source
    assert "poster_details_needed" in source
    assert "parse_poster_plan(answer, poster_request_text)" in source
    assert "Never mention Free preview, paid plan, SVG, code" in source
