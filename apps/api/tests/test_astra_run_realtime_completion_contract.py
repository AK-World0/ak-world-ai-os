from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.services.astra_realtime import _normalize_sdp, _session_config
from app.services.research_intelligence import _answer_completion_issues

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_incomplete_multifile_code_is_detected_before_customer_delivery() -> None:
    request = "Build a complete responsive website with HTML, CSS and JavaScript."
    incomplete = """```html
<!doctype html><html><body><main></main></body></html>
```

```css-incomplete
.card {
  border-radius:
```
"""
    issues = _answer_completion_issues(request, incomplete)
    assert any(item.get("language") == "css" for item in issues)
    assert any(item.get("language") == "javascript" and item.get("kind") == "missing" for item in issues)


def test_complete_multifile_code_passes_completion_contract() -> None:
    request = "Build a complete responsive website with HTML, CSS and JavaScript."
    complete = """```html
<!doctype html><html><body><main></main></body></html>
```

```css
.card { border-radius: 12px; }
```

```javascript
document.querySelector('main')?.classList.add('ready');
```
"""
    assert _answer_completion_issues(request, complete) == []


def test_realtime_session_is_speech_to_speech_and_interruptible() -> None:
    settings = SimpleNamespace(astra_realtime_model="gpt-realtime-2.1", astra_realtime_voice="marin")
    session = _session_config(settings)
    assert session["output_modalities"] == ["audio"]
    assert session["audio"]["output"]["voice"] == "marin"
    assert session["audio"]["input"]["turn_detection"]["interrupt_response"] is True
    assert session["audio"]["input"]["transcription"]["model"] == "gpt-4o-mini-transcribe"


def test_run_cancel_voice_transcript_and_realtime_routes_exist() -> None:
    intelligence = read_api("app/api/routes/intelligence.py")
    astra = read_api("app/api/routes/astra.py")
    assert '@router.get("/workspace/runs/{run_id}"' in intelligence
    assert '@router.post("/workspace/runs/{run_id}/cancel"' in intelligence
    assert '/voice-transcript"' in intelligence
    assert '@router.post("/workspaces/{workspace}/realtime/call"' in astra
    assert 'realtime/sessions/{execution_id}' in astra
    assert "await create_realtime_call_answer" in astra
    assert 'task_type="astra.realtime.voice"' in astra
    assert 'ensure_quota_available' in astra
    assert 'reservation.status = "failed"' in astra



def test_frontend_has_stop_edit_real_activity_and_webrtc() -> None:
    chat = read_repo(
        "apps/web/components/astra/astra-chat.tsx"
    )

    proxy = read_repo(
        "apps/web/app/api/backend/[...path]/route.ts"
    )

    css = read_repo(
        "apps/web/components/astra/astra-chat.module.css"
    )

    assert 'aria-label={sending ? "Stop generating" : "Send message"}' in chat
    assert "Edit & resend" in chat

    assert "RTCPeerConnection" in chat
    assert "/realtime/call" in chat
    assert "normalizeRealtimeSdp" in chat
    assert "https://api.openai.com/v1/realtime/calls" not in chat
    assert "token.value" not in chat
    assert "response.output_audio_transcript.delta" in chat

    assert "astra_run_id" in chat

    # Activity is now projected through a sanitized conditional customer view
    # rather than the obsolete fixed last-six event slice.
    assert "const showDetailedProgress =" in chat
    assert "const publicProgressEvents = showDetailedProgress" in chat
    assert "publicProgressEvents.map" in chat
    assert "publicRunStatus(runEvents)" not in chat

    assert "Thinking…" in chat
    assert "elapsed · no fixed response timer" not in chat

    assert "speechSynthesis" not in chat
    assert "request.signal" in proxy

    assert ".activityTimeline" in css
    assert ".stopButton" in css



def test_incomplete_legacy_code_is_not_downloadable() -> None:
    message = read_repo("apps/web/components/astra/astra-message.tsx")
    assert "Incomplete code cannot be downloaded" in message
    assert "incomplete legacy response" in message
    assert "visibleTruncated && onContinue" in message
    assert "Resume interrupted response" in message


def test_realtime_sdp_normalization_removes_hidden_transport_damage() -> None:
    raw = "\ufeffv=0\nm=audio 9 UDP/TLS/RTP/SAVPF 111\na=ice-pwd:abc123\x00\n"
    normalized = _normalize_sdp(raw)
    assert normalized == "v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\na=ice-pwd:abc123\r\n"
