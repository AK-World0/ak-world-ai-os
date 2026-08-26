from pathlib import Path

from app.services.astra_project_memory import research_source_instruction
from app.services.astra_universal_intelligence_policy import (
    user_requires_official_sources,
)
from app.services.astra_web import _is_strong_official_source
from app.services.research_intelligence import (
    _block_issue,
    _sanitize_code_only_response,
    _sanitize_public_orchestration_leak,
)


def test_official_only_intent_is_language_tolerant() -> None:
    prompts = (
        "Use official sources only for the current policy.",
        "Sirf official sources use karo.",
        "Official sources hi use karna.",
        "सिर्फ आधिकारिक स्रोत इस्तेमाल करो",
        "صرف آفیشل ذرائع استعمال کریں",
    )
    assert all(user_requires_official_sources(item) for item in prompts)
    assert not user_requires_official_sources("Summarize the text I supplied.")


def test_official_source_classifier_is_conservative_but_supports_first_party_domains() -> None:
    assert _is_strong_official_source(
        "https://docs.openai.com/example",
        prompt="Verify this using official OpenAI sources only",
    )
    assert _is_strong_official_source(
        "https://www.sec.gov/example",
        prompt="Use official sources only",
    )
    assert _is_strong_official_source(
        "https://learn.microsoft.com/example",
        prompt="Use official Microsoft sources only",
    )
    assert not _is_strong_official_source(
        "https://example-blog.test/openai-news",
        prompt="Verify this using official OpenAI sources only",
    )


def test_official_research_instruction_never_substitutes_third_party_evidence() -> None:
    missing = research_source_instruction(source_count=0, official_only=True)
    assert "Not Verified" in missing
    assert "third-party" in missing

    verified = research_source_instruction(source_count=2, official_only=True)
    assert "official/primary sources only" in verified
    assert "[1]" in verified


def test_javascript_final_validation_uses_real_runtime_syntax_check() -> None:
    assert _block_issue("javascript", "const answer = 42;", True) is None
    issue = _block_issue("javascript", "const answer = ;", True)
    assert issue is not None
    assert "JavaScript syntax error" in issue


def test_code_only_raw_html_discards_post_document_finalizer_narration() -> None:
    answer = (
        "<!doctype html><html><body><main>Done</main></body></html>\n"
        "No further continuation is required."
    )
    cleaned = _sanitize_code_only_response(answer, "Return HTML only. No commentary.")
    assert cleaned.endswith("</html>")
    assert "continuation" not in cleaned.lower()


def test_public_finalizer_meta_line_is_removed_without_touching_customer_content() -> None:
    answer = "The implementation is complete.\nNo further continuation is required."
    cleaned = _sanitize_public_orchestration_leak(answer, "Build the implementation.")
    assert cleaned == "The implementation is complete."


def test_specialist_ui_declares_free_preview_and_paid_deep_research() -> None:
    root = Path(__file__).resolve().parents[3]
    chat = (root / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    assert "Evidence-aware research · useful Free preview" in chat
    assert "Paid · verified multi-source research" in chat
    assert "checked ${new Date(source.checked_at).toLocaleDateString()}" in chat
