from __future__ import annotations

import inspect

from app.services import astra_runs, research_intelligence
from app.services.astra_final_core import normalize_agent_mode


def test_specialist_history_modes_are_isolated() -> None:
    assert "coding_quick_fix" in research_intelligence._SPECIALIST_HISTORY_MODES
    assert "coding_debug" in research_intelligence._SPECIALIST_HISTORY_MODES
    assert normalize_agent_mode("business") in research_intelligence._SPECIALIST_HISTORY_MODES


def test_continuation_merge_deduplicates_overlap() -> None:
    previous = "Alpha\nBeta\nGamma"
    continuation = "Gamma\nDelta"
    merged = research_intelligence._merge_continuation_text(previous, continuation)
    assert merged == "Alpha\nBeta\nGamma\nDelta"


def test_orchestration_markers_do_not_survive_public_sanitizer() -> None:
    request = "Explain the result in two sentences."
    answer = f"CURRENT USER REQUEST (AUTHORITATIVE):\n{request}\n\nThe result is stable. It can be used."
    cleaned = research_intelligence._sanitize_public_orchestration_leak(answer, request)
    assert "CURRENT USER REQUEST" not in cleaned
    assert request not in cleaned
    assert cleaned == "The result is stable. It can be used."


def test_final_code_validation_is_language_aware() -> None:
    assert research_intelligence._block_issue("python", "def x():\nreturn 1", True)
    assert research_intelligence._block_issue("python", "def x():\n    return 1", True) is None
    assert research_intelligence._block_issue("json", '{"ok": true}', True) is None
    assert research_intelligence._block_issue("json", '{"ok": }', True)
    assert research_intelligence._block_issue("css", ".x { margin: thirtyrem; }", True)
    assert research_intelligence._block_issue("css", ".x { margin: 30rem; }", True) is None
    assert research_intelligence._block_issue("html", "<html><body></body></html><html></html>", True)


def test_false_resume_is_not_forced_by_tail_cleanup_telemetry() -> None:
    source = inspect.getsource(research_intelligence._complete_astra_answer)
    manual = source[source.index("manual_resume_required = bool("):source.index("root_execution.output_text = combined")]
    assert "completion_fallback_applied" not in manual


def test_interrupted_stream_has_same_turn_checkpoint_recovery() -> None:
    source = inspect.getsource(research_intelligence.execute_workspace_turn)
    assert "astra_stream_checkpoint_recovery" in source
    assert "stream_checkpoint_recovery" in source
    assert "_merge_continuation_text" in source


def test_business_agent_forces_business_route() -> None:
    source = inspect.getsource(research_intelligence.execute_workspace_turn)
    assert 'if mode == "business"' in source
    assert 'turn_metadata["astra_route_profile_override"] = "business"' in source


def test_run_publisher_requires_matching_token_when_state_has_token(monkeypatch) -> None:
    state = {"run_id": "r", "stream_token": "secret", "partial_text": "", "events": []}
    monkeypatch.setattr(astra_runs, "_load", lambda _run_id: state)
    monkeypatch.setattr(astra_runs, "_save", lambda value: state.update(value))
    astra_runs.append_run_partial_text("r", "wrong", stream_token="other")
    assert state["partial_text"] == ""
    astra_runs.append_run_partial_text("r", "ok", stream_token="secret")
    assert state["partial_text"] == "ok"



def test_code_only_post_document_narration_is_removed() -> None:
    request = "Return HTML only. No commentary."
    answer = "```html\n<html><body>OK</body></html>\n```\nNo further continuation is required."
    cleaned = research_intelligence._sanitize_code_only_response(answer, request)
    assert cleaned.endswith("```")
    assert "No further continuation" not in cleaned


def test_specialist_filter_drops_other_mode_pairs() -> None:
    from types import SimpleNamespace
    rows = [
        SimpleNamespace(role="user", message_metadata={"agent_mode": "coding_quick_fix"}, content="old sql"),
        SimpleNamespace(role="assistant", message_metadata={}, content="old fix"),
        SimpleNamespace(role="user", message_metadata={"agent_mode": "coding_debug"}, content="current review"),
        SimpleNamespace(role="assistant", message_metadata={}, content="current answer"),
    ]
    selected = research_intelligence._specialist_isolated_history_rows(rows, "coding_debug")
    assert [item.content for item in selected] == ["current review", "current answer"]
