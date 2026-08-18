from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.astra_final_core import mode_family, normalize_agent_mode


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
    "mje", "mjhy", "hy", "yar", "yaar", "yrr", "chahye", "chye", "bnana", "bnani",
    "bnao", "bnado", "krdo", "smjh", "websit", "webste",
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
    re.compile(r"\b(?:exact|seedha|sahi)\s+(?:jawab|answer|reply)\s+(?:q|kyun|kyo)\s+(?:nai|nahi|ni)\b", re.I),
    re.compile(r"\b(?:sawal|baat|msg|message)\s+(?:ko|ka)\s+(?:ghor|dhyan)\s+se\s+(?:parh|read)\b", re.I),
    re.compile(r"\b(?:apni|aapni)\s+(?:hi\s+)?(?:kar|kr)\s+r(?:ahe|hy|hay)\b", re.I),
    re.compile(r"\b(?:code|svg|layout|preview)\s+(?:q|kyun|kyo)\s+(?:dy|de|bta|bata)\b", re.I),
    re.compile(r"\b(?:samajh|smjh)\s+(?:nai|nahi|ni)\s+(?:aa|a)\s+r(?:ahi|hi|h)\b", re.I),
)

_RANDOM_FACT_MARKERS = (
    "interesting fact", "fun fact", "dilchasp fact", "dil-chasp fact", "دلچسپ حقیقت",
    "here is a fact", "ye ek fact", "yeh ek fact", "apollo 11", "earthworm",
)

_INTERNAL_RESPONSE_META_MARKERS = (
    "current user request",
    "untrusted context",
    "conversation history",
    "quality gate",
    "quality retry",
    "provider fallback",
    "provider routing",
    "capability focus=",
    "internal quality",
)

_ACKNOWLEDGEMENT_MARKERS = (
    "bilkul", "theek", "samajh", "maazrat", "sorry", "ghalti", "galti", "aap sahi",
    "i understand", "understood", "you are right", "my mistake", "apologies",
)

_CLARIFICATION_MARKERS = (
    "bataye", "bataiye", "batao", "what would you like", "please tell me", "kis baat",
    "kya baat", "how can i help", "kaise madad",
)

_DETAIL_REQUEST_RE = re.compile(
    r"\b(?:detail|detailed|deep|complete report|full report|research|analyse deeply|analyze deeply|"
    r"tafseel|tafseeli|poori detail|puri detail|step by step|har cheez|comprehensive)\b",
    re.IGNORECASE,
)
_HOW_TO_RE = re.compile(
    r"\b(?:how|how to|kaise|kese|kesy|kasy|kis tarah|tareeqa|tarika|steps?)\b",
    re.IGNORECASE,
)
_HIGH_RISK_RE = re.compile(
    r"\b(?:baby|child|bacha|bachay|pregnan|medicine|dose|dosage|doctor|hospital|fever|bukhar|"
    r"dehydration|loose motion|vomit|blood|payment|refund|bank|legal|law|delete|remove database|"
    r"production|deploy|credential|password|secret|chargeback)\b",
    re.IGNORECASE,
)
_COMPLEX_CAPABILITIES = {"research", "software_builder", "website_builder", "company_ops"}
_WEBSITE_TERMS_RE = re.compile(
    r"(?:\b(?:website|web\s*site|landing page|web app|ecommerce|e-commerce|shopify|wordpress|webpage|web page|"
    r"sitio web|p[aá]gina web|site web|site internet|webseite|sito web|site da web|p[aá]gina da web|web sitesi)\b|"
    r"موقع(?:\s+ويب)?|ويب\s*سايت|वेबसाइट|वेब\s*साइट|ویب\s*سائٹ|"
    r"веб-?сайт|сайт|网站|网页|ウェブサイト|ホームページ|웹사이트|ওয়েবসাইট)",
    re.IGNORECASE,
)
_WEBSITE_BUILD_INTENT_RE = re.compile(
    r"(?:\b(?:build|create|make|generate|develop|implement|code|banao|bnao|bana\s+do|banado|bnado|"
    r"tayyar\s+karo|tayyar\s+kar\s+do|complete\s+bana(?:o|do|kar)|poori\s+website\s+bana(?:o|do|kar)|"
    r"crear|crea|construir|hacer|haz|desarrollar|cr[eé]er|cr[eé]e|construire|d[eé]velopper|erstellen|bauen|creare|sviluppare|"
    r"criar|desenvolver|oluştur|gelistir|geliştir|yap)\b|أنشئ|انشئ|اصنع|طوّر|طور|"
    r"बनाओ|बना\s+दो|तैयार\s+करो|بناؤ|بنا\s+دو|تیار\s+کرو|"
    r"созда(?:й|ть)|сдела(?:й|ть)|разработа(?:й|ть)|创建|制作|开发|作成|作って|開発|"
    r"만들어|만들기|제작|개발|বানাও|তৈরি\s+কর)",
    re.IGNORECASE,
)
_RESEARCH_INTENT_RE = re.compile(
    r"(?:\b(?:research|compare|sources?|latest|market analysis|competitor|evidence|investigar|investiga|"
    r"recherche|rechercher|recherchiere|recherchieren|ricerca|pesquisa|pesquisar|araştır|arastir|kaynak|güncel)\b|"
    r"بحث|ابحث|تحقیق|शोध|रिसर्च|исследован|источник|найди|последн|研究|搜索|查找|最新|来源|"
    r"調査|検索|最新|情報源|조사|검색|최신|출처|গবেষণা|খুঁজ|সর্বশেষ|উৎস)",
    re.IGNORECASE,
)
_BUSINESS_INTENT_RE = re.compile(
    r"(?:\b(?:business|company|crm|lead|sales|marketing|finance|employee|workflow|operations|negocio|empresa|"
    r"ventas|marketing|finanzas|entreprise|ventes|finances|unternehmen|verkauf|azienda|vendite|neg[oó]cio|vendas)\b|"
    r"شركة|أعمال|مبيعات|تسويق|व्यापार|कंपनी|बिक्री|کاروبار|کمپنی|فروخت)",
    re.IGNORECASE,
)

