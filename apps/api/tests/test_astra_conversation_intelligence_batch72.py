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


def test_concise_urdu_idea_and_style_instruction_are_customer_shaped() -> None:
    request = "مجھے ایک اچھی بزنس ویب سائٹ کا آئیڈیا دو"
    answer = "ایک مقامی سروس مارکیٹ پلیس بنائیں جہاں لوگ اپنے شہر کے قابلِ اعتماد پروفیشنلز تلاش اور بک کر سکیں۔ ہر پروفائل پر ریٹنگ، قیمت اور دستیابی دکھائیں، اور بکنگ کو بہت سادہ رکھیں۔ یہ آئیڈیا مقامی کاروبار اور صارف دونوں کے لیے مفید ہوگا۔"
    assessment = assess_public_answer(
        request=request,
        answer=answer,
        language="ur",
        capability="chat",
    )
    assert assessment.passed
    instruction = response_style_instruction(
        text=request,
        language="ur",
        capability="chat",
        mode="smart",
    )
    assert "website ideas, not a website build" in instruction
    assert "2 to 4 short conversational sentences" in instruction


def test_customer_resend_failure_copy_is_removed_from_runtime() -> None:
    source = Path("app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert "That reply did not finish cleanly. Please send it again" not in source
    assert "Dobara bhej dein—main seedha isi baat" not in source
    assert "max_quality_attempts = task_envelope.max_quality_attempts" in source
    assert "best_answer = answer" in source
    assert "you do not need to send it again" not in source
