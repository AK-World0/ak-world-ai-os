from __future__ import annotations

from pathlib import Path

import app.services.astra_runs as runs
from app.services.ai_provider_adapters import (
    _chat_content_text,
    _estimated_tokens,
    _google_visible_text,
    _sse_json,
)


def test_sse_json_accepts_data_events_and_ignores_done() -> None:
    assert _sse_json('data: {"choices":[{"delta":{"content":"Hello"}}]}') == {
        "choices": [{"delta": {"content": "Hello"}}]
    }
    assert _sse_json("data: [DONE]") is None
    assert _sse_json("event: message") is None


def test_chat_content_text_preserves_stream_delta_order() -> None:
    assert _chat_content_text("Hello ") == "Hello "
    assert _chat_content_text([
        {"type": "text", "text": "Hello "},
        {"type": "text", "text": "world"},
    ]) == "Hello world"


def test_google_visible_text_never_exposes_thought_parts() -> None:
    text, reasons = _google_visible_text({
        "candidates": [{
            "finishReason": "STOP",
            "content": {
                "parts": [
                    {"text": "private reasoning", "thought": True},
                    {"text": "Visible answer"},
                ]
            },
        }]
    })
    assert text == "Visible answer"
    assert reasons == ["STOP"]


def test_stream_token_estimate_is_nonzero_for_visible_text() -> None:
    assert _estimated_tokens("Astra streaming") > 0
    assert _estimated_tokens("") == 0



def test_run_text_publisher_flushes_first_visible_chunk_immediately(monkeypatch) -> None:
    published: list[
        tuple[
            str | None,
            str,
            str | None,
        ]
    ] = []

    monkeypatch.setattr(
        runs,
        "append_run_partial_text",
        lambda run_id, delta, stream_token=None: published.append(
            (
                run_id,
                delta,
                stream_token,
            )
        ),
    )

    publisher = runs.RunTextPublisher(
        "run-1",
        stream_token="stream-1",
    )

    publisher("First")

    assert published == [
        (
            "run-1",
            "First",
            "stream-1",
        )
    ]



def test_provider_adapters_use_native_streaming_endpoints() -> None:
    source = Path("app/services/ai_provider_adapters.py").read_text(encoding="utf-8")
    assert ":streamGenerateContent" in source
    assert 'params={"alt": "sse"}' in source
    assert '"stream": stream_callback is not None' in source
    assert "stream_callback(delta_text)" in source
    assert 'part.get("thought") is True' in source



def test_astra_ui_streams_under_a_persistent_thinking_indicator() -> None:
    chat = Path(
        "../web/components/astra/astra-chat.tsx"
    ).read_text(encoding="utf-8")

    css = Path(
        "../web/components/astra/astra-chat.module.css"
    ).read_text(encoding="utf-8")

    assert "window.setTimeout(() => {" in chat

    # Current poll cadence is 350ms and the first indicator delay is adaptive
    # for quick vs substantive turns.
    assert "window.setInterval(() => void poll(), 350)" in chat
    assert "lightweightUiTurn ? 450 : 140" in chat

    assert "!streamingText ? <div className={styles.generationProgress}" in chat
    assert "Writing your answer…" not in chat
    assert "Working on it…" not in chat
    assert 'streamingText ? "Writing response…"' not in chat

    assert "styles.streamingAnswer" in chat
    assert "streamingText" in chat
    assert "scrollIntoView" in chat
    assert ".streamingCursor" in css