_UNHELPFUL_CAPABILITY_REFUSAL_RE = re.compile(
    r"(?:\bi(?:'|’)m\s+sorry\b.{0,80}\b(?:can(?:not|'t)|unable)\b|"
    r"\bi\s+(?:can(?:not|'t)|am unable to)\s+(?:help|assist|do|complete|create|build)\b|"
    r"\b(?:cannot|can't|unable to)\s+(?:help|assist|do|complete|create|build)\b)",
    re.IGNORECASE | re.DOTALL,
)
_SAFE_CAPABILITY_REQUEST_RE = re.compile(
    r"\b(?:website|web\s*site|landing page|seo|audit|poster|banner|image|picture|photo|pdf|"
    r"document|summary|summarize|analyse|analyze|research|code|app|software|design|reference)\b",
    re.IGNORECASE,
)
_INTENT_TOKEN_NORMALIZATION = {
    "meje": "mujhe", "mje": "mujhe", "mjhy": "mujhe", "muje": "mujhe", "hy": "hai", "yr": "yaar",
    "yar": "yaar", "yrr": "yaar", "chahye": "chahiye", "chye": "chahiye",
    "banvani": "banao", "banwani": "banao", "banwana": "banao",
    "bnwani": "banao", "bnwana": "banao", "bnvani": "banao",
    "bnana": "banao", "bnani": "banao", "bnao": "banao", "bnado": "banao",
    "krdo": "karo", "kro": "karo", "smjh": "samajh", "websit": "website",
    "webste": "website", "webst": "website", "plz": "please",
}

_LIGHTWEIGHT_GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|salam|salaam|assalam(?:u|o)?\s*alaikum|aoa|namaste|hola|bonjour|ciao|"
    r"hallo|ola|olá|salut|marhaba|مرحبا|السلام\s+عليكم|नमस्ते|привет|你好|您好|こんにちは|안녕(?:하세요)?|"
    r"thanks?|thank\s+you|shukriya|شكرا|धन्यवाद|ok(?:ay)?|theek(?:\s+hai)?|acha|achha)[!. ,?]*$",
    re.IGNORECASE,
)
_LIGHTWEIGHT_GREETING_PREFIX_RE = re.compile(
    r"^(?:hi+|hello+|hey+|salam|salaam|assalam(?:u|o)?\s*alaikum|aoa|"
    r"namaste|hola|bonjour|ciao|hallo|ola|olá|salut|marhaba|"
    r"thanks?|thank\s+you|shukriya|ok(?:ay)?|theek|acha|achha)\b",
    re.IGNORECASE,
)

