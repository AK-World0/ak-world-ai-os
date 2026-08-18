from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services.astra_final_core import mode_profile, normalize_agent_mode
from app.services.astra_project_bundle import (
    AstraProjectBundleError,
    _validate_reference_website_files,
)
from app.services.astra_web import (
    AstraWebSource,
    _sanitize_reference_html,
    build_astra_web_context,
)


def test_named_specialist_surfaces_are_first_class_modes() -> None:
    assert normalize_agent_mode("research") == "research"
    assert normalize_agent_mode("coding") == "coding"
    assert normalize_agent_mode("business") == "business"
    assert mode_profile("research").label == "Research Agent"
    assert mode_profile("coding").label == "Coding Agent"
    assert mode_profile("business").label == "Business Agent"


def test_reference_visual_sanitizer_strips_active_network_and_script_content(monkeypatch) -> None:
    from app.services import astra_web

    def fake_fetch(url: str, *, settings, accept: str, max_bytes: int):
        assert url == "https://example.com/site.css"
        return url, "text/css", b"body{font-family:Inter;background-image:url(https://cdn.example/x.png)}"

    monkeypatch.setattr(astra_web, "_fetch_public_bytes", fake_fetch)
    settings = SimpleNamespace(
        astra_reference_visual_capture_max_css_files=4,
        astra_reference_visual_capture_max_css_bytes=524288,
    )
    rendered = _sanitize_reference_html(
        """<html><head><link rel="stylesheet" href="/site.css">
        <script>fetch('http://127.0.0.1/private')</script></head>
        <body onload="bad()"><img src="https://cdn.example/img.png"><h1>Hello</h1></body></html>""",
        base_url="https://example.com/",
        settings=settings,
    )
    assert "<script" not in rendered.casefold()
    assert "onload=" not in rendered.casefold()
    assert 'src="https://cdn.example/img.png"' not in rendered
    assert "font-family:Inter" in rendered
    assert "background-image:none" in rendered
    assert 'name="viewport"' in rendered


def test_web_context_can_attach_safe_reference_visual_inputs(monkeypatch) -> None:
    from app.services import astra_web

    monkeypatch.setattr(
        astra_web,
        "crawl_public_website",
        lambda url, *, settings: [
            AstraWebSource(
                title="Reference",
                url=url,
                excerpt="Reference page text",
                source_type="web_page",
            )
        ],
    )
    monkeypatch.setattr(
        astra_web,
        "capture_reference_visuals",
        lambda url, *, settings: [{
            "media_type": "image/jpeg",
            "data_base64": "ZmFrZQ==",
            "filename": "reference-desktop.jpg",
        }],
    )
    settings = SimpleNamespace(
        astra_web_max_direct_urls=1,
        astra_web_max_pages=1,
        astra_web_context_max_chars=10000,
    )
    context = build_astra_web_context(
        "Build a website like https://example.com",
        mode="smart",
        settings=settings,
        capture_visuals=True,
    )
    assert len(context.visual_inputs or []) == 1
    assert context.visual_inputs[0]["filename"] == "reference-desktop.jpg"
    assert context.crawled_pages == 1


def test_reference_bundle_integrity_checks_local_links_and_static_visual_gate(monkeypatch) -> None:
    from app.services import astra_project_bundle

    monkeypatch.setattr(
        astra_project_bundle,
        "_safe_static_render_validation",
        lambda files: {
            "status": "passed",
            "javascript_executed": False,
            "network_access": False,
            "viewport": "1365x900",
        },
    )
    result = _validate_reference_website_files({
        "index.html": b'<html><body><a href="about.html">About</a><a href="#contact">Contact</a><div id="contact"></div><script src="app.js"></script></body></html>',
        "about.html": b"<html><body>About</body></html>",
        "styles.css": b"body{margin:0}",
        "app.js": b"console.log('ready');",
    })
    assert result["local_references_checked"] == 2
    assert result["anchors_checked"] == 1
    assert result["javascript_files_checked"] == 1
    assert result["safe_static_render"]["status"] == "passed"


def test_reference_bundle_rejects_broken_local_file_reference(monkeypatch) -> None:
    from app.services import astra_project_bundle

    monkeypatch.setattr(
        astra_project_bundle,
        "_safe_static_render_validation",
        lambda files: {"status": "passed"},
    )
    with pytest.raises(AstraProjectBundleError, match="missing local file"):
        _validate_reference_website_files({
            "index.html": b'<html><body><a href="missing.html">Missing</a></body></html>',
            "styles.css": b"body{margin:0}",
        })


def test_batch6_contract_is_wired_into_reference_build_and_frontend() -> None:
    from pathlib import Path

    repo = Path(__file__).resolve().parents[3]
    web = (repo / "apps/api/app/services/astra_web.py").read_text(encoding="utf-8")
    project = (repo / "apps/api/app/services/astra_project_bundle.py").read_text(encoding="utf-8")
    research = (repo / "apps/api/app/services/research_intelligence.py").read_text(encoding="utf-8")
    chat = (repo / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    dockerfile = (repo / "apps/api/Dockerfile").read_text(encoding="utf-8")

    assert "capture_reference_visuals" in web
    assert "host-resolver-rules=MAP * ~NOTFOUND" in web
    assert "--disable-crashpad-for-testing" in web
    assert "--user-data-dir=" in web
    assert "_safe_static_render_validation" in project
    assert "--disable-crashpad-for-testing" in project
    assert "--user-data-dir=" in project
    assert "javascript_executed_during_validation" in project
    import ast as _ast

    research_tree = _ast.parse(
        research
    )

    execute_node = next(
        node
        for node in research_tree.body
        if (
            isinstance(
                node,
                _ast.FunctionDef,
            )
            and node.name
            == "execute_workspace_turn"
        )
    )

    web_context_calls = [
        node
        for node in _ast.walk(
            execute_node
        )
        if (
            isinstance(
                node,
                _ast.Call,
            )
            and isinstance(
                node.func,
                _ast.Name,
            )
            and node.func.id
            == "build_astra_web_context"
        )
    ]

    assert len(
        web_context_calls
    ) == 1

    capture_keywords = [
        keyword
        for keyword in web_context_calls[
            0
        ].keywords
        if keyword.arg
        == "capture_visuals"
    ]

    assert len(
        capture_keywords
    ) == 1

    capture_expression = capture_keywords[
        0
    ].value

    assert isinstance(
        capture_expression,
        _ast.Call,
    )

    assert isinstance(
        capture_expression.func,
        _ast.Name,
    )

    assert (
        capture_expression.func.id
        == "bool"
    )

    assert len(
        capture_expression.args
    ) == 1

    visual_gate = capture_expression.args[
        0
    ]

    assert isinstance(
        visual_gate,
        _ast.BoolOp,
    )

    assert isinstance(
        visual_gate.op,
        _ast.And,
    )

    assert any(
        isinstance(
            node,
            _ast.Name,
        )
        and node.id
        == "website_bundle_requested"
        for node in _ast.walk(
            visual_gate
        )
    )

    assert any(
        isinstance(
            node,
            _ast.UnaryOp,
        )
        and isinstance(
            node.op,
            _ast.Not,
        )
        and isinstance(
            node.operand,
            _ast.Name,
        )
        and node.operand.id
        == "free_plan"
        for node in _ast.walk(
            visual_gate
        )
    )
    assert "Visual Reference Analyst" in research
    assert 'key: "research", label: "Research Agent"' in chat
    assert 'key: "coding", label: "Coding Agent"' in chat
    assert 'key: "business", label: "Business Agent"' in chat
    assert "chromium" in dockerfile
