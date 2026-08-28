from __future__ import annotations

import re

from app.services.astra_output_contract import ExplicitOutputContract


_EXPLICIT_NO_WEB_RE = re.compile(
    r"(?:"
    r"\b(?:do\s+not|don't|dont|without|no)\s+(?:use\s+)?"
    r"(?:web|browse|browsing|search|internet|sources?|citations?)\b|"
    r"\b(?:web|search|browse|internet|sources?|citations?)\s+"
    r"(?:use\s+)?(?:mat|nahin|nahi|na)\b|"
    r"(?:वेब|इंटरनेट|सर्च).{0,18}(?:मत|नहीं)|"
    r"(?:बिना|बगैर|मत|नहीं).{0,18}(?:वेब|इंटरनेट|सर्च)|"
    r"(?:ویب|انٹرنیٹ|سرچ).{0,18}(?:مت|نہیں)|"
    r"(?:بغیر|مت|نہیں).{0,18}(?:ویب|انٹرنیٹ|سرچ)"
    r")",
    re.IGNORECASE,
)

_EXPLICIT_WEB_RE = re.compile(
    r"(?:"
    r"\b(?:search|browse|look\s+up|research|verify|check\s+online|"
    r"find\s+online)\b|"
    r"\b(?:latest|current|today|right\s+now|this\s+week|"
    r"this\s+month)\b|"
    r"\b(?:official\s+sources?|citations?|sources?)\b|"
    r"https?://|www\.|"
    r"(?:लेटेस्ट|आज|अभी|वर्तमान|تازہ|آج|ابھی|موجودہ)"
    r")",
    re.IGNORECASE,
)

_SELF_CONTAINED_ACTION_RE = re.compile(
    r"(?:"
    r"\b(?:calculate|compute|rewrite|translate|summari[sz]e|draft|"
    r"format|brainstorm|classify|extract)\b|"
    r"\b(?:make|create|build|prepare|design)\b.{0,28}"
    r"\b(?:plan|table|list|message|email|caption|outline|schedule)\b|"
    r"\b(?:ask|give|provide)\b.{0,24}"
    r"\b(?:questions?|steps?|items?|points?|reasons?|options?)\b|"
    r"\b(?:diagnose|analyse|analyze|evaluate)\b.{0,36}"
    r"\b(?:this|these|given|provided|following|scenario|data|numbers?)\b|"
    r"\b(?:exactly|max(?:imum)?|no\s+more\s+than)\s+\d+\b|"
    r"\b(?:calculate|rewrite|translate|summarize|plan|table|questions?)"
    r"\b.{0,24}\b(?:karo|banao|do|mein)\b|"
    r"(?:गणना|अनुवाद|सारांश|योजना|तालिका|सवाल|प्रश्न)|"
    r"(?:حساب|ترجمہ|خلاصہ|منصوبہ|جدول|سوال)"
    r")",
    re.IGNORECASE,
)

_OFFICIAL_ONLY_RE = re.compile(
    r"(?:"
    r"\b(?:official|primary|first[-\s]?party|government)\s+"
    r"(?:sources?|websites?|docs?|documentation)\b|"
    r"\b(?:sources?|websites?|docs?|documentation)\s+"
    r"(?:must\s+be\s+)?official\b|"
    r"\b(?:only|just)\s+(?:use\s+)?official\s+(?:sources?|websites?|docs?)\b|"
    r"\b(?:sirf|صرف)\s+official\s+(?:sources?|websites?|docs?)\b|"
    r"official\s+(?:sources?|websites?|docs?).{0,16}(?:hi|only|sirf|صرف)|"
    r"(?:केवल|सिर्फ).{0,12}(?:आधिकारिक|official).{0,12}(?:स्रोत|sources?)|"
    r"(?:صرف|فقط).{0,12}(?:سرکاری|آفیشل|official).{0,12}(?:ذرائع|sources?)"
    r")",
    re.IGNORECASE,
)


_STRUCTURED_OUTPUT_RE = re.compile(
    r"(?:"
    r"\b(?:table|matrix|schedule|timeline|checklist|schema)\b|"
    r"\b(?:row|rows|column|columns)\b|"
    r"\b(?:day|days|week|weeks)\b.{0,36}"
    r"\b(?:plan|schedule|table|targets?|responsibilit)\w*|"
    r"(?:तालिका|शेड्यूल|समयरेखा|جدول|شیڈول)"
    r")",
    re.IGNORECASE,
)


_ROMAN_URDU_NO_WEB_RE = re.compile(
    r"(?:"
    r"\b(?:web|internet|search|browse|browsing|sources?|citations?)\b"
    r".{0,96}?"
    r"\b(?:"
    r"(?:use\s+)?mat\s+(?:karo|karna|do)|"
    r"(?:nahi|nahin|na)\s+(?:karo|karna|chahiye)"
    r")\b"
    r"|"
    r"\b(?:"
    r"(?:use\s+)?mat\s+(?:karo|karna|do)|"
    r"(?:nahi|nahin|na)\s+(?:karo|karna|chahiye)"
    r")\b"
    r".{0,96}?"
    r"\b(?:web|internet|search|browse|browsing|sources?|citations?)\b"
    r")",
    re.IGNORECASE,
)


def user_explicitly_forbids_web(request: str) -> bool:
    value = request or ""

    return bool(
        _EXPLICIT_NO_WEB_RE.search(value)
        or _ROMAN_URDU_NO_WEB_RE.search(value)
    )


def user_explicitly_requests_web(request: str) -> bool:
    value = request or ""

    # Explicit negative web authority always wins. A positive keyword such
    # as "search" inside "web search mat karo" must not reactivate retrieval.
    if user_explicitly_forbids_web(value):
        return False

    return bool(_EXPLICIT_WEB_RE.search(value))


def user_requires_official_sources(request: str) -> bool:
    return bool(_OFFICIAL_ONLY_RE.search(request or ""))


def request_is_self_contained_reasoning(request: str) -> bool:
    value = request or ""

    if user_explicitly_requests_web(value):
        return False

    return bool(_SELF_CONTAINED_ACTION_RE.search(value))


def should_suppress_web_context(request: str) -> bool:
    value = request or ""

    if user_explicitly_forbids_web(value):
        return True

    return request_is_self_contained_reasoning(value)


def structured_output_requires_standard_budget(
    request: str,
    contract: ExplicitOutputContract,
) -> bool:
    value = request or ""

    if (
        contract.exact_line_count is not None
        and contract.exact_line_count >= 7
    ):
        return True

    if (
        contract.exact_bullet_count is not None
        and contract.exact_bullet_count >= 7
    ):
        return True

    return bool(_STRUCTURED_OUTPUT_RE.search(value))
