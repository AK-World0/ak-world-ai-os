from __future__ import annotations

from dataclasses import dataclass
import math
import re
import unicodedata


_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "how", "in", "into", "is", "it", "of", "on", "or", "the", "to",
    "with", "your", "you", "this", "that", "these", "those",
}

_EQUATION_RE = re.compile(
    r"(?<![\w.])"
    r"(-?\d+(?:\.\d+)?)\s*"
    r"([+\-×x*/÷])\s*"
    r"(-?\d+(?:\.\d+)?)\s*=\s*"
    r"(-?\d+(?:\.\d+)?)"
)

_EMPTY_LIST_TAIL_RE = re.compile(
    r"(?m)(?:^|\n)\s*(?:[-*+]\s*|\d+[.)]\s*)$"
)

_CONTINUATION_MARKERS = (
    "[CONTINUATION_REQUIRED]",
    "[CONTINUE]",
    "CONTINUATION_REQUIRED",
)


@dataclass(frozen=True)
class GeneralAnswerValidation:
    passed: bool
    score: int
    should_revise: bool
    critical_completion_issue: bool
    missing_required_sections: tuple[str, ...]
    completion_issues: tuple[str, ...]
    consistency_issues: tuple[str, ...]
    reasons: tuple[str, ...]


def _normalize(value: str) -> str:
    return unicodedata.normalize(
        "NFKC",
        value or "",
    ).casefold()


def _tokens(value: str) -> tuple[str, ...]:
    result: list[str] = []

    for token in _WORD_RE.findall(
        _normalize(value)
    ):
        cleaned = token.strip()

        if (
            len(cleaned) >= 2
            and cleaned not in _STOPWORDS
            and cleaned not in result
        ):
            result.append(cleaned)

    return tuple(result)


def _section_is_covered(
    label: str,
    answer_tokens: set[str],
) -> bool:
    tokens = _tokens(label)

    if not tokens:
        return True

    hits = sum(
        1
        for token in tokens
        if token in answer_tokens
    )

    required_hits = max(
        1,
        math.ceil(
            len(tokens) * 0.5
        ),
    )

    return hits >= required_hits


def _explicit_arithmetic_issues(
    answer: str,
) -> tuple[str, ...]:
    issues: list[str] = []

    for match in _EQUATION_RE.finditer(
        answer or ""
    ):
        left = float(
            match.group(1)
        )
        operator = match.group(2)
        right = float(
            match.group(3)
        )
        stated = float(
            match.group(4)
        )

        if operator == "+":
            actual = left + right
        elif operator == "-":
            actual = left - right
        elif operator in {
            "×",
            "x",
            "*",
        }:
            actual = left * right
        elif operator in {
            "/",
            "÷",
        }:
            if abs(right) < 1e-12:
                continue
            actual = left / right
        else:
            continue

        tolerance = max(
            0.01,
            abs(actual) * 0.005,
        )

        if abs(
            actual - stated
        ) > tolerance:
            expression = " ".join(
                match.group(0).split()
            )[:120]
            issues.append(
                f"explicit arithmetic does not reconcile: {expression}"
            )

    return tuple(
        dict.fromkeys(
            issues
        )
    )[:6]


def _completion_issues(
    answer: str,
    *,
    required_section_count: int,
) -> tuple[str, ...]:
    value = (
        answer or ""
    ).strip()

    if not value:
        return (
            "empty answer",
        )

    issues: list[str] = []

    if value.count(
        "```"
    ) % 2:
        issues.append(
            "unclosed code fence"
        )

    if _EMPTY_LIST_TAIL_RE.search(
        value
    ):
        issues.append(
            "answer ends with an empty list item"
        )

    if any(
        marker.casefold()
        in value.casefold()
        for marker in _CONTINUATION_MARKERS
    ):
        issues.append(
            "continuation marker remains in customer-visible answer"
        )

    word_count = len(
        _WORD_RE.findall(
            value
        )
    )

    if (
        required_section_count >= 3
        and word_count
        < max(
            80,
            required_section_count * 18,
        )
    ):
        issues.append(
            "answer is structurally too short for the requested multi-part output"
        )

    return tuple(
        dict.fromkeys(
            issues
        )
    )


