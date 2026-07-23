from __future__ import annotations

from types import SimpleNamespace

from app.core.config import Settings
from app.services.astra_commercial_policy import detect_language
from app.services.astra_identity import normalize_astra_identity_response
from app.services.research_intelligence import (
    _answer_completion_issues,
    _provider_continuation_reason,
    _strip_dangling_tail,
)


def test_google_max_tokens_finish_reason_forces_continuation() -> None:
    execution = SimpleNamespace(output_data={"finish_reasons": ["MAX_TOKENS"], "truncated": False})
    assert _provider_continuation_reason(execution, "A partial answer", "Give three steps") == "max_output_tokens"


def test_dangling_step_heading_is_rejected() -> None:
    answer = "### Step 1: Audience\nComplete text.\n\n### Step 2"
    issues = _answer_completion_issues("Give practical steps", answer)
    assert any(item.get("kind") == "prose" for item in issues)
    assert _strip_dangling_tail(answer).endswith("Complete text.")


def test_complete_numbered_answer_passes() -> None:
    answer = "### Step 1: Audience\nComplete text.\n\n### Step 2: Offer\nComplete text."
    assert _answer_completion_issues("Give practical steps", answer) == []


def test_duplicate_astra_label_is_removed() -> None:
    answer = "**Astra AI**\n\n## Useful Answer\nComplete."
    normalized = normalize_astra_identity_response("Help me", answer)
    assert normalized.startswith("## Useful Answer")
    assert not normalized.startswith("**Astra AI**")


def test_short_roman_urdu_followup_is_detected() -> None:
    assert detect_language("STEPS BATAHO") == "roman_ur"


def test_google_thinking_level_defaults_low() -> None:
    assert Settings(app_env="test").google_ai_thinking_level == "low"
