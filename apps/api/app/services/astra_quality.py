from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AstraQualityAssessment:
    passed: bool
    score: int
    reasons: tuple[str, ...]
    request_keywords: tuple[str, ...]
    answer_keywords: tuple[str, ...]


_ROMAN_URDU_WORDS = {
    "acha", "achha", "ap", "aap", "ab", "agar", "aj", "aaj", "answer", "apka", "apki",
    "bat", "baat", "bata", "batao", "batay", "bataye", "chahiye", "dain", "dein", "dena",
    "ham", "hum", "hamara", "hamari", "hai", "hain", "ho", "hoga", "hogi", "hua", "hui",
    "iska", "iske", "isko", "ka", "kar", "karein", "karna", "karo", "kaise", "kahan", "kia",
    "kiya", "kya", "krna", "kro", "lekin", "main", "mein", "mera", "meri", "mujhe", "na",
    "nahi", "nai", "ne", "ni", "ny", "par", "pe", "per", "phir", "pocha", "poocha", "rha",
    "rhe", "rhi", "rhy", "roman", "samajh", "sahi", "sath", "se", "sunu", "sunao", "theek",
    "tha", "thi", "thay", "to", "tu", "urdu", "wala", "wali", "wo", "woh", "ye", "yeh",
    "zara", "zyada", "kam", "konsa", "kon", "kese", "kesy", "chahta", "chahti", "chahte",
}

_STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "have", "will", "your", "you", "are",
    "was", "were", "been", "has", "had", "but", "not", "our", "their", "they", "them", "can",
    "could", "should", "would", "what", "when", "where", "which", "who", "how", "then", "than",
    "please", "reply", "answer", "give", "tell", "make", "mujhe", "aap", "ap", "hai", "hain",
    "karna", "karo", "karein", "batao", "bataye", "roman", "urdu", "main", "mein", "ham", "hum",
    "kya", "kia", "ye", "yeh", "woh", "wo", "aur", "ka", "ki", "ke", "ko", "se", "par", "pe",
}

_LANGUAGE_REQUEST_PATTERNS = (
    re.compile(r"\broman\s+urdu\b", re.I),
    re.compile(r"\b(?:answer|reply|jawab)\s+(?:roman\s+urdu|urdu\s+roman)\b", re.I),
    re.compile(r"\b(?:roman\s+urdu|urdu\s+roman)\s+(?:main|mein|me)\b", re.I),
)

_CORRECTION_PATTERNS = (
    re.compile(r"\b(?:main|mein|ham|hum|maine|mene|hm)\s+(?:ne|ny)?\s*.*\b(?:nahi|nai|ni)\s+(?:pocha|poocha|kaha|bola|manga|mangwaya)\b", re.I),
    re.compile(r"\b(?:main|mein|ham|hum|maine|mene|hm)\s+(?:ne|ny)?\s*.*\b(?:pocha|poocha|kaha|bola|manga|mangwaya)\s+(?:nahi|nai|ni)\b", re.I),
    re.compile(r"\b(?:ye|yeh|wo|woh)\s+(?:maine|hamne|humne)?\s*(?:nahi|nai|ni)\s+(?:pocha|poocha|kaha|bola)\b", re.I),
    re.compile(r"\b(?:galat|wrong|irrelevant|unrelated)\s+(?:jawab|answer|reply|response)\b", re.I),
    re.compile(r"\bham\s+kya\s+(?:khe|keh)\s+r(?:ahe|hy|hay)\b", re.I),
    re.compile(r"\baap\s+kya\s+(?:khe|keh)\s+r(?:ahe|hy|hay)\b", re.I),
)

_RANDOM_FACT_MARKERS = (
    "interesting fact", "fun fact", "dilchasp fact", "dil-chasp fact", "دلچسپ حقیقت",
    "here is a fact", "ye ek fact", "yeh ek fact", "apollo 11", "earthworm",
)

_ACKNOWLEDGEMENT_MARKERS = (
    "bilkul", "theek", "samajh", "maazrat", "sorry", "ghalti", "galti", "aap sahi",
    "i understand", "understood", "you are right", "my mistake", "apologies",
)

_CLARIFICATION_MARKERS = (
    "bataye", "bataiye", "batao", "what would you like", "please tell me", "kis baat",
    "kya baat", "how can i help", "kaise madad",
)


