from pathlib import Path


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
    assert "def _recent_reusable_attachment_ids" in RESEARCH
    assert 'metadata.get("attachments")' in RESEARCH
    assert 'item.get("id")' in RESEARCH


def test_reused_attachment_is_not_presented_as_a_new_upload() -> None:
    assert "if attachment_ids:" in RESEARCH
    assert '"astra_reused_attachment_ids": list(' in RESEARCH


def test_missing_prior_binary_fails_closed_against_hallucination() -> None:
    assert "astra_prior_attachment_unavailable" in RESEARCH
    assert "Do not claim to see, inspect, quote" in RESEARCH
