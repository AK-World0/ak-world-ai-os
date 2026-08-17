from __future__ import annotations

from types import SimpleNamespace

from app.services.ai_gateway import (
    _model_circuit_open,
    _record_model_runtime_failure,
    _record_model_runtime_success,
)
from app.services.astra_final_core import (
    mode_family,
    normalize_agent_mode,
    pack_context_sections,
    research_query_plan,
)
from app.services.astra_experience_intelligence import resolve_multimodal_capability
from app.services.astra_project_bundle import (
    _validate_source_project_files,
    is_source_project_bundle_request,
    parse_source_project_bundle,
)
from app.services.astra_project_memory import adaptive_quality_mode
from app.services.astra_quality import classify_public_capability
from app.services.astra_web import AstraWebSource, build_astra_web_context


def test_capability_selector_modes_normalize_and_route() -> None:
    assert normalize_agent_mode("fast") == "smart_fast"
    assert normalize_agent_mode("Deep-Research") == "research_deep"
    assert normalize_agent_mode("architect") == "coding_architect"
    assert mode_family("research_deep") == "research"
    assert mode_family("coding_debug") == "coding"
    assert classify_public_capability("Please inspect this carefully", mode="coding_quick_fix") == "software_builder"
    assert classify_public_capability("Compare the evidence", mode="research_deep") == "research"
    assert adaptive_quality_mode(
        capability="chat",
        free_plan=False,
        input_text="hello",
        mode="smart_fast",
    ) == "fast"
    assert adaptive_quality_mode(
        capability="software_builder",
        free_plan=False,
        input_text="design the system",
        mode="coding_architect",
    ) == "max"
    assert adaptive_quality_mode(
        capability="software_builder",
        free_plan=True,
        input_text="design the system",
        mode="coding_architect",
    ) == "balanced"


def test_deep_research_query_plan_is_bounded_and_distinct() -> None:
    queries = research_query_plan(
        "Compare current evidence about solar adoption",
        mode="research_deep",
        max_queries=3,
    )
    assert len(queries) == 3
    assert queries[0] == "Compare current evidence about solar adoption"
    assert "official primary sources" in queries[1]
    assert "independent evidence comparison" in queries[2]
    assert research_query_plan("simple research", mode="research", max_queries=3) == ["simple research"]


def test_deep_research_web_context_fans_out_without_duplicate_sources(monkeypatch) -> None:
    from app.services import astra_web

    calls: list[str] = []

    def fake_search(query: str, *, settings):
        calls.append(query)
        return [
            AstraWebSource(
                title=f"Result for {query}",
                url="https://example.com/evidence",
                excerpt="search snippet",
                source_type="web_search",
            )
        ], "test-search"

    def fake_fetch(url: str, *, settings):
        return AstraWebSource(
            title="Verified evidence",
            url=url,
            excerpt="verified page",
            source_type="web_page",
        ), []

    monkeypatch.setattr(astra_web, "_search_sources", fake_search)
    monkeypatch.setattr(astra_web, "_fetch_one", fake_fetch)

    settings = SimpleNamespace(
        astra_web_max_direct_urls=3,
        astra_web_max_pages=5,
        astra_web_context_max_chars=80_000,
    )
    context = build_astra_web_context(
        "Compare solar adoption evidence",
        mode="research_deep",
        settings=settings,
    )
    assert len(calls) == 3
    assert context.query_count == 3
    assert context.searched is True
    assert len(context.sources) == 1
    assert context.sources[0].source_type == "web_page"
    assert "WEB SOURCE [1]" in context.text


def test_context_pack_prioritizes_authoritative_context_and_deduplicates() -> None:
    pack = pack_context_sections(
        [
            "RELEVANT ASTRA USER MEMORY:\nUser likes concise answers.",
            "TEMPORARY USER ATTACHMENT CONTENT:\nImportant uploaded report.",
            "APPROVED COMPANY BRAIN EVIDENCE:\nApproved policy text.",
            "TEMPORARY USER ATTACHMENT CONTENT:\nImportant uploaded report.",
        ],
        max_chars=500,
    )
    assert pack.section_count == 3
    assert pack.text.startswith("APPROVED COMPANY BRAIN EVIDENCE")
    assert pack.text.count("Important uploaded report.") == 1
    assert pack.characters <= 500
    assert len(pack.fingerprint) == 64