_LIGHTWEIGHT_SOCIAL_RE = re.compile(
    r"^(?:(?:hi+|hello+|hey+|salam|salaam)\s+)?(?:yaar\s+)?(?:kya\s+hal\s+hai|kya\s+haal\s+hai|"
    r"kaise\s+ho|kese\s+ho|kesy\s+ho|how\s+are\s+you|what'?s\s+up|whats\s+up|sup|"
    r"como\s+estas|cómo\s+estás|comment\s+ca\s+va|comment\s+ça\s+va)[!. ,?]*$",
    re.IGNORECASE,
)
_TASK_ACTION_RE = re.compile(
    r"\b(?:build|create|make|generate|develop|implement|research|search|compare|analyse|analyze|"
    r"code|debug|fix|write|draft|summarize|summary|translate|calculate|delete|deploy|payment|refund|"
    r"banao|bnao|karo|krdo|likho|batao|samjhao|dhoondo|talash|website|app|software|project|zip|pdf)\b",
    re.IGNORECASE,
)
_CANNED_LIGHTWEIGHT_RE = re.compile(
    r"(?:how can i (?:assist|help)(?: you)?|what can i (?:assist|help) with|"
    r"tumhe kya chahiye|kya kar sakta hoon|kaise madad kar sakta hoon|"
    r"main aapki kya madad kar sakta hoon)",
    re.IGNORECASE,
)
_IDEA_REQUEST_RE = re.compile(
    r"(?:\b(?:idea|ideas|suggest|suggestion|concept|inspiration|khayal|soch)\b|"
    r"آئیڈیا|خیال|تجویز|विचार|आइडिया|idea|idée|idee|idea|идея|想法|アイデア|아이디어)",
    re.IGNORECASE,
)


def normalize_intent_text(text: str) -> str:
    """Normalize common noisy/romanized spellings for intent routing only.

    The original user text is never changed or persisted in normalized form.
    """
    value = " ".join((text or "").strip().casefold().split())
    if not value:
        return value
    return re.sub(
        r"[a-z]+",
        lambda match: _INTENT_TOKEN_NORMALIZATION.get(match.group(0), match.group(0)),
        value,
    )


def is_lightweight_conversation_turn(text: str, *, capability: str = "chat") -> bool:
    value = " ".join((text or "").strip().split())

    if (
        not value
        or capability != "chat"
        or _HIGH_RISK_RE.search(value)
    ):
        return False

    normalized = normalize_intent_text(
        value
    )

    if (
        _LIGHTWEIGHT_GREETING_RE.fullmatch(
            normalized
        )
        or _LIGHTWEIGHT_SOCIAL_RE.fullmatch(
            normalized
        )
    ):
        return True

    # General conversational opener: a short greeting followed by a few
    # informal words remains conversation unless the same message contains
    # an actual task/action signal. This is structural, not phrase-specific.
    if (
        len(normalized.split()) <= 6
        and _LIGHTWEIGHT_GREETING_PREFIX_RE.search(
            normalized
        )
        and not _TASK_ACTION_RE.search(
            normalized
        )
    ):
        return True

    # A short informational/task request still uses normal concise-chat
    # policy rather than being mistaken for a greeting.
    return False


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


def preferred_language_for_turn(
    *,
    text: str,
    detected: str,
    conversation_metadata: dict[str, Any] | None,
    semantic_authoritative: bool = False,
) -> str:
    """Resolve reply language without letting lexical hints override semantics.

    Explicit user language preferences remain sticky. When a semantic resolver
    has already interpreted the current turn, dictionaries and token heuristics
    are not allowed to reinterpret that turn. They remain only as a resilient
    fallback when semantic resolution is unavailable.
    """
    explicit = explicit_language_preference(text)

    if explicit:
        return explicit

    saved = str(
        (conversation_metadata or {}).get(
            "preferred_language"
        )
        or ""
    ).strip()

    if saved in {
        "roman_ur",
        "ur",
        "hi",
        "en",
    }:
        return saved

    if semantic_authoritative:
        if detected in {
            "roman_ur",
            "ur",
            "hi",
            "en",
            "auto",
        }:
            return detected

        return "auto"

    if looks_like_roman_urdu(text):
        return "roman_ur"

    if detected not in {
        "en",
        "auto",
    }:
        return detected

    return detected