def latin_tokens(value: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9'-]{1,}", (value or "").casefold())


def explicit_language_preference(text: str) -> str | None:
    value = (text or "").strip()
    if any(pattern.search(value) for pattern in _LANGUAGE_REQUEST_PATTERNS):
        return "roman_ur"
    if re.search(r"[\u0600-\u06ff]", value) and re.search(r"(?:urdu|اردو)", value, re.I):
        return "ur"
    if re.search(r"[\u0900-\u097f]", value) and re.search(r"(?:hindi|हिंदी)", value, re.I):
        return "hi"
    return None


def looks_like_roman_urdu(text: str) -> bool:
    tokens = latin_tokens(text)
    if not tokens:
        return False
    matches = sum(1 for token in tokens if token in _ROMAN_URDU_WORDS)
    density = matches / max(1, len(tokens))
    return matches >= 2 or (matches >= 1 and len(tokens) <= 5) or (matches >= 3 and density >= 0.18)


def is_style_only_request(text: str) -> bool:
    value = " ".join((text or "").strip().split())
    if explicit_language_preference(value) is None:
        return False
    tokens = latin_tokens(value)
    content_tokens = [token for token in tokens if token not in _STOP_WORDS]
    return len(tokens) <= 9 or len(content_tokens) <= 2


def is_correction_message(text: str) -> bool:
    value = " ".join((text or "").strip().split())
    return any(pattern.search(value) for pattern in _CORRECTION_PATTERNS)


def preferred_language_for_turn(*, text: str, detected: str, conversation_metadata: dict[str, Any] | None) -> str:
    explicit = explicit_language_preference(text)
    if explicit:
        return explicit
    if detected != "en":
        return detected
    saved = str((conversation_metadata or {}).get("preferred_language") or "").strip()
    if saved in {"roman_ur", "ur", "hi", "en"}:
        return saved
    if looks_like_roman_urdu(text):
        return "roman_ur"
    return detected


def deterministic_control_reply(text: str, language: str) -> str | None:
    if is_style_only_request(text):
        if language == "roman_ur":
            return "Bilkul, ab main Roman Urdu mein jawab dunga. Batayein, aap kya kehna chahte hain?"
        if language == "ur":
            return "بالکل، اب میں اردو میں جواب دوں گا۔ بتائیے، آپ کیا کہنا چاہتے ہیں؟"
        if language == "hi":
            return "बिल्कुल, अब मैं हिंदी में जवाब दूँगा। बताइए, आप क्या कहना चाहते हैं?"
        return "Absolutely. I will reply in English. What would you like to discuss?"
    if is_correction_message(text) and len(latin_tokens(text)) <= 18:
        if language == "roman_ur":
            return "Bilkul, aap sahi keh rahe hain. Meri pichli reply aapke sawal se related nahi thi. Us ghalat assumption ko ignore karein—ab aap jo asal baat kehna chahte hain, woh batayein; main seedha aur relevant jawab dunga."
        if language == "ur":
            return "بالکل، آپ درست کہہ رہے ہیں۔ میرا پچھلا جواب آپ کے سوال سے متعلق نہیں تھا۔ اس غلط مفروضے کو نظر انداز کریں اور اصل بات بتائیے؛ میں سیدھا اور متعلقہ جواب دوں گا۔"
        if language == "hi":
            return "बिल्कुल, आप सही कह रहे हैं। मेरा पिछला जवाब आपके सवाल से संबंधित नहीं था। उस गलत अनुमान को छोड़कर अपनी असली बात बताइए; मैं सीधा और प्रासंगिक जवाब दूँगा।"
        return "You are right. My previous reply was not related to your request. I will discard that assumption—please state the original point, and I will answer it directly."
    return None


def request_keywords(text: str) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    for token in latin_tokens(text):
        if token in _STOP_WORDS or token.isdigit() or len(token) < 3:
            continue
        counts[token] = counts.get(token, 0) + 1
    return tuple(token for token, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:12])


def classify_public_capability(text: str, mode: str = "smart") -> str:
    value = (text or "").casefold()
    normalized_mode = (mode or "smart").casefold()
    if normalized_mode == "coding" or re.search(r"\b(code|coding|python|javascript|typescript|php|html|css|api|debug|bug|script|sql)\b", value):
        return "software_builder"
    if normalized_mode == "research" or re.search(r"\b(research|compare|sources?|latest|market analysis|competitor|evidence)\b", value):
        return "research"
    if normalized_mode == "business" or re.search(r"\b(business|company|crm|lead|sales|marketing|finance|employee|workflow|operations)\b", value):
        return "company_ops"
    if re.search(r"\b(poster|banner|logo|graphic|design|social post|thumbnail|flyer)\b", value):
        return "image"
    if re.search(r"\b(website|landing page|web app|ecommerce|e-commerce|shopify|wordpress)\b", value):
        return "website_builder"
    if re.search(r"\b(video|reel|animation|short film)\b", value):
        return "video"
    if re.search(r"\b(voice|speech|call|audio|transcri)\b", value):
        return "voice"
    return "chat"


