from __future__ import annotations

import ast
from pathlib import Path

from app.services.astra_commercial_policy import detect_language
from app.services.astra_project_memory import adaptive_quality_mode
from app.services.astra_quality import (
    adaptive_output_token_limit,
    assess_public_answer,
    classify_public_capability,
    is_lightweight_conversation_turn,
    normalize_intent_text,
    quality_instruction,
    response_style_instruction,
)

ROOT = Path(__file__).resolve().parents[3]


def test_noisy_roman_urdu_normalization_is_routing_only_and_typo_tolerant() -> None:
    raw = "mje websit bnani hy"
    normalized = normalize_intent_text(raw)
    assert raw == "mje websit bnani hy"
    assert "website" in normalized
    assert "banao" in normalized
    assert detect_language(raw) == "roman_ur"
    assert classify_public_capability(raw) == "website_builder"


def test_website_idea_with_typos_stays_chat_not_builder() -> None:
    text = "mje websit ka acha idea chye yar"
    assert detect_language(text) == "roman_ur"
    assert classify_public_capability(text) == "chat"



def test_unknown_world_languages_use_auto_mirroring_not_forced_english() -> None:
    assert detect_language("hola amigo, necesito ayuda") == "auto"
    assert detect_language("مرحبا كيف حالك") == "auto"

    instruction = quality_instruction(
        language="auto",
        capability="chat",
        correction=False,
    )

    assert "CURRENT USER REQUEST is authoritative" in instruction
    assert "mirror the user's natural language and style" in instruction
    assert (
        "Never restrict customer-facing generation to a preset language dictionary"
        in instruction
    )



def test_major_multilingual_task_phrasing_can_route_without_forcing_english() -> None:
    assert classify_public_capability("crea un sitio web completo para mi negocio") == "website_builder"
    assert classify_public_capability("recherche les dernières sources sur ce sujet") == "research"
    assert classify_public_capability("मेरे लिए वेबसाइट बनाओ") == "website_builder"
    assert classify_public_capability("أنشئ لي موقع ويب لشركتي") == "website_builder"
    assert classify_public_capability("создай сайт для моей компании") == "website_builder"
    assert classify_public_capability("创建一个公司网站") == "website_builder"
    assert classify_public_capability("최신 출처를 검색해 줘") == "research"


def test_business_website_idea_is_not_hijacked_by_company_ops() -> None:
    assert classify_public_capability("give me a good business website idea") == "chat"


def test_known_english_and_noisy_roman_urdu_still_keep_optimized_paths() -> None:
    assert detect_language("hello how are you") == "en"
    assert detect_language("website") == "en"
    assert detect_language("Help me write a proposal") == "en"
    assert detect_language("hello yar kya hal hai") == "roman_ur"



def test_short_information_question_is_not_misclassified_as_social_chat() -> None:
    assert (
        is_lightweight_conversation_turn(
            "SEO kya hoti hai",
            capability="chat",
        )
        is False
    )

    instruction = response_style_instruction(
        text="SEO kya hoti hai",
        language="roman_ur",
        capability="chat",
        mode="smart",
    )

    assert "identify the requested outcome" in instruction
    assert "answer that outcome first" in instruction
    assert "stop when the user's need is satisfied" in instruction



def test_lightweight_social_chat_uses_fast_lane_and_small_output_budget() -> None:
    text = "hello yar kya hal hai"
    assert is_lightweight_conversation_turn(text, capability="chat") is True
    assert adaptive_quality_mode(capability="chat", free_plan=True, input_text=text, mode="smart") == "fast"
    assert adaptive_output_token_limit(
        text=text,
        capability="chat",
        mode="smart",
        configured_max=4000,
    ) <= 180


def test_explicit_think_does_not_get_silently_collapsed_to_fast() -> None:
    assert adaptive_quality_mode(
        capability="chat",
        free_plan=True,
        input_text="hello yar kya hal hai",
        mode="smart_think",
    ) == "balanced"


def test_lightweight_roman_urdu_quality_rejects_robotic_english_only_reply() -> None:
    assessment = assess_public_answer(
        request="hello yar kya hal hai",
        answer="Hello. How can I assist you with your request today?",
        language="roman_ur",
        capability="chat",
    )
    assert assessment.passed is False
    assert "roman_urdu_naturalness_mismatch" in assessment.reasons
    assert "canned_lightweight_reply" in assessment.reasons


def test_batch71_source_hides_internal_quality_language_and_keeps_free_preview_path() -> None:
    source = (ROOT / "apps/api/app/services/research_intelligence.py").read_text(encoding="utf-8")
    assert 'blueprint_only = milestone_mode' in source
    assert '"free_blueprint_only": blueprint_only' in source
    assert "This response did not pass the final quality check" not in source
    assert "quality check mein issue" not in source
    assert "and not lightweight_turn" in source



def test_customer_progress_ui_hides_infrastructure_and_delays_lightweight_spinner() -> None:
    source = (
        ROOT
        / "apps/web/components/astra/astra-chat.tsx"
    ).read_text(encoding="utf-8")

    # Quick/lightweight turns use the shorter customer-facing progress delay.
    assert "isQuickUiTurn" in source
    assert "isLightweightUiPrompt" not in source
    assert "lightweightUiTurn ? 450 : 140" in source
    assert "showGenerationIndicator" in source

    # The current UI keeps streaming answer text authoritative and only
    # exposes conditional sanitized activity while no partial answer exists.
    assert (
        "!streamingText ? <div className={styles.generationProgress}"
        in source
    )
    assert "const showDetailedProgress =" in source
    assert (
        "const publicProgressEvents = showDetailedProgress"
        in source
    )
    assert (
        "showDetailedProgress && !streamingText && publicProgressEvents.length"
        in source
    )
    assert "publicProgressEvents.map" in source
    assert 'event.label || "Working…"' in source

    # Obsolete generic progress copy must not reappear.
    assert "Writing your answer…" not in source
    assert "Working on it…" not in source




def test_upgrade_reminder_is_compact_and_auto_dismisses() -> None:
    source = (ROOT / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    css = (ROOT / "apps/web/components/astra/astra-chat.module.css").read_text(encoding="utf-8")
    assert "8_000" in source
    assert "width: min(360px" in css


def test_modified_python_sources_parse() -> None:
    for relative in (
        "apps/api/app/services/astra_commercial_policy.py",
        "apps/api/app/services/astra_quality.py",
        "apps/api/app/services/astra_project_memory.py",
        "apps/api/app/services/research_intelligence.py",
    ):
        ast.parse((ROOT / relative).read_text(encoding="utf-8"), filename=relative)