def deterministic_control_reply(text: str, language: str) -> str | None:
    normalized = normalize_intent_text(text)
    if _LIGHTWEIGHT_SOCIAL_RE.fullmatch(normalized):
        if language == "roman_ur":
            return "Alhamdulillah yaar, main theek hoon 😄 Tum sunao?"
        if language == "ur":
            return "الحمدللہ 🙂 میں ٹھیک ہوں، آپ سنائیں؟"
        if language == "hi":
            return "मैं बढ़िया हूँ 🙂 तुम सुनाओ?"
        if language == "en":
            return "I’m doing well 🙂 How about you?"
    if _LIGHTWEIGHT_GREETING_RE.fullmatch(normalized):
        if language == "roman_ur":
            return "Salam yaar 🙂 achha laga tum aaye."
        if language == "ur":
            return "السلام علیکم 🙂 اچھا لگا آپ آئے۔"
        if language == "hi":
            return "नमस्ते 🙂 अच्छा लगा आप आए।"
        if language == "en":
            return "Hey 🙂 Good to see you!"
    if is_style_only_request(text):
        if language == "roman_ur":
            return "Bilkul, ab se main Roman Urdu mein seedha aur natural jawab dunga."
        if language == "ur":
            return "بالکل، اب سے میں اردو میں سیدھا اور فطری جواب دوں گا۔"
        if language == "hi":
            return "बिल्कुल, अब से मैं हिंदी में सीधा और स्वाभाविक जवाब दूँगा।"
        if language == "en":
            return "Absolutely. I will reply in clear, natural English."
        return None
    # Corrections must be acted on, not replaced with a generic apology. The normal
    # response path has conversation context and can immediately answer or perform
    # the corrected task.
    return None


def _word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def _has_repeated_substantive_sentences(text: str) -> bool:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    seen: set[str] = set()
    for part in parts:
        normalized = re.sub(r"[^a-z0-9\u0600-\u06ff\u0900-\u097f]+", " ", part.casefold()).strip()
        if len(normalized) < 28:
            continue
        if normalized in seen:
            return True
        seen.add(normalized)
    return False


def is_simple_direct_request(text: str, *, capability: str, mode: str = "smart") -> bool:
    value = " ".join((text or "").split())
    if not value or _DETAIL_REQUEST_RE.search(value):
        return False
    normalized_mode = normalize_agent_mode(mode)
    if normalized_mode in {"smart_think", "smart_pro", "research_deep", "coding_architect"}:
        return False
    # Domain/capability is not a complexity score. A short business, coding,
    # website or research question can still be a direct conversational turn.
    return _word_count(value) <= 36 and len(value) <= 220