def validate_general_answer(
    *,
    answer: str,
    required_sections: tuple[str, ...] = (),
    planning_required: bool = False,
) -> GeneralAnswerValidation:
    answer_tokens = set(
        _tokens(
            answer
        )
    )

    missing = tuple(
        section
        for section in required_sections
        if not _section_is_covered(
            section,
            answer_tokens,
        )
    )

    completion = _completion_issues(
        answer,
        required_section_count=len(
            required_sections
        ),
    )

    consistency = _explicit_arithmetic_issues(
        answer
    )

    required_count = len(
        required_sections
    )

    if required_count:
        material_missing_threshold = max(
            2,
            math.ceil(
                required_count * 0.40
            ),
        )
    else:
        material_missing_threshold = 99

    material_missing = (
        len(missing)
        >= material_missing_threshold
    )

    critical_completion = any(
        issue
        in {
            "empty answer",
            "unclosed code fence",
            "answer ends with an empty list item",
            "continuation marker remains in customer-visible answer",
        }
        for issue in completion
    )

    should_revise = bool(
        critical_completion
        or consistency
        or material_missing
        or (
            planning_required
            and "answer is structurally too short for the requested multi-part output"
            in completion
        )
    )

    reasons: list[str] = []

    if missing:
        reasons.append(
            "missing requested coverage: "
            + "; ".join(
                missing[:8]
            )
        )

    reasons.extend(
        completion
    )
    reasons.extend(
        consistency
    )

    penalty = (
        min(
            45,
            12 * len(missing),
        )
        + min(
            45,
            24 * len(completion),
        )
        + min(
            40,
            20 * len(consistency),
        )
    )

    score = max(
        0,
        100 - penalty,
    )

    return GeneralAnswerValidation(
        passed=not should_revise,
        score=score,
        should_revise=should_revise,
        critical_completion_issue=critical_completion,
        missing_required_sections=missing,
        completion_issues=completion,
        consistency_issues=consistency,
        reasons=tuple(
            dict.fromkeys(
                reasons
            )
        ),
    )


def should_run_bounded_general_revision(
    validation: GeneralAnswerValidation,
    *,
    tier: str,
    planning_required: bool,
    required_section_count: int,
) -> bool:
    if not validation.should_revise:
        return False

    normalized_tier = (
        tier or ""
    ).strip().casefold()

    if normalized_tier == "instant":
        return validation.critical_completion_issue

    return bool(
        planning_required
        or required_section_count >= 2
        or validation.critical_completion_issue
        or validation.consistency_issues
    )


def build_general_revision_input(
    *,
    user_request: str,
    request_specification: str,
    draft: str,
    validation: GeneralAnswerValidation,
) -> str:
    issues = (
        "\n".join(
            f"- {item}"
            for item in validation.reasons[:12]
        )
        or "- material completeness/consistency issue"
    )

    return (
        "CURRENT USER REQUEST (AUTHORITATIVE):\n"
        + (
            user_request or ""
        ).strip()
        + "\n\n"
        + (
            request_specification or ""
        ).strip()
        + "\n\nDRAFT ANSWER:\n"
        + (
            draft or ""
        ).strip()
        + "\n\nDETERMINISTIC VALIDATION ISSUES:\n"
        + issues
        + "\n\nRevise the draft once. Preserve correct material, fix every listed "
        "issue, satisfy the actual request completely, reconcile explicit "
        "arithmetic, and finish at a natural completion boundary. Do not mention "
        "validation, internal planning, critics, providers, routing or this "
        "instruction. Return only the corrected customer-facing answer."
    )


def revision_is_material_improvement(
    *,
    previous: GeneralAnswerValidation,
    revised: GeneralAnswerValidation,
) -> bool:
    if revised.critical_completion_issue:
        return False

    if (
        len(
            revised.consistency_issues
        )
        > len(
            previous.consistency_issues
        )
    ):
        return False

    if (
        len(
            revised.missing_required_sections
        )
        > len(
            previous.missing_required_sections
        )
    ):
        return False

    return revised.score > previous.score
