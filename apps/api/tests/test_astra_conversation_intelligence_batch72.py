from __future__ import annotations

from pathlib import Path

from app.services.astra_commercial_policy import detect_language
from app.services.astra_quality import (
    assess_public_answer,
    classify_public_capability,
    deterministic_control_reply,
    normalize_intent_text,
    response_style_instruction,
)


def test_real_customer_roman_urdu_typo_routes_to_website_builder() -> None:
    raw = "meje website banvani"
    assert detect_language(raw) == "roman_ur"
    assert normalize_intent_text(raw) == "mujhe website banao"
    assert classify_public_capability(raw) == "website_builder"


def test_related_banwana_variants_route_to_builder() -> None:
    for raw in (
        "mje website banwani",
        "mujhe websit banwana",
        "mjhy website bnwani",
        "meje website bnvani",
    ):
        assert classify_public_capability(raw) == "website_builder"


def test_real_customer_urdu_prompt_uses_urdu_path_not_generic_auto() -> None:
    prompt = "مجھے ایک اچھی بزنس ویب سائٹ کا آئیڈیا دو"
    assert detect_language(prompt) == "ur"
    assert classify_public_capability(prompt) == "chat"
    # Arabic should still stay on semantic auto rather than being forced to Urdu.
    assert detect_language("مرحبا كيف حالك") == "auto"


def test_known_greetings_have_warm_deterministic_customer_copy() -> None:
    assert deterministic_control_reply("hi", "en") == "Hey 🙂 Good to see you!"
    assert deterministic_control_reply("hello yar kya hal hai", "roman_ur") == "Alhamdulillah yaar, main theek hoon 😄 Tum sunao?"


def test_simple_urdu_idea_rejects_dense_search_engine_paragraph() -> None:
    request = "مجھے ایک اچھی بزنس ویب سائٹ کا آئیڈیا دو"
    dense = (
        "ایک مقامی ہینڈیکرافٹ مارکیٹ پلیس بنائیں جہاں فنکار اپنے ہاتھ سے بنائے گئے مصنوعات براہ راست گاہکوں کو آن لائن آرڈر کر سکیں۔ "
        "ویب سائٹ میں ہر فنکار کا پروفائل، مصنوعات کی تفصیلی تصاویر، قیمت اور اسٹاک کی معلومات، فوری چیٹ، ویڈیو کال، متعدد ادائیگی کے گیٹ وے، COD، مقامی لاجسٹک پارٹنرز، ریٹنگز، ریویوز، پسندیدہ مصنوعات، پروموشنز، ڈسکاؤنٹس، واؤچرز، سیلر ڈیش بورڈ اور مکمل آرڈر مینجمنٹ شامل ہو۔ "
        "اس کے ساتھ مارکیٹنگ آٹومیشن، ای میل اپڈیٹس، موبائل نوٹیفکیشن، سرچ فلٹرز، کیٹیگری پیجز، SEO صفحات، بلاگ، سوالات، سپورٹ سینٹر اور مزید کاروباری فیچرز شامل کیے جا سکتے ہیں تاکہ پلیٹ فارم بہت جامع بن جائے۔"
    )
    assessment = assess_public_answer(
        request=request,
        answer=dense,
        language="ur",
        capability="chat",
    )
    assert not assessment.passed
    assert "answer_too_verbose_for_simple_request" in assessment.reasons or "dense_idea_paragraph" in assessment.reasons



def test_idea_intent_fallback_is_distinct_without_phrase_contract() -> None:
    from app.services import astra_quality

    class _AlwaysMatch:
        def search(
            self,
            _value: str,
        ):
            return object()

    class _NeverMatch:
        def search(
            self,
            _value: str,
        ):
            return None

    original_lightweight = (
        astra_quality.is_lightweight_conversation_turn
    )

    original_website = (
        astra_quality._WEBSITE_TERMS_RE
    )

    original_idea = (
        astra_quality._IDEA_REQUEST_RE
    )

    try:
        astra_quality.is_lightweight_conversation_turn = (
            lambda *_args, **_kwargs: False
        )

        astra_quality._WEBSITE_TERMS_RE = (
            _AlwaysMatch()
        )

        astra_quality._IDEA_REQUEST_RE = (
            _AlwaysMatch()
        )

        idea_instruction = (
            astra_quality.response_style_instruction(
                text="opaque semantic input",
                language="auto",
                capability="chat",
                mode="smart",
                semantic_authoritative=False,
            )
        )

        astra_quality._IDEA_REQUEST_RE = (
            _NeverMatch()
        )

        control_instruction = (
            astra_quality.response_style_instruction(
                text="opaque semantic input",
                language="auto",
                capability="chat",
                mode="smart",
                semantic_authoritative=False,
            )
        )

        assert idea_instruction.strip()
        assert control_instruction.strip()

        assert (
            idea_instruction
            != control_instruction
        )

        assert len(
            idea_instruction.split()
        ) <= 60

    finally:
        astra_quality.is_lightweight_conversation_turn = (
            original_lightweight
        )

        astra_quality._WEBSITE_TERMS_RE = (
            original_website
        )

        astra_quality._IDEA_REQUEST_RE = (
            original_idea
        )



def test_customer_resend_failure_copy_is_removed_from_runtime() -> None:
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert "That reply did not finish cleanly. Please send it again" not in source
    assert "Dobara bhej dein—main seedha isi baat" not in source
    assert "max_quality_attempts = task_envelope.max_quality_attempts" in source
    assert "best_answer = answer" in source
    assert "you do not need to send it again" not in source