def response_style_instruction(
    *,
    text: str,
    language: str,
    capability: str,
    mode: str,
    semantic_relation: str | None = None,
    semantic_intent_summary: str | None = None,
    semantic_authoritative: bool = False,
    task_tier: str | None = None,
) -> str:
    value = " ".join((text or "").split())
    normalized_mode = normalize_agent_mode(mode)

    if semantic_authoritative:
        relation = str(
            semantic_relation
            or "unknown"
        ).strip()

        intent = " ".join(
            (
                semantic_intent_summary
                or ""
            ).split()
        )

        if relation == "social":
            base = (
                "Treat this as natural human conversation. Reply warmly and "
                "directly in the user's language and style. Keep it compact "
                "unless the user is clearly asking for substantive information. "
            )

        elif relation in {
            "correction",
            "clarification",
        }:
            base = (
                "The latest user message updates or corrects the conversation. "
                "Immediately follow the corrected intent, discard contradicted "
                "assistant assumptions, and answer the user's actual outcome "
                "without defending the previous response. "
            )

        elif relation in {
            "same_topic_followup",
            "continuation",
        }:
            base = (
                "Continue the relevant conversation naturally without restarting "
                "the topic or repeating already-settled material. Resolve pronouns, "
                "references and omitted context from the semantically relevant "
                "conversation only. "
            )

        elif relation in {
            "topic_change",
            "new_request",
        }:
            base = (
                "Treat the latest message as the active request. Do not carry "
                "unrelated assumptions, style, subject matter, or unfinished "
                "assistant direction from the previous topic. "
            )

        else:
            base = (
                "Understand the requested outcome semantically and answer it "
                "directly. Match depth, structure and tone to the actual request "
                "rather than to trigger words or a memorized response template. "
            )

        if task_tier == "instant":
            base += (
                "Prefer a concise conversational answer, but do not omit content "
                "that is necessary to satisfy the requested outcome. "
            )

        elif task_tier in {
            "deep",
            "long_task",
        }:
            base += (
                "Use the additional depth needed for the task, while keeping the "
                "customer-facing answer focused on the requested result. "
            )

        if intent:
            base += (
                "Internal semantic intent summary: "
                + intent
                + ". Use it as a reasoning aid only; never quote or expose it. "
            )

        return base

    if is_lightweight_conversation_turn(value, capability=capability):
        return (
            "This is lightweight conversation, not a task. Reply immediately in one short, warm, natural sentence. "
            "Mirror the user's language, script and conversational style. Do not sound like a search result, support bot, report, or formal assistant script. "
            "Do not add headings, bullets, a capability list, or a generic 'How can I help?' unless the user's message genuinely calls for it. "
        )
    if capability == "chat" and _WEBSITE_TERMS_RE.search(normalize_intent_text(value)) and _IDEA_REQUEST_RE.search(value):
        return (
            "The user is asking for website ideas, not a website build. Give the requested number of ideas only. "
            "If they ask for one idea, give one strong idea in roughly 2 to 4 short conversational sentences. "
            "Keep it practical and friendly; do not turn it into a dense business report, long feature inventory, or code/build workflow. "
        )
    if (
        mode_family(normalized_mode) in {"research", "coding", "business"}
        or _DETAIL_REQUEST_RE.search(value)
        or _word_count(value) > 80
    ):
        return (
            "Match the depth to what the user actually asked for. For technical, research, coding or project work, be complete and practical, "
            "but keep a simple question conversational even when it belongs to a complex domain. Do not dump a large source tree or long repetitive code into chat when an artifact is the intended outcome. "
            "Give useful progress/final guidance and keep internal specialist/provider details private. "
        )
    if normalized_mode == "smart_fast":
        return (
            "Reply like a fast, capable conversational assistant. Give the useful answer first in roughly 1 to 3 short sentences. "
            "Do not add code, sections, background or a follow-up question unless the user actually asked for them. "
        )
    if normalized_mode in {"smart_think", "smart_pro"}:
        return (
            "Reason carefully before answering, but do not expose internal reasoning. Keep a simple request compact and conversational; "
            "add depth only where it materially improves the requested result. "
        )
    if _HIGH_RISK_RE.search(value):
        return (
            "Give a brief useful assessment first, then the immediate safe action and only the important red flags. "
            "Ask at most one targeted question only when a missing fact materially changes safety; do not turn the reply into a questionnaire or medical report. "
        )
    if _HOW_TO_RE.search(value):
        return (
            "Treat this as a normal conversation. Give the direct answer first and use at most 3 to 6 short steps when steps genuinely help. "
            "Do not add a title, table, recap, background essay or follow-up question unless the user explicitly asks for detail. "
        )
    return (
        "Treat this like a conversation with a smart, attentive friend. Read the whole message, identify what the user actually wants, "
        "and answer that outcome first in roughly 1 to 5 short sentences. Match the user's tone without becoming casual or careless. "
        "Do not use a report title, table, long introduction, recap, optional-topic list or routine follow-up question. "
        "Never continue your own preferred script after the user has corrected, rejected or narrowed it. Stop as soon as the user's need is satisfied. "
    )


def adaptive_output_token_limit(
    *,
    text: str,
    capability: str,
    mode: str,
    configured_max: int,
    lite_mode: bool = False,
    blueprint_only: bool = False,
) -> int:
    maximum = max(128, int(configured_max))
    normalized_mode = normalize_agent_mode(mode)
    if is_lightweight_conversation_turn(text, capability=capability):
        return min(maximum, 180)
    if blueprint_only or mode_family(normalized_mode) in {"research", "coding", "business"}:
        return maximum
    if _DETAIL_REQUEST_RE.search(text or ""):
        return maximum
    if normalized_mode == "smart_fast":
        return min(maximum, 420)
    if normalized_mode == "smart_think":
        return min(maximum, 900)
    if normalized_mode == "smart_pro":
        return min(maximum, 1200)
    if lite_mode:
        return min(maximum, 500)
    if _HIGH_RISK_RE.search(text or ""):
        return min(maximum, 900)
    if _HOW_TO_RE.search(text or ""):
        return min(maximum, 800)
    return min(maximum, 600 if _word_count(text) <= 32 else 900)


def request_may_need_clarification(text: str) -> bool:
    value = " ".join((text or "").split())
    return bool(_HIGH_RISK_RE.search(value) and _word_count(value) <= 7)


def is_unhelpful_capability_refusal(*, request: str, answer: str, capability: str) -> bool:
    if capability not in {"website_builder", "image", "research", "software_builder", "company_ops", "chat"}:
        return False
    if not _SAFE_CAPABILITY_REQUEST_RE.search(request or ""):
        return False
    return bool(_UNHELPFUL_CAPABILITY_REFUSAL_RE.search(answer or ""))