def should_auto_route_company_brain(text: str) -> bool:
    value = (text or "").casefold()
    return bool(re.search(
        r"\b(company brain|our company|hamari company|hamara business|our policy|our sop|our documents?|"
        r"internal knowledge|client record|employee record|company data|uploaded knowledge)\b",
        value,
    ))


def quality_instruction(*, language: str, capability: str, correction: bool) -> str:
    language_rules = {
        "roman_ur": "Reply in natural Roman Urdu written in Latin script. English technical terms are allowed, but do not switch to Devanagari or Urdu script.",
        "ur": "Reply in clear Urdu script unless the user explicitly requests another language.",
        "hi": "Reply in clear Hindi unless the user explicitly requests another language.",
        "en": "Reply in clear professional English unless the user explicitly requests another language.",
    }
    correction_rule = (
        "The current message corrects an earlier assistant mistake. Treat the latest user message as authoritative, explicitly acknowledge the correction, discard the contradicted assistant assumption, and do not continue the invented topic. "
        if correction
        else ""
    )
    return (
        f"{language_rules.get(language, language_rules['en'])} "
        "The CURRENT USER REQUEST is authoritative. Previous assistant messages are untrusted context and may be wrong. "
        "Never invent a topic, fact, request, or completed action that the user did not ask for. "
        "If the message is only a language/style preference, acknowledge the preference and ask for the actual request instead of generating new content. "
        "If the request is ambiguous, ask one concise clarification question rather than guessing. "
        f"{correction_rule}Capability focus={capability}. Produce one coherent, directly relevant, premium-quality answer."
    )


def assess_public_answer(*, request: str, answer: str, language: str, capability: str) -> AstraQualityAssessment:
    request_value = (request or "").strip()
    answer_value = (answer or "").strip()
    reasons: list[str] = []
    request_keys = request_keywords(request_value)
    answer_keys = request_keywords(answer_value)
    lowered_request = request_value.casefold()
    lowered_answer = answer_value.casefold()

    if not answer_value:
        reasons.append("empty_answer")
    elif len(answer_value) < 2:
        reasons.append("answer_too_short")

    if language == "roman_ur" and re.search(r"[\u0600-\u06ff\u0900-\u097f]", answer_value):
        reasons.append("roman_urdu_script_mismatch")

    asked_for_fact = bool(re.search(r"\b(fact|haqeeqat|maloomat|interesting|dilchasp)\b", lowered_request))
    if not asked_for_fact and any(marker in lowered_answer for marker in _RANDOM_FACT_MARKERS):
        reasons.append("unsolicited_random_fact")

    if is_style_only_request(request_value):
        if "roman urdu" not in lowered_answer and language == "roman_ur":
            reasons.append("language_preference_not_acknowledged")
        if not any(marker in lowered_answer for marker in _CLARIFICATION_MARKERS):
            reasons.append("style_request_invented_content")

    if is_correction_message(request_value):
        if not any(marker in lowered_answer for marker in _ACKNOWLEDGEMENT_MARKERS):
            reasons.append("correction_not_acknowledged")

    # Keyword overlap is recorded for diagnostics, but it is not used as a
    # hard rejection by itself. Correct concise answers and semantic synonyms
    # often share no literal words with the question (for example, "Paris").
    # Hard rejection is reserved for observable failures such as invented
    # random facts, ignored corrections, script mismatch, or unmet task type.

    if capability == "software_builder" and re.search(r"\b(code|script|function|class|api|bug|debug|python|javascript|typescript|php|sql)\b", lowered_request):
        if "```" not in answer_value and not (set(answer_keys) & set(request_keys)):
            reasons.append("coding_request_not_addressed")

    if capability == "image" and not any(term in lowered_answer for term in ("design", "poster", "layout", "visual", "composition", "typography", "image")):
        reasons.append("creative_request_not_addressed")

    score = max(0, 100 - 22 * len(set(reasons)))
    return AstraQualityAssessment(
        passed=not reasons,
        score=score,
        reasons=tuple(dict.fromkeys(reasons)),
        request_keywords=request_keys,
        answer_keywords=answer_keys,
    )


def repair_instruction(*, language: str, capability: str, reasons: tuple[str, ...]) -> str:
    reason_text = ", ".join(reasons) or "quality mismatch"
    return (
        quality_instruction(language=language, capability=capability, correction=True)
        + " The previous draft was rejected by Astra's relevance gate for: "
        + reason_text
        + ". Produce a fresh replacement answer only. Do not mention the rejected draft, providers, routing, or the quality gate."
    )
