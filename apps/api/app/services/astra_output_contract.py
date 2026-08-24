from __future__ import annotations

from dataclasses import dataclass
import json
import re
import unicodedata


_WORD_RE = re.compile(r"[^\W_]+(?:['’-][^\W_]+)?", re.UNICODE)
_TEMPLATE_LINE_RE = re.compile(
    r"(?m)^\s*([A-Za-z][A-Za-z0-9 /&()_-]{0,48}):\s*\[([^\]\n]{1,160})\]\s*$"
)
_EXACT_LINES_RE = re.compile(
    r"\bexactly\s+(\d{1,2})\s+(?:complete\s+)?lines?\b",
    re.IGNORECASE,
)
_EXACT_BULLETS_RE = re.compile(
    r"\bexactly\s+(\d{1,2})\s+(?:bullet(?:\s+points?)?|bullets?|items?)\b",
    re.IGNORECASE,
)
_MAX_WORDS_RE = re.compile(
    r"\b(?:max(?:imum)?|up\s+to|no\s+more\s+than)\s+(\d{1,4})\s+words?\b",
    re.IGNORECASE,
)
_MARKDOWN_RE = re.compile(
    r"(?m)(?:^#{1,6}\s|^>\s|```|`[^`\n]+`|\*\*[^*\n]+\*\*|__[^_\n]+__)"
)
_BULLET_RE = re.compile(r"(?m)^\s*(?:[-*+]\s+|\d+[.)]\s+)")
_HEADING_RE = re.compile(r"(?m)^\s*#{1,6}\s+\S")
_ARABIC_RE = re.compile(r"[\u0600-\u06ff]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")


@dataclass(frozen=True)
class ExplicitOutputContract:
    exact_line_count: int | None = None
    exact_bullet_count: int | None = None
    global_max_words: int | None = None
    required_line_labels: tuple[str, ...] = ()
    label_max_words: tuple[tuple[str, int], ...] = ()
    plain_text_only: bool = False
    json_only: bool = False
    forbid_markdown: bool = False
    forbid_bullets: bool = False
    forbid_headings: bool = False
    forbid_extra_explanation: bool = False
    response_language: str | None = None

    @property
    def enforceable(self) -> bool:
        return any(
            (
                self.exact_line_count is not None,
                self.exact_bullet_count is not None,
                self.global_max_words is not None,
                bool(self.required_line_labels),
                bool(self.label_max_words),
                self.plain_text_only,
                self.json_only,
                self.forbid_markdown,
                self.forbid_bullets,
                self.forbid_headings,
                self.forbid_extra_explanation,
                self.response_language is not None,
            )
        )

    @property
    def short_final_answer(self) -> bool:
        if self.exact_line_count is not None:
            return self.exact_line_count <= 6
        if self.exact_bullet_count is not None:
            return self.exact_bullet_count <= 6
        if self.global_max_words is not None:
            return self.global_max_words <= 140
        if self.required_line_labels:
            return len(self.required_line_labels) <= 6
        return False

    def suggested_max_output_tokens(self) -> int | None:
        if not self.enforceable:
            return None

        estimated_words: int | None = self.global_max_words

        if self.label_max_words:
            label_estimate = (
                sum(limit for _label, limit in self.label_max_words)
                + len(self.required_line_labels) * 3
            )
            estimated_words = (
                label_estimate
                if estimated_words is None
                else min(estimated_words, label_estimate)
            )

        if estimated_words is None and self.exact_line_count is not None:
            estimated_words = max(18, self.exact_line_count * 28)

        if estimated_words is None and self.exact_bullet_count is not None:
            estimated_words = max(24, self.exact_bullet_count * 30)

        if estimated_words is None:
            return 320

        return max(64, min(720, int(estimated_words * 2.2) + 32))


def _normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value or "").strip()


def _words(value: str) -> tuple[str, ...]:
    return tuple(_WORD_RE.findall(_normalize(value)))


def _requested_language(value: str) -> str | None:
    if re.search(r"\broman\s+urdu\b", value, re.IGNORECASE):
        return "roman_ur"
    if re.search(r"(?:\burdu\b|اردو)", value, re.IGNORECASE):
        return "ur"
    if re.search(r"(?:\bhindi\b|हिंदी)", value, re.IGNORECASE):
        return "hi"
    if re.search(r"\b(?:english|angrezi)\b", value, re.IGNORECASE):
        return "en"
    return None