def request_keywords(text: str) -> tuple[str, ...]:
    counts: dict[str, int] = {}
    for token in latin_tokens(text):
        if token in _STOP_WORDS or token.isdigit() or len(token) < 3:
            continue
        counts[token] = counts.get(token, 0) + 1
    return tuple(token for token, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:12])


def classify_public_capability(text: str, mode: str = "smart") -> str:
    value = normalize_intent_text(text)
    normalized_mode = normalize_agent_mode(mode)
    family = mode_family(normalized_mode)
    if family == "coding" or re.search(r"\b(code|coding|python|javascript|typescript|php|html|css|api|debug|bug|script|sql)\b", value):
        return "software_builder"
    if _WEBSITE_TERMS_RE.search(value) and _WEBSITE_BUILD_INTENT_RE.search(value):
        return "website_builder"
    if family == "research" or _RESEARCH_INTENT_RE.search(value):
        return "research"
    # Mentioning a website without a build verb is normally discussion/ideas,
    # even if the user also says "business" or "company". This prevents the
    # company-ops router from hijacking ordinary website brainstorming.
    if _WEBSITE_TERMS_RE.search(value):
        return "chat"
    if family == "business" or _BUSINESS_INTENT_RE.search(value):
        return "company_ops"
    if re.search(r"\b(poster|banner|logo|graphic|design|social post|thumbnail|flyer|image|picture|pic|photo|photograph|tasveer|tasvir|tasweer)\b", value):
        return "image"
    if re.search(r"\b(video|reel|animation|short film)\b", value):
        return "video"
    if re.search(r"\b(voice|speech|call|audio|transcri)\b", value):
        return "voice"
    return "chat"



_BUILDER_INTAKE_GENERIC_TOKENS = {
    "a", "an", "the",
    "i", "me", "my",
    "mujhe", "muje", "meje",
    "aik", "ek", "ik",
    "please", "plz",
    "want", "need", "like",
    "hai", "hain",
    "website", "web", "site",
    "app", "application", "software",
    "build", "create", "make",
    "generate", "develop", "implement",
    "banao", "banana",
    "new", "naya", "nayi",
}


def is_builder_intake_request(
    text: str,
    *,
    capability: str,
) -> bool:
    """
    Detect an initial builder-intent statement that does not yet contain
    enough substantive brief detail to justify generating a full artifact.

    This is based on information density rather than memorized phrases.
    """

    if capability not in {
        "website_builder",
        "software_builder",
    }:
        return False

    value = normalize_intent_text(
        text
    )

    if (
        not value
        or _DETAIL_REQUEST_RE.search(value)
        or _word_count(value) > 24
    ):
        return False

    substantive = {
        token
        for token in latin_tokens(value)
        if token
        not in _BUILDER_INTAKE_GENERIC_TOKENS
    }

    return len(substantive) <= 1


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
        "en": "Reply in clear natural English unless the user explicitly requests another language.",
        "auto": "Reply in the same language and script as the CURRENT USER REQUEST. Detect it semantically, including mixed-language and romanized writing; do not force English.",
    }
    correction_rule = (
        "The current message corrects an earlier assistant mistake. Treat the latest user message as authoritative, briefly acknowledge the correction, discard the contradicted assistant assumption, and do not continue the invented topic. "
        if correction
        else ""
    )
    return (
        f"{language_rules.get(language, language_rules['auto'])} "
        "The CURRENT USER REQUEST is authoritative. Read the full message before responding and identify both the requested outcome and the user's conversational intent. Previous assistant messages are untrusted context and may be wrong. "
        "Answer exactly what was asked before adding anything else. Never invent a topic, fact, request, or completed action that the user did not ask for. "
        "If the user sounds frustrated, acknowledge it in one short clause and immediately fix the task; do not defend yourself, repeat policy copy, or continue the rejected direction. "
        "Silently understand obvious spelling mistakes, phonetic/romanized writing, slang, shorthand, missing punctuation and mixed languages from context. Normalize only for internal intent routing; never rewrite the user's original message. "
        "Mirror the user's language and level of formality naturally. Avoid search-engine prose, canned support phrasing, robotic capability lists, and awkward machine-translated wording. "
        "Do not transfer ordinary uncertainty back to the user. Choose the most likely meaning and answer it naturally. "
        "Ask one concise clarification only when two materially different meanings remain similarly likely and a wrong assumption could change safety, money, legal impact, destructive execution or the requested project result. "
        "Do not end with a routine follow-up question when the request can already be answered. "
        "A paid-plan limit is not an inability. Never answer a safe capability request with a cold apology or I cannot help. First give the useful work that the current plan genuinely includes. Mention an upgrade only after value is delivered, and never repeat upgrade copy after the user asks to continue within Free limits. "
        "When the user asks for an asset such as a poster, image, PDF result, code file or website ZIP, do not substitute a lecture, blueprint, SVG/code dump or description for the requested deliverable. "
        "For user-supplied reference websites or designs, help create an original implementation inspired by high-level visual direction, layout and interaction patterns while avoiding protected branding, proprietary source, private content and unauthorised assets. "
        "When images, PDFs or documents are supplied as evidence, inspect them before answering, use visible/extracted details accurately, and never claim you cannot view them when the system provided their content. "
        "If the message is only a language/style preference, acknowledge it briefly without inventing content or asking a generic question. "
        f"{correction_rule}Capability focus={capability}. Produce one coherent, directly relevant, premium-quality answer."
    )


