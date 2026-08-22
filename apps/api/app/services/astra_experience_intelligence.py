from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


_CODE_SUFFIXES = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".htm", ".sql", ".sh",
    ".java", ".php", ".rb", ".go", ".rs", ".vue", ".svelte", ".yml", ".yaml", ".toml",
}
_RESEARCH_RE = re.compile(
    r"\b(?:research|compare|comparison|sources?|evidence|verify|verification|latest|current|"
    r"fact.?check|investigate|market|competitor|study|report|citation|references?)\b",
    re.IGNORECASE,
)
_CODE_RE = re.compile(
    r"\b(?:code|coding|debug|bug|fix|review|refactor|function|class|api|repository|repo|"
    r"project files?|source code|build|compile|test|tests|python|javascript|typescript|php|sql|"
    r"complete|finish|finished|zip|download)\b",
    re.IGNORECASE,
)
_ANALYSE_RE = re.compile(
    r"\b(?:analy[sz]e|inspect|review|read|summari[sz]e|explain|check|what.?s in|what is in|"
    r"dekho|dekh|parho|parh|samjhao|batao|check karo)\b",
    re.IGNORECASE,
)
_REFERENCE_DESIGN_RE = re.compile(
    r"\b(?:reference|same visual|same layout|same direction|inspired|design|ui|ux|responsive|"
    r"website|landing page|web app|ecommerce|e-commerce|dashboard)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MultimodalRoutingDecision:
    capability: str
    reason: str
    image_count: int
    document_count: int
    code_file_count: int


@dataclass(frozen=True)
class QualityJudgeDecision:
    passed: bool
    verdict: str
    issues: tuple[str, ...]


def _filename_suffix(item: dict[str, Any]) -> str:
    return Path(str(item.get("filename") or "")).suffix.casefold()


def resolve_multimodal_capability(
    *,
    request: str,
    initial_capability: str,
    attachment_metadata: list[dict[str, Any]],
    image_generation_requested: bool,
    semantic_capability: str | None = None,
    semantic_media_action: str | None = None,
    semantic_authoritative: bool = False,
) -> MultimodalRoutingDecision:
    """
    Resolve attachment-backed runtime capability.

    File kind, MIME and extension remain structural evidence facts. Customer
    task intent is semantic-authoritative when a semantic resolution exists.
    Legacy lexical routing remains only as a failure fallback.
    """

    if not attachment_metadata:
        return MultimodalRoutingDecision(
            capability=initial_capability,
            reason="no_attachments",
            image_count=0,
            document_count=0,
            code_file_count=0,
        )

    image_count = sum(
        1
        for item in attachment_metadata
        if str(
            item.get(
                "kind"
            )
            or ""
        )
        == "image"
    )

    document_count = (
        len(
            attachment_metadata
        )
        - image_count
    )

    code_file_count = sum(
        1
        for item in attachment_metadata
        if (
            _filename_suffix(
                item
            )
            in _CODE_SUFFIXES
            or str(
                item.get(
                    "content_type"
                )
                or ""
            )
            in {
                "application/zip",
                "application/x-zip-compressed",
            }
        )
    )

    if image_generation_requested:
        return MultimodalRoutingDecision(
            capability=initial_capability,
            reason="explicit_image_generation",
            image_count=image_count,
            document_count=document_count,
            code_file_count=code_file_count,
        )

    if semantic_authoritative:
        candidate = str(
            semantic_capability
            or ""
        ).strip().casefold()

        if candidate not in {
            "chat",
            "research",
            "software_builder",
            "website_builder",
            "company_ops",
        }:
            candidate = (
                initial_capability
            )

        action = str(
            semantic_media_action
            or "none"
        ).strip().casefold()

        # An explicit visual creation/revision workflow keeps the already
        # established image capability even though semantic capability itself
        # intentionally describes text-task domains only.
        if (
            initial_capability
            == "image"
            and action
            in {
                "generate",
                "revise",
                "wait",
            }
        ):
            candidate = "image"

        # Understanding an uploaded image is vision-grounded analysis, not
        # image generation.
        elif (
            candidate == "image"
            and action
            in {
                "analyze",
                "compare",
                "extract",
                "summarize",
            }
        ):
            candidate = "chat"

        return MultimodalRoutingDecision(
            capability=candidate,
            reason="semantic_attachment_intent",
            image_count=image_count,
            document_count=document_count,
            code_file_count=code_file_count,
        )

    # Legacy fallback only when semantic resolution is unavailable.
    value = (
        request
        or ""
    ).strip()

    if (
        code_file_count
        and (
            initial_capability
            == "software_builder"
            or _CODE_RE.search(
                value
            )
        )
    ):
        capability = (
            "software_builder"
        )

        reason = (
            "attached_code_or_archive"
        )

    elif (
        _RESEARCH_RE.search(
            value
        )
        and (
            document_count
            or image_count
        )
    ):
        capability = "research"
        reason = "attachment_backed_research"

    elif (
        initial_capability
        == "image"
        and image_count
    ):
        capability = "chat"
        reason = "uploaded_visual_analysis"

    elif (
        attachment_metadata
        and (
            _ANALYSE_RE.search(
                value
            )
            or len(
                value.split()
            )
            <= 8
        )
    ):
        capability = "chat"
        reason = "automatic_file_analysis"

    else:
        capability = initial_capability
        reason = "preserve_text_intent"

    return MultimodalRoutingDecision(
        capability=capability,
        reason=reason,
        image_count=image_count,
        document_count=document_count,
        code_file_count=code_file_count,
    )


def multimodal_analysis_instruction(
    *,
    attachment_metadata: list[dict[str, Any]],
    image_input_count: int,
    grounding_required: bool = False,
    visual_grounding_required: bool = False,
) -> str:
    if not attachment_metadata:
        return ""

    filenames = [
        str(
            item.get(
                "filename"
            )
            or "attachment"
        )
        for item in attachment_metadata
    ][:10]

    code_count = sum(
        1
        for item in attachment_metadata
        if (
            _filename_suffix(
                item
            )
            in _CODE_SUFFIXES
            or str(
                item.get(
                    "content_type"
                )
                or ""
            )
            in {
                "application/zip",
                "application/x-zip-compressed",
            }
        )
    )

    pdf_count = sum(
        1
        for item in attachment_metadata
        if str(
            item.get(
                "content_type"
            )
            or ""
        )
        == "application/pdf"
    )

    rules = [
        (
            "ATTACHMENT-AWARE ANALYSIS: Files available="
            + ", ".join(
                filenames
            )
            + "."
        ),
        (
            "Treat supplied files as primary evidence and answer the user's "
            "request without asking them to switch modes."
        ),
        (
            "Never claim to have inspected a page, cell, image, file, or code "
            "path that is absent from the supplied extracted/visual context."
        ),
    ]

    if grounding_required:
        rules.append(
            "The current request semantically depends on attachment evidence. "
            "Ground material claims only in supplied extracted or visual context; "
            "if required evidence is unavailable, state that limitation rather "
            "than guessing."
        )

    if image_input_count:
        rules.append(
            f"Visual inputs available={image_input_count}. Read visible text, "
            "layout, UI state, charts, screenshots and other observable details "
            "directly; distinguish observation from inference."
        )

    elif visual_grounding_required:
        rules.append(
            "Visual grounding was required, but no visual image/page bytes are "
            "available to the model. Do not describe visual details, layout, "
            "colors, objects, screenshots, charts or visible text as observed. "
            "Ask for the relevant image/file to be uploaded again when needed."
        )

    if pdf_count:
        rules.append(
            f"PDF files available={pdf_count}. Combine extracted text with "
            "supplied PDF visuals; if a scanned or unreadable region lacks "
            "evidence, state that limitation instead of guessing."
        )

    if code_count:
        rules.append(
            f"Code/archive inputs available={code_count}. Preserve filenames "
            "and repository relationships, identify the concrete defect or "
            "requested change, and do not output intentionally incomplete "
            "replacement files."
        )

    return (
        " ".join(
            rules
        )
        + " "
    )


def serious_work_instruction(*, capability: str, request: str) -> str:
    if capability == "website_builder":
        reference_rule = (
            "A reference-design request is present. Extract high-level visual direction, hierarchy, spacing, responsiveness and interaction patterns, "
            "then create an original implementation without copying proprietary source, protected branding or unauthorised assets. "
            if _REFERENCE_DESIGN_RE.search(request or "")
            else ""
        )
        return (
            "DESIGN INTELLIGENCE: Before implementation, internally define the product goal, information architecture, visual hierarchy, typography scale, "
            "spacing system, colour roles, imagery treatment, responsive breakpoints, component system, accessibility, motion restraint, conversion path, performance and QA. "
            "For a serious website/app build, coordinate Product Strategist, UX/UI Architect, Senior Web Engineer and Visual QA perspectives, then return one coherent result rather than separate agent chatter. "
            + reference_rule
        )
    if capability == "software_builder":
        return (
            "ENGINEERING INTELLIGENCE: Internally establish requirements, repository/file boundaries, interfaces, data flow, security constraints, error handling, tests, observability, rollback and validation before changing or proposing code. "
            "For debugging, identify the most likely root cause from evidence first. For builds, keep requested files complete and mutually consistent; never end mid-file or substitute placeholders for required implementation. "
        )
    if capability == "research":
        return (
            "DEEP RESEARCH INTELLIGENCE: Frame the question precisely, prioritize authoritative and recent evidence, compare independent sources, surface disagreements and uncertainty, "
            "separate sourced facts from inference, and make every material web-backed claim traceable to a supplied source number. "
        )
    if capability == "company_ops":
        return (
            "BUSINESS DECISION INTELLIGENCE: Internally translate the user's goal into the actual business mechanics required to achieve it. "
            "When planning is requested, connect the goal to buyer/customer, problem, offer, channel/workflow, conversion or operating path, owners/resources, cadence, measurable KPIs, economics where data exists, risks with mitigations, and explicit continue/change/stop decision rules when relevant. "
            "Respect supplied budget, team size, time horizon and operating constraints across every section. Cross-check counts, totals, ranges and thresholds for consistency. "
            "When pricing, margins, baselines or conversion data are missing, use formulas, bounded assumptions or a measurement plan instead of inventing precise figures. "
            "Different domains or customer segments must receive genuinely different mechanics when their buyers, pains, channels or conversion paths differ. "
        )
    return ""


def should_run_independent_quality_judge(
    *,
    free_plan: bool,
    quality_mode: str,
    capability: str,
    asset_rendered: bool,
    milestone_mode: bool,
) -> bool:
    return bool(
        not free_plan
        and not asset_rendered
        and not milestone_mode
        and quality_mode == "max"
        and capability in {"research", "software_builder", "website_builder", "company_ops"}
    )


def quality_judge_instruction() -> str:
    return (
        "You are Astra's independent Quality Judge. Review the draft against the original request and supplied acceptance criteria. "
        "Do not answer the user and do not add new facts. Return exactly two sections: "
        "'VERDICT: PASS' or 'VERDICT: FAIL', then 'ISSUES:' followed by either 'none' or a concise semicolon-separated list of material defects. "
        "Fail only for a material issue: missed requirement, contradiction, unsupported factual claim, unsafe/false completion claim, broken code/file completeness, weak evidence discipline, or a serious usability/design omission."
    )


def parse_quality_judge(text: str) -> QualityJudgeDecision:
    value = (text or "").strip()
    match = re.search(r"(?im)^\s*VERDICT\s*:\s*(PASS|FAIL)\b", value)
    if not match:
        return QualityJudgeDecision(
            passed=False,
            verdict="INVALID",
            issues=("judge_output_invalid",),
        )
    verdict = match.group(1).upper()
    issue_match = re.search(r"(?is)\bISSUES\s*:\s*(.+)$", value)
    raw_issues = (issue_match.group(1).strip() if issue_match else "")
    issues = tuple(
        item.strip(" -\n\t.")
        for item in re.split(r"[;\n]+", raw_issues)
        if item.strip(" -\n\t.") and item.strip().casefold() != "none"
    )[:8]
    return QualityJudgeDecision(
        passed=verdict == "PASS",
        verdict=verdict,
        issues=issues,
    )
