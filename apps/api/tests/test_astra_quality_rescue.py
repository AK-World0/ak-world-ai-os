from __future__ import annotations

from app.services.astra_quality import (
    assess_public_answer,
    classify_public_capability,
    deterministic_control_reply,
    explicit_language_preference,
    is_correction_message,
    is_style_only_request,
    preferred_language_for_turn,
    should_auto_route_company_brain,
)


def test_language_only_message_never_invents_a_topic() -> None:
    text = "roman urdu main answer dain"
    assert explicit_language_preference(text) == "roman_ur"
    assert is_style_only_request(text)
    reply = deterministic_control_reply(text, "roman_ur")
    assert reply == "Bilkul, ab se main Roman Urdu mein seedha aur natural jawab dunga."
    result = assess_public_answer(
        request=text,
        answer=reply,
        language="roman_ur",
        capability="chat",
    )
    assert result.passed


def test_video_regression_rejects_unsolicited_earthworm_fact() -> None:
    result = assess_public_answer(
        request="roman urdu main answer dain",
        answer="Zaroor! Ye ek dilchasp fact hai: earthworm zameen ko aerated banati hai.",
        language="roman_ur",
        capability="chat",
    )
    assert not result.passed
    assert "unsolicited_random_fact" in result.reasons


def test_correction_message_discards_previous_assumption() -> None:
    text = "ham ny earthworm ka faida tu pocha nai"
    assert is_correction_message(text)
    # The normal context-aware path must answer or act on the correction.
    # A generic acknowledgement would leave the user's actual task unresolved.
    assert deterministic_control_reply(text, "roman_ur") is None


def test_saved_roman_urdu_preference_persists_without_forcing_private_brain() -> None:
    assert preferred_language_for_turn(
        text="ab meri bat suno",
        detected="en",
        conversation_metadata={"preferred_language": "roman_ur"},
    ) == "roman_ur"
    assert not should_auto_route_company_brain("acha bat sunu")
    assert should_auto_route_company_brain("hamari company ki SOP Company Brain se check karo")


def test_task_router_assigns_specialists_without_guessing_content() -> None:
    assert classify_public_capability("mujhe premium poster design bana do") == "image"
    assert classify_public_capability("is Python code ka bug fix karo") == "software_builder"
    assert classify_public_capability("our company CRM lead flow review karo") == "company_ops"