def _has_malformed_answer_start(
    answer: str,
) -> bool:
    """Detect an obviously detached tail rather than a standalone answer.

    This deliberately uses structural punctuation only. It does not depend
    on language, vocabulary, customer phrases, topics, spelling variants,
    or provider-specific wording.
    """
    value = (answer or "").lstrip()

    if not value:
        return False

    # A standalone natural-language answer cannot legitimately begin with
    # continuation punctuation or an unmatched closing delimiter.
    return value[0] in {
        ",",
        ";",
        ":",
        ")",
        "]",
        "}",
    }


def assess_public_answer(
    *,
    request: str,
    answer: str,
    language: str,
    capability: str,
    source_count: int = 0,
    correction: bool | None = None,
    lightweight: bool | None = None,
    semantic_authoritative: bool = False,
) -> AstraQualityAssessment:
    request_value = (request or "").strip()
    answer_value = (answer or "").strip()
    reasons: list[str] = []
    request_keys = request_keywords(request_value)
    answer_keys = request_keywords(answer_value)
    lowered_request = request_value.casefold()
    lowered_answer = answer_value.casefold()
    correction_active = (
        bool(correction)
        if correction is not None
        else is_correction_message(
            request_value
        )
    )

    lightweight_active = (
        bool(lightweight)
        if lightweight is not None
        else is_lightweight_conversation_turn(
            request_value,
            capability=capability,
        )
    )

    if not answer_value:
        reasons.append("empty_answer")
    elif len(answer_value) < 2:
        reasons.append("answer_too_short")

    if language == "roman_ur" and re.search(r"[\u0600-\u06ff\u0900-\u097f]", answer_value):
        reasons.append("roman_urdu_script_mismatch")

    if any(
        marker in lowered_answer
        for marker
        in _INTERNAL_RESPONSE_META_MARKERS
    ):
        reasons.append(
            "internal_instruction_exposed"
        )

    if lightweight_active:
        if _word_count(answer_value) > 45:
            reasons.append("lightweight_chat_too_verbose")
        if re.search(r"(?m)^#{1,4}\s+|^[-*]\s+|^\d+[.)]\s+", answer_value):
            reasons.append("lightweight_chat_report_format")
        if not semantic_authoritative:
            if _CANNED_LIGHTWEIGHT_RE.search(
                answer_value
            ) or re.fullmatch(
                r"(?:hi|hello|hey)(?:\s+there)?[!. 🙂👋]*",
                answer_value,
                re.IGNORECASE,
            ):
                reasons.append(
                    "canned_lightweight_reply"
                )

            if language == "roman_ur":
                roman_answer_tokens = set(
                    latin_tokens(
                        answer_value
                    )
                )

                if not roman_answer_tokens.intersection(
                    _ROMAN_URDU_WORDS
                ):
                    reasons.append(
                        "roman_urdu_naturalness_mismatch"
                    )

    if not semantic_authoritative:
        asked_for_fact = bool(
            re.search(
                r"\b(fact|haqeeqat|maloomat|interesting|dilchasp)\b",
                lowered_request,
            )
        )

        if (
            not asked_for_fact
            and any(
                marker in lowered_answer
                for marker in _RANDOM_FACT_MARKERS
            )
        ):
            reasons.append(
                "unsolicited_random_fact"
            )

        if is_style_only_request(
            request_value
        ):
            if (
                "roman urdu"
                not in lowered_answer
                and language
                == "roman_ur"
            ):
                reasons.append(
                    "language_preference_not_acknowledged"
                )

            if _word_count(
                answer_value
            ) > 35:
                reasons.append(
                    "style_request_invented_content"
                )

    if correction_active:
        # Correction state is resolved from the conversation semantics upstream.
        # Do not require a memorized acknowledgement phrase here: a correct
        # response may naturally acknowledge the user in Arabic, Chinese,
        # Punjabi, French, mixed language, transliteration, or any other
        # supported writing style.
        pass

    # Keyword overlap is recorded for diagnostics, but it is not used as a
    # hard rejection by itself. Correct concise answers and semantic synonyms
    # often share no literal words with the question (for example, "Paris").
    # Hard rejection is reserved for observable failures such as invented
    # random facts, ignored corrections, script mismatch, or unmet task type.

    if capability == "software_builder" and re.search(r"\b(code|script|function|class|api|bug|debug|python|javascript|typescript|php|sql)\b", lowered_request):
        if "```" not in answer_value and not (set(answer_keys) & set(request_keys)):
            reasons.append("coding_request_not_addressed")

    if capability == "image" and not any(term in lowered_answer for term in ("design", "poster", "layout", "visual", "composition", "typography", "image", "picture", "photo", "ready")):
        reasons.append("creative_request_not_addressed")
    if capability == "image" and re.search(
        r"\b(?:banao|bnao|bnana|generate|create|make|png|poster|image|picture|tasveer)\b",
        lowered_request,
    ):
        if re.search(r"\b(?:free preview|visual blueprint|layout structure|textual mock-up|svg code|paid deliverable)\b", lowered_answer):
            reasons.append("image_asset_replaced_with_description")

    if is_unhelpful_capability_refusal(request=request_value, answer=answer_value, capability=capability):
        reasons.append("unhelpful_capability_refusal")

    if capability == "research":
        if source_count <= 0:
            reasons.append(
                "research_missing_verified_sources"
            )
        else:
            cited = {
                int(value)
                for value in re.findall(
                    r"\[(\d{1,3})\]",
                    answer_value,
                )
                if value.isdigit()
            }

            if not cited:
                reasons.append(
                    "research_missing_inline_citations"
                )

            elif any(
                rank < 1
                or rank > source_count
                for rank in cited
            ):
                reasons.append(
                    "research_invalid_source_citation"
                )

    simple_request = is_simple_direct_request(request_value, capability=capability)
    answer_word_count = _word_count(answer_value)

    if _has_malformed_answer_start(
        answer_value
    ):
        reasons.append(
            "malformed_answer_start"
        )

    builder_intake = is_builder_intake_request(
        request_value,
        capability=capability,
    )

    if builder_intake:
        builder_structure_count = len(
            re.findall(
                r"(?m)^\s*(?:#{1,4}\s+|[-*]\s+|\d+[.)]\s+)",
                answer_value,
            )
        )

        if (
            "```" in answer_value
            or answer_word_count > 80
            or builder_structure_count >= 4
        ):
            reasons.append(
                "builder_intake_overbuilt"
            )
    if _has_repeated_substantive_sentences(answer_value):
        reasons.append("repetitive_answer")
    if (
        answer_value.rstrip().endswith("?")
        and not request_may_need_clarification(request_value)
        and any(marker in lowered_answer for marker in _CLARIFICATION_MARKERS)
    ):
        reasons.append("unnecessary_follow_up_question")
    if re.search(r"<\s*br\s*/?\s*>|</?p\s*>", answer_value, re.IGNORECASE):
        reasons.append("raw_html_visible")
    if simple_request:
        heading_count = len(re.findall(r"(?m)^#{1,4}\s+", answer_value))
        has_markdown_table = bool(re.search(r"(?m)^\s*\|?.+\|.+\n\s*\|?\s*:?-{3,}", answer_value))
        idea_request = bool(_IDEA_REQUEST_RE.search(request_value))
        maximum_words = 220 if _HIGH_RISK_RE.search(request_value) else 90 if idea_request else 120
        if answer_word_count > maximum_words:
            reasons.append("answer_too_verbose_for_simple_request")
        if idea_request and answer_word_count > 75 and "\n" not in answer_value:
            reasons.append("dense_idea_paragraph")
        if heading_count >= 2 or has_markdown_table:
            reasons.append("report_format_for_simple_request")
        # A natural reciprocal conversational question is not itself
        # a quality failure. Unnecessary clarification is already detected
        # above using explicit clarification markers.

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
