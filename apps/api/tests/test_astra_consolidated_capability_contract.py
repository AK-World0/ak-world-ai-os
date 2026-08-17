from __future__ import annotations

import io
import zipfile
from pathlib import Path

import httpx

from app.services.astra_attachments import (
    _archive_text,
    normalize_attachment_media_type,
)
from app.services.astra_web import _ReadableHTML, _buffer_decoded_response, web_research_requested
from app.services.research_intelligence import _continuation_policy, _continuation_prompt, _provider_continuation_reason

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_buffered_decoded_response_drops_compression_headers() -> None:
    request = httpx.Request("GET", "https://example.com/")
    upstream = httpx.Response(
        200,
        request=request,
        headers={
            "content-type": "text/html; charset=utf-8",
            "content-encoding": "gzip",
            "content-length": "42",
            "transfer-encoding": "chunked",
        },
    )
    buffered = _buffer_decoded_response(upstream, b"<html><title>Decoded</title></html>")
    assert buffered.content == b"<html><title>Decoded</title></html>"
    assert "content-encoding" not in buffered.headers
    assert buffered.headers["content-length"] == str(len(buffered.content))
    assert "transfer-encoding" not in buffered.headers
    assert buffered.headers["content-type"].startswith("text/html")


def test_continuation_prompt_never_exceeds_gateway_budget() -> None:
    prompt = _continuation_prompt(
        "Build a complete website with HTML, CSS and JavaScript.",
        "A" * 250_000 + "TAIL-MARKER",
        2,
        120_000,
    )
    assert len(prompt) <= 120_000
    assert "TAIL-MARKER" in prompt
    assert "ORIGINAL USER REQUEST" in prompt
    assert "middle context clipped safely" in prompt


def test_archive_inspection_returns_inventory_and_code() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("site/index.html", "<main>Hello</main>")
        archive.writestr("site/app.js", "console.log('ready');")
    text = _archive_text(buffer.getvalue())
    assert "ARCHIVE FILE INVENTORY" in text
    assert "FILE: site/index.html" in text
    assert "console.log('ready');" in text


def test_document_media_type_is_inferred_for_browser_unknown_types() -> None:
    assert normalize_attachment_media_type("project.py", "application/octet-stream") == "text/plain"
    assert normalize_attachment_media_type("report.docx", "") == (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert normalize_attachment_media_type("source.zip", "application/x-unknown") == "application/zip"


def test_html_reader_removes_scripts_and_collects_links() -> None:
    parser = _ReadableHTML()
    parser.feed(
        "<html><head><title>Example</title><script>secret()</script></head>"
        "<body><h1>Visible</h1><a href='/about'>About</a></body></html>"
    )
    assert "Example" in parser.title_parts
    assert "Visible" in parser.text_parts
    assert "secret()" not in parser.text_parts
    assert "/about" in parser.links


def test_web_research_intent_supports_urls_and_research_language() -> None:
    assert web_research_requested("Visit https://example.com and audit it", mode="smart")
    assert web_research_requested("Dubai ki solar companies dhoondo", mode="smart")
    assert web_research_requested("Compare current market sources", mode="research")
    assert not web_research_requested("Build a complete business website", mode="smart")
    assert not web_research_requested("Write a friendly birthday message", mode="smart")


def test_streaming_and_ephemeral_voice_are_wired_end_to_end() -> None:
    provider = read_api("app/services/ai_provider_adapters.py")
    runs = read_api("app/services/astra_runs.py")
    routes = read_api("app/api/routes/astra.py")
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert 'body["stream"] = True' in provider
    assert 'event_type == "response.output_text.delta"' in provider
    assert "RunTextPublisher" in runs
    assert '"partial_text": ""' in runs
    realtime = read_api("app/services/astra_realtime.py")
    assert '/realtime/client_secrets"' in realtime
    assert '/realtime/calls"' in realtime
    assert 'files=multipart' in realtime
    assert '@router.post("/workspaces/{workspace}/realtime/call"' in routes
    assert 'realtime/sessions/{execution_id}' in routes
    assert "/realtime/call" in chat
    assert "https://api.openai.com/v1/realtime/calls" not in chat
    assert "run.partial_text" in chat
    assert "!streamingText ? <div className={styles.generationProgress}" in chat
    assert "Writing your answer…" not in chat
    assert "Working on it…" not in chat
    assert "styles.streamingAnswer" in chat
    assert 'streamingText ? "Writing response…"' not in chat
    assert "AstraWebSources" in chat
    assert "Web sources" in chat


def test_web_and_file_capabilities_are_actual_runtime_tools() -> None:
    intelligence = read_api("app/services/research_intelligence.py")
    attachments = read_api("app/services/astra_attachments.py")
    web = read_api("app/services/astra_web.py")
    assert "build_astra_web_context" in intelligence
    assert "LIVE PUBLIC WEB EVIDENCE" in intelligence
    assert "crawl_public_website" in web
    assert "execute_linkup_search" in web
    assert "_docx_text" in attachments
    assert "_xlsx_text" in attachments
    assert "_archive_text" in attachments
    assert "_pdf_image_inputs" in attachments


def test_provider_stop_reason_controls_continuation_without_plan_word_caps() -> None:
    from types import SimpleNamespace

    complete = SimpleNamespace(output_data={"provider_status": "completed", "truncated": False})
    limited = SimpleNamespace(output_data={"incomplete_reason": "max_output_tokens", "truncated": True})
    assert _provider_continuation_reason(complete, "A complete answer.") is None
    assert _provider_continuation_reason(limited, "Still generating") == "max_output_tokens"

    settings = SimpleNamespace(
        astra_auto_continue_max_segments=64,
        astra_auto_continue_max_characters=2_000_000,
    )
    pro = _continuation_policy(plan_code="astra_pro", mode="smart", is_code=False, settings=settings)
    maximum = _continuation_policy(plan_code="astra_max", mode="coding", is_code=True, settings=settings)
    free = _continuation_policy(plan_code="astra_free", mode="smart", is_code=False, settings=settings)
    assert pro.max_segments == 64
    assert maximum.max_segments == 64
    assert free.max_segments == 3
