from pathlib import Path
import ast


ROOT = Path(__file__).resolve().parents[3]
RESEARCH = (
    ROOT
    / "apps/api/app/services/research_intelligence.py"
).read_text()


def test_model_answer_is_not_replaced_by_deterministic_phrase_reply() -> None:
    assert "control_reply = deterministic_control_reply" not in RESEARCH
    assert "    deterministic_control_reply,\n" not in RESEARCH


def test_semantic_relation_resolution_does_not_skip_long_turns() -> None:
    assert "len(current) > 500" not in RESEARCH
    assert "resolver_current = _clip_context(current, 5000)" in RESEARCH
    assert 'CURRENT USER MESSAGE:\\n{resolver_current}' in RESEARCH


def test_prior_attachment_grounding_is_driven_by_semantic_relation() -> None:
    assert "def _semantic_turn_reuses_prior_attachments" in RESEARCH
    assert '"same_topic_followup"' in RESEARCH
    assert '"clarification"' in RESEARCH
    assert '"correction"' in RESEARCH
    assert '"continuation"' in RESEARCH
    assert "effective_attachment_ids" in RESEARCH


def test_prior_attachment_lookup_uses_structured_message_metadata() -> None:
    assert "def _recent_attachment_candidates" in RESEARCH
    assert "def _select_relevant_prior_attachment_ids" in RESEARCH
    assert "internal_attachment_reference_resolver" in RESEARCH

    tree = ast.parse(RESEARCH)

    structured_keys: set[str] = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if not isinstance(node.func, ast.Attribute):
            continue

        if node.func.attr != "get":
            continue

        if not node.args:
            continue

        first = node.args[0]

        if (
            isinstance(first, ast.Constant)
            and isinstance(first.value, str)
        ):
            structured_keys.add(first.value)

    assert "attachments" in structured_keys
    assert "id" in structured_keys




def test_reused_attachment_is_not_presented_as_a_new_upload() -> None:
    assert "if attachment_ids:" in RESEARCH
    assert '"astra_reused_attachment_ids": list(' in RESEARCH


def test_missing_prior_binary_fails_closed_against_hallucination() -> None:
    assert "astra_prior_attachment_unavailable" in RESEARCH
    assert "Do not claim to see, inspect, quote" in RESEARCH


def test_semantic_attachment_selection_can_choose_none() -> None:
    assert '"candidate":"attachment_turn_N or none"' in RESEARCH
    assert 'selected == "none"' in RESEARCH
    assert "confidence < 0.55" in RESEARCH


def test_semantic_language_is_authoritative_over_lexical_hinting() -> None:
    from app.services import astra_quality

    original = astra_quality.looks_like_roman_urdu

    try:
        astra_quality.looks_like_roman_urdu = lambda _text: True

        result = astra_quality.preferred_language_for_turn(
            text="opaque-current-turn",
            detected="auto",
            conversation_metadata={},
            semantic_authoritative=True,
        )

        assert result == "auto"
    finally:
        astra_quality.looks_like_roman_urdu = original


def test_explicit_saved_language_preference_remains_sticky() -> None:
    from app.services.astra_quality import preferred_language_for_turn

    result = preferred_language_for_turn(
        text="opaque-current-turn",
        detected="auto",
        conversation_metadata={
            "preferred_language": "roman_ur",
        },
        semantic_authoritative=True,
    )

    assert result == "roman_ur"


def test_semantic_response_style_bypasses_phrase_classifier() -> None:
    from app.services import astra_quality

    original = astra_quality.is_lightweight_conversation_turn

    try:
        astra_quality.is_lightweight_conversation_turn = (
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("lexical classifier must not run")
            )
        )

        instruction = astra_quality.response_style_instruction(
            text="opaque-current-turn",
            language="auto",
            capability="chat",
            mode="smart",
            semantic_relation="same_topic_followup",
            semantic_intent_summary="continue the relevant requested outcome",
            semantic_authoritative=True,
            task_tier="standard",
        )

        assert "Continue the relevant conversation naturally" in instruction
    finally:
        astra_quality.is_lightweight_conversation_turn = original
