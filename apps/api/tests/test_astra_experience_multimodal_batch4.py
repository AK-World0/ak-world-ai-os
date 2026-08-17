from __future__ import annotations

from pathlib import Path

from app.services.astra_experience_intelligence import (
    parse_quality_judge,
    resolve_multimodal_capability,
    serious_work_instruction,
    should_run_independent_quality_judge,
)
from app.services.astra_quality import assess_public_answer

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[1]


def read_api(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def read_repo(relative: str) -> str:
    return (REPO_ROOT / relative).read_text(encoding="utf-8")


def test_uploaded_image_analysis_never_becomes_generation_by_itself() -> None:
    decision = resolve_multimodal_capability(
        request="analyze this image and tell me what is wrong",
        initial_capability="image",
        attachment_metadata=[
            {
                "filename": "screen.png",
                "content_type": "image/png",
                "kind": "image",
            }
        ],
        image_generation_requested=False,
    )
    assert decision.capability == "chat"
    assert decision.reason == "uploaded_visual_analysis"
    assert decision.image_count == 1


def test_attached_code_routes_to_software_builder_when_user_asks_for_debugging() -> None:
    decision = resolve_multimodal_capability(
        request="is project ka bug fix karo aur code review bhi karo",
        initial_capability="chat",
        attachment_metadata=[
            {
                "filename": "source.zip",
                "content_type": "application/zip",
                "kind": "archive",
            }
        ],
        image_generation_requested=False,
    )
    assert decision.capability == "software_builder"
    assert decision.code_file_count == 1


def test_document_backed_research_routes_without_manual_mode_switch() -> None:
    decision = resolve_multimodal_capability(
        request="compare the evidence in this report and verify the findings",
        initial_capability="research",
        attachment_metadata=[
            {
                "filename": "report.pdf",
                "content_type": "application/pdf",
                "kind": "document",
            }
        ],
        image_generation_requested=False,
    )
    assert decision.capability == "research"
    assert decision.reason == "attachment_backed_research"


def test_quality_judge_parser_is_fail_closed_for_invalid_output() -> None:
    assert parse_quality_judge("VERDICT: PASS\nISSUES: none").passed is True
    failed = parse_quality_judge("VERDICT: FAIL\nISSUES: missing mobile QA; unsupported claim")
    assert failed.passed is False
    assert "missing mobile QA" in failed.issues
    invalid = parse_quality_judge("Looks good to me")
    assert invalid.passed is False
    assert invalid.verdict == "INVALID"


def test_independent_quality_judge_is_paid_max_serious_work_only() -> None:
    assert should_run_independent_quality_judge(
        free_plan=False,
        quality_mode="max",
        capability="website_builder",
        asset_rendered=False,
        milestone_mode=False,
    )
    assert not should_run_independent_quality_judge(
        free_plan=True,
        quality_mode="balanced",
        capability="website_builder",
        asset_rendered=False,
        milestone_mode=True,
    )
    assert not should_run_independent_quality_judge(
        free_plan=False,
        quality_mode="balanced",
        capability="chat",
        asset_rendered=False,
        milestone_mode=False,
    )


def test_research_answer_requires_valid_supplied_source_numbers() -> None:
    missing = assess_public_answer(
        request="research the latest evidence",
        answer="The evidence supports the conclusion but I will not show a citation.",
        language="en",
        capability="research",
        source_count=2,
    )
    assert "research_missing_inline_citations" in missing.reasons

    invalid = assess_public_answer(
        request="research the latest evidence",
        answer="The evidence supports the conclusion [7].",
        language="en",
        capability="research",
        source_count=2,
    )
    assert "research_invalid_source_citation" in invalid.reasons

    valid = assess_public_answer(
        request="research the latest evidence",
        answer="The first source supports this conclusion [1], while the second source adds a caveat [2].",
        language="en",
        capability="research",
        source_count=2,
    )
    assert "research_missing_inline_citations" not in valid.reasons
    assert "research_invalid_source_citation" not in valid.reasons


def test_design_intelligence_is_explicit_for_serious_website_work() -> None:
    instruction = serious_work_instruction(
        capability="website_builder",
        request="Build a responsive website inspired by this reference website.",
    )
    assert "DESIGN INTELLIGENCE" in instruction
    assert "typography scale" in instruction
    assert "responsive breakpoints" in instruction
    assert "original implementation" in instruction
    assert "proprietary source" in instruction


def test_runtime_wires_multimodal_quality_judge_and_voice_entitlement() -> None:
    intelligence = read_api("app/services/research_intelligence.py")
    route = read_api("app/api/routes/astra.py")
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")

    assert "resolve_multimodal_capability" in intelligence
    assert "multimodal_analysis_instruction" in intelligence
    assert "should_run_independent_quality_judge" in intelligence
    assert 'code="independent_quality_judge"' in intelligence
    assert "build_critic_input" in intelligence
    assert "build_revision_input" in intelligence
    assert '"independent_quality_judge_verdict"' in intelligence

    assert "settings.astra_realtime_allowed_plan_codes" in route
    assert 'detail="Astra Live Voice is not included in the current plan"' in route
    assert 'account.workspace.plan_code === "astra_free"' in chat
    assert "Voice typing remains available on Free." in chat
    assert "MediaRecorder" not in chat