def test_paid_serious_build_can_request_complete_source_zip() -> None:
    assert is_source_project_bundle_request(
        "Build me a complete production web app and give me the source files ZIP",
        plan_code="astra_pro",
        capability="website_builder",
    )
    assert is_source_project_bundle_request(
        "Create the full Python project repository",
        plan_code="astra_max",
        capability="software_builder",
    )
    assert not is_source_project_bundle_request(
        "Create the full Python project repository",
        plan_code="astra_free",
        capability="software_builder",
    )


def test_generic_source_bundle_protocol_parses_complete_files() -> None:
    name, summary, files = parse_source_project_bundle(
        """ASTRA_PROJECT_MANIFEST
NAME: demo-app
SUMMARY: complete demo
ASTRA_FILE: app.py
ASTRA_CONTENT_BEGIN
print("ready")
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_FILE: README.md
ASTRA_CONTENT_BEGIN
Run: python app.py
ASTRA_CONTENT_END
ASTRA_FILE_END
ASTRA_PROJECT_END"""
    )
    assert name == "demo-app"
    assert summary == "complete demo"
    assert files["app.py"] == b'print("ready")'
    assert "README.md" in files


def test_source_bundle_integrity_validation_checks_python_and_manifest() -> None:
    summary = _validate_source_project_files({
        "app.py": b'print("ready")\n',
        "package.json": b'{"name":"demo","scripts":{"test":"echo ok"}}',
        "README.md": b"Setup and validation steps.",
    })
    assert summary["file_count"] == 3
    assert summary["python_files_checked"] == 1
    assert summary["json_manifests_checked"] == 1


def test_attached_code_archive_with_completion_intent_routes_to_builder() -> None:
    decision = resolve_multimodal_capability(
        request="Complete this and give me the ZIP",
        initial_capability="chat",
        attachment_metadata=[{
            "filename": "existing-project.zip",
            "content_type": "application/zip",
            "kind": "archive",
        }],
        image_generation_requested=False,
    )
    assert decision.capability == "software_builder"
    assert decision.reason == "attached_code_or_archive"
    assert is_source_project_bundle_request(
        "Complete this and give me the ZIP",
        plan_code="astra_pro",
        capability=decision.capability,
    )


def test_model_runtime_circuit_is_model_specific_and_recovers() -> None:
    model = SimpleNamespace(model_metadata={})
    _record_model_runtime_failure(model, "HTTP 429 rate limit")
    circuit = model.model_metadata["runtime_circuit"]
    assert circuit["consecutive_failures"] == 1
    assert circuit["last_failure_kind"] == "rate_limit"
    assert _model_circuit_open(model)

    _record_model_runtime_success(model)
    assert model.model_metadata["runtime_circuit"]["consecutive_failures"] == 0
    assert not _model_circuit_open(model)


def test_batch5_integration_contracts_are_wired_into_chat_and_runtime() -> None:
    from pathlib import Path

    repo = Path(__file__).resolve().parents[3]
    research = (repo / "apps/api/app/services/research_intelligence.py").read_text(encoding="utf-8")
    gateway = (repo / "apps/api/app/services/ai_gateway.py").read_text(encoding="utf-8")
    chat = (repo / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")

    assert "normalize_agent_mode(requested_mode)" in research
    assert "pack_context_sections(" in research
    assert "source_project_bundle_requested" in research
    assert "astra_web_query_count" in research
    assert "_model_circuit_open" in gateway
    assert "_record_model_runtime_failure" in gateway
    assert '"research_deep"' in chat
    assert '"coding_quick_fix"' in chat
    assert '"coding_architect"' in chat
    assert '"files_analyze"' in chat
    assert "Source project ZIP" in chat