def infer_explicit_output_contract(request: str) -> ExplicitOutputContract:
    value = _normalize(request)

    line_match = _EXACT_LINES_RE.search(value)
    bullet_match = _EXACT_BULLETS_RE.search(value)

    exact_line_count = int(line_match.group(1)) if line_match else None
    exact_bullet_count = int(bullet_match.group(1)) if bullet_match else None

    labels: list[str] = []
    label_limits: list[tuple[str, int]] = []

    for match in _TEMPLATE_LINE_RE.finditer(value):
        label = " ".join(match.group(1).split()).strip()
        placeholder = match.group(2)

        if label and label.casefold() not in {item.casefold() for item in labels}:
            labels.append(label)

        limit_match = _MAX_WORDS_RE.search(placeholder)
        if limit_match:
            label_limits.append((label, int(limit_match.group(1))))

    # Field placeholders can carry per-field limits. Remove them before looking
    # for a true answer-wide maximum.
    global_view = _TEMPLATE_LINE_RE.sub("", value)
    global_word_match = _MAX_WORDS_RE.search(global_view)
    global_max_words = int(global_word_match.group(1)) if global_word_match else None

    lower = value.casefold()
    roman_negative = (
        "mat dena" in lower
        or "mat do" in lower
        or "use mat" in lower
        or "mat karo" in lower
    )

    plain_text_only = bool(re.search(r"\bplain\s+text\b", lower))
    json_only = bool(re.search(r"\bjson\s+only\b", lower))

    forbid_markdown = bool(
        re.search(r"\b(?:no|without)\s+(?:any\s+)?markdown\b", lower)
        or ("markdown" in lower and roman_negative)
        or re.search(r"\b(?:no|without)\s+(?:bold|formatting)\b", lower)
        or ("bold" in lower and roman_negative)
    )
    forbid_bullets = bool(
        re.search(r"\b(?:no|without)\s+(?:bullet(?:\s+points?)?|bullets?)\b", lower)
        or ("bullet" in lower and roman_negative)
    )
    forbid_headings = bool(
        re.search(r"\b(?:no|without)\s+headings?\b", lower)
        or ("heading" in lower and roman_negative)
    )
    forbid_extra_explanation = bool(
        re.search(
            r"\b(?:no|without)\s+(?:any\s+)?extra\s+(?:explanation|text|commentary)\b",
            lower,
        )
        or ("extra explanation" in lower and roman_negative)
    )

    return ExplicitOutputContract(
        exact_line_count=exact_line_count,
        exact_bullet_count=exact_bullet_count,
        global_max_words=global_max_words,
        required_line_labels=tuple(labels),
        label_max_words=tuple(label_limits),
        plain_text_only=plain_text_only,
        json_only=json_only,
        forbid_markdown=forbid_markdown,
        forbid_bullets=forbid_bullets,
        forbid_headings=forbid_headings,
        forbid_extra_explanation=forbid_extra_explanation,
        response_language=_requested_language(value),
    )


def render_explicit_output_contract(contract: ExplicitOutputContract) -> str:
    if not contract.enforceable:
        return ""

    rules: list[str] = []

    if contract.exact_line_count is not None:
        rules.append(f"exactly {contract.exact_line_count} non-empty lines")
    if contract.exact_bullet_count is not None:
        rules.append(f"exactly {contract.exact_bullet_count} bullet/items")
    if contract.global_max_words is not None:
        rules.append(f"no more than {contract.global_max_words} words total")
    if contract.required_line_labels:
        rules.append(
            "required line labels in order: "
            + " | ".join(contract.required_line_labels)
        )
    if contract.label_max_words:
        rules.append(
            "per-label word limits: "
            + " | ".join(
                f"{label} <= {limit} words after the label"
                for label, limit in contract.label_max_words
            )
        )
    if contract.plain_text_only:
        rules.append("plain text only")
    if contract.json_only:
        rules.append("valid JSON only with no surrounding prose")
    if contract.forbid_markdown:
        rules.append("no Markdown or bold/code formatting")
    if contract.forbid_bullets:
        rules.append("no bullets or numbered-list markers")
    if contract.forbid_headings:
        rules.append("no headings")
    if contract.forbid_extra_explanation:
        rules.append("no extra explanation outside the requested structure")
    if contract.response_language:
        rules.append(
            "response language/script request: "
            + contract.response_language
        )

    return (
        " HIGHEST-PRIORITY USER OUTPUT CONTRACT: "
        + "; ".join(rules)
        + ". These are explicit final-answer constraints from the user. "
        "They override generic depth, domain-template, marketing, upgrade, sales "
        "and optional-explanation instructions. Think as deeply as needed internally, "
        "but return only the requested final shape. "
    )


def _nonempty_lines(answer: str) -> list[str]:
    return [line.strip() for line in (answer or "").splitlines() if line.strip()]


def _line_for_label(lines: list[str], label: str) -> str | None:
    prefix = (label.strip() + ":").casefold()
    for line in lines:
        if line.casefold().startswith(prefix):
            return line
    return None


