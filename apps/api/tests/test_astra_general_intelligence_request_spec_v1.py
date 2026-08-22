from __future__ import annotations

import inspect
from pathlib import Path

from app.services.astra_experience_intelligence import serious_work_instruction
from app.services.research_intelligence import (
    _SemanticTurnResolution,
    _parse_semantic_turn_resolution,
    _render_request_specification,
    _request_spec_generation_instruction,
    _should_request_web_context,
)

REPO = Path(__file__).resolve().parents[3]

RESEARCH_SOURCE = (
    REPO / "apps/api/app/services/research_intelligence.py"
).read_text(encoding="utf-8")

EXPERIENCE_SOURCE = (
    REPO / "apps/api/app/services/astra_experience_intelligence.py"
).read_text(encoding="utf-8")


def _resolution(
    *,
    needs_external_evidence: bool = False,
    planning_required: bool = True,
) -> _SemanticTurnResolution:
    return _SemanticTurnResolution(
        relation="new_request",
        correction=False,
        language="en",
        use_previous_assistant=False,
        intent_summary="Create a practical operating plan",
        confidence=0.98,
        capability="company_ops",
        response_depth="detailed",
        needs_external_evidence=needs_external_evidence,
        goal="Acquire qualified customers",
        deliverable="A practical execution plan",
        audience="Business owner",
        time_horizon="30 days",
        constraints=("small team", "fixed budget"),
        required_sections=(
            "budget",
            "weekly targets",
            "daily actions",
            "KPIs",
            "risks",
            "decision criteria",
        ),
        success_criteria=("actions are executable", "numbers reconcile"),
        missing_blockers=(),
        missing_important=("unit economics",),
        planning_required=planning_required,
    )


def test_semantic_parser_materializes_open_world_request_spec() -> None:
    raw = (
        '{"relation":"new_request","correction":false,"language":"en",'
        '"use_previous_assistant":false,"intent_summary":"Build a launch plan",'
        '"confidence":0.94,"capability":"company_ops","response_depth":"detailed",'
        '"needs_external_evidence":false,"builder_intake":false,'
        '"goal":"Launch a new service","deliverable":"Execution plan",'
        '"audience":"Founder","time_horizon":"six weeks",'
        '"constraints":["two-person team","fixed cash budget"],'
        '"required_sections":["actions","KPIs","risks"],'
        '"success_criteria":["complete","internally consistent"],'
        '"missing_blockers":[],"missing_important":["gross margin"],'
        '"planning_required":true,"media_action":"none","artifact_kind":"none",'
        '"grounding_required":false,"visual_grounding_required":false,'
        '"reuse_previous_artifact":false,"media_details_sufficient":false}'
    )

    parsed = _parse_semantic_turn_resolution(raw)

    assert parsed is not None
    assert parsed.goal == "Launch a new service"
    assert parsed.deliverable == "Execution plan"
    assert parsed.constraints == ("two-person team", "fixed cash budget")
    assert parsed.required_sections == ("actions", "KPIs", "risks")
    assert parsed.missing_blockers == ()
    assert parsed.missing_important == ("gross margin",)
    assert parsed.planning_required is True


def test_request_spec_rendering_and_generation_policy() -> None:
    resolution = _resolution()
    rendered = _render_request_specification(resolution)
    instruction = _request_spec_generation_instruction(resolution)

    assert "INTERNAL REQUEST SPECIFICATION" in rendered
    assert "GOAL: Acquire qualified customers" in rendered
    assert "REQUIRED OUTPUT:" in rendered
    assert "IMPORTANT NON-BLOCKING GAPS:" in rendered

    assert "TRUE BLOCKERS" in instruction
    assert "at most three concise clarification questions" in instruction
    assert "never fabricate precision" in instruction
    assert "Every explicitly required output component" in instruction
    assert "internally map the goal" in instruction


def test_semantic_retrieval_gate_blocks_incidental_web_context() -> None:
    assert _should_request_web_context(
        content="Create a practical operating plan from the information I supplied.",
        mode="smart",
        semantic_resolution=_resolution(needs_external_evidence=False),
        website_bundle_requested=False,
        free_reference_preview_requested=False,
    ) is False


def test_semantic_retrieval_gate_honors_real_evidence_need_and_research_mode() -> None:
    assert _should_request_web_context(
        content="Compare the current market options.",
        mode="smart",
        semantic_resolution=_resolution(needs_external_evidence=True),
        website_bundle_requested=False,
        free_reference_preview_requested=False,
    ) is True

    assert _should_request_web_context(
        content="Research this topic.",
        mode="research_deep",
        semantic_resolution=_resolution(needs_external_evidence=False),
        website_bundle_requested=False,
        free_reference_preview_requested=False,
    ) is True


def test_company_ops_serious_work_instruction_is_decision_oriented() -> None:
    instruction = serious_work_instruction(
        capability="company_ops",
        request="Create a plan for this business.",
    )

    for required in (
        "buyer/customer",
        "owners/resources",
        "KPIs",
        "risks with mitigations",
        "continue/change/stop",
        "Cross-check counts, totals, ranges and thresholds",
        "formulas, bounded assumptions or a measurement plan",
    ):
        assert required in instruction


def test_production_source_has_no_benchmark_question_patch() -> None:
    combined = (RESEARCH_SOURCE + "\n" + EXPERIENCE_SOURCE).casefold()

    for forbidden in (
        "wedding halls",
        "marquees",
        "cargo/logistics",
        "pkr 60,000",
        "10 paying clients",
    ):
        assert forbidden not in combined


def test_request_spec_is_wired_into_workspace_turn() -> None:
    from app.services import research_intelligence

    source = inspect.getsource(research_intelligence.execute_workspace_turn)

    assert "_should_request_web_context(" in source
    assert "_render_request_specification(" in source
    assert "_request_spec_generation_instruction(" in source
    assert '"astra_request_spec_goal"' in source
    assert '"astra_request_spec_required_section_count"' in source


def test_existing_p0_and_continuity_contracts_remain_present() -> None:
    from app.services import research_intelligence

    turn_source = inspect.getsource(research_intelligence.execute_workspace_turn)
    history_source = inspect.getsource(research_intelligence._conversation_history)

    creation = turn_source.index("user_message = AIWorkspaceMessage(")
    flush = turn_source.index("db.flush()", creation)
    commit = turn_source.index("db.commit()", flush)
    refresh = turn_source.index("db.refresh(user_message)", commit)

    assert creation < flush < commit < refresh
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history_source