def validate_explicit_output_contract(
    answer: str,
    contract: ExplicitOutputContract,
) -> tuple[str, ...]:
    if not contract.enforceable:
        return ()

    value = (answer or "").strip()
    if not value:
        return ("answer is empty",)

    issues: list[str] = []
    lines = _nonempty_lines(value)

    if (
        contract.exact_line_count is not None
        and len(lines) != contract.exact_line_count
    ):
        issues.append(
            f"expected exactly {contract.exact_line_count} non-empty lines; got {len(lines)}"
        )

    if contract.exact_bullet_count is not None:
        bullet_count = len(_BULLET_RE.findall(value))
        if bullet_count != contract.exact_bullet_count:
            issues.append(
                f"expected exactly {contract.exact_bullet_count} bullet/items; got {bullet_count}"
            )

    if (
        contract.global_max_words is not None
        and len(_words(value)) > contract.global_max_words
    ):
        issues.append(f"answer exceeds {contract.global_max_words} words")

    if contract.required_line_labels:
        for index, label in enumerate(contract.required_line_labels):
            if index >= len(lines):
                issues.append(f"missing required line label: {label}")
                continue
            if not lines[index].casefold().startswith(
                (label.strip() + ":").casefold()
            ):
                issues.append(f"line {index + 1} must start with {label}:")

    for label, limit in contract.label_max_words:
        line = _line_for_label(lines, label)
        if line is None:
            issues.append(f"missing required line label: {label}")
            continue
        body = line.split(":", 1)[1].strip()
        if len(_words(body)) > limit:
            issues.append(f"{label} exceeds {limit} words")

    if contract.json_only:
        try:
            json.loads(value)
        except Exception:
            issues.append("answer is not valid JSON-only output")

    if (
        (contract.plain_text_only or contract.forbid_markdown)
        and _MARKDOWN_RE.search(value)
    ):
        issues.append("Markdown/formatting is present")

    if contract.forbid_bullets and _BULLET_RE.search(value):
        issues.append("bullet/list formatting is present")
    if contract.forbid_headings and _HEADING_RE.search(value):
        issues.append("heading formatting is present")

    if (
        contract.response_language == "roman_ur"
        and (_ARABIC_RE.search(value) or _DEVANAGARI_RE.search(value))
    ):
        issues.append(
            "Roman Urdu was requested but non-Latin Urdu/Hindi script is present"
        )
    if contract.response_language == "ur" and _DEVANAGARI_RE.search(value):
        issues.append("Urdu was requested but Devanagari script is present")
    if contract.response_language == "hi" and _ARABIC_RE.search(value):
        issues.append("Hindi was requested but Arabic-script Urdu is present")

    return tuple(dict.fromkeys(issues))


def _strip_simple_markdown(value: str) -> str:
    cleaned = value.replace("**", "").replace("__", "")
    return re.sub(r"(?m)^#{1,6}\s+", "", cleaned)


def _split_required_labels(
    value: str,
    labels: tuple[str, ...],
) -> str:
    result = value
    for label in labels[1:]:
        result = re.sub(
            rf"[ \t]+(?={re.escape(label)}\s*:)",
            "\n",
            result,
            flags=re.IGNORECASE,
        )
    return result


def mechanically_normalize_output(
    answer: str,
    contract: ExplicitOutputContract,
) -> str:
    value = (answer or "").strip()
    if not value:
        return value

    if contract.plain_text_only or contract.forbid_markdown:
        value = _strip_simple_markdown(value)

    if contract.required_line_labels:
        value = _split_required_labels(value, contract.required_line_labels)

    lines = _nonempty_lines(value)

    # Conservative only: if every labeled line is present, discard unrelated
    # wrapper prose. Do not invent or semantically rewrite content here.
    if contract.required_line_labels:
        selected: list[str] = []
        for label in contract.required_line_labels:
            line = _line_for_label(lines, label)
            if line is not None:
                selected.append(line)
        if len(selected) == len(contract.required_line_labels):
            lines = selected

    return "\n".join(lines).strip()


def build_output_contract_revision_input(
    *,
    user_request: str,
    current_answer: str,
    contract: ExplicitOutputContract,
    issues: tuple[str, ...],
) -> str:
    failures = "\n".join(f"- {item}" for item in issues[:12])
    return (
        "CURRENT USER REQUEST (AUTHORITATIVE):\n"
        + (user_request or "").strip()
        + "\n\n"
        + render_explicit_output_contract(contract).strip()
        + "\n\nCURRENT DRAFT:\n"
        + (current_answer or "").strip()
        + "\n\nOUTPUT-CONTRACT FAILURES:\n"
        + failures
        + "\n\nRewrite once. Preserve the useful meaning, correct any factual or "
        "reasoning problem you notice, and satisfy every explicit final-output "
        "constraint exactly. Do not add meta-commentary, marketing, plan/upgrade "
        "messaging, apologies or explanation outside the requested output. "
        "Return only the corrected customer-facing answer."
    )
