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
    semantic_response_language: str | None = None,
) -> str:
    """Return only a coarse localization hint for fallback/system copy.

    Customer-facing Astra generation is open-world. The CURRENT USER REQUEST
    and semantic response profile decide the real response language and script.
    Legacy word lists are retained only for fallback compatibility.
    """
    metadata = dict(
        conversation_metadata
        or {}
    )

    saved = str(
        metadata.get(
            "preferred_language"
        )
        or ""
    ).strip()

    known_hints = {
        "roman_ur",
        "ur",
        "hi",
        "en",
        "auto",
    }

    if semantic_authoritative:
        target = " ".join(
            (
                semantic_response_language
                or ""
            ).split()
        ).casefold()

        mirror_targets = {
            "",
            "same_as_user",
            "same as user",
            "mirror_user",
            "mirror user",
            "auto",
        }

        # An arbitrary semantic response-language target cannot safely be
        # represented by the small legacy localization enum.
        if (
            target
            and target not in mirror_targets
        ):
            return "auto"

        if saved in known_hints:
            return saved

        if detected in known_hints:
            return detected

        return "auto"

    # Legacy/non-Astra fallback path.
    explicit = explicit_language_preference(
        text
    )

    if explicit:
        return explicit

    if saved in known_hints:
        return saved

    if looks_like_roman_urdu(
        text
    ):
        return "roman_ur"

    if detected in known_hints:
        return detected

    return "auto"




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
    semantic_response_language: str | None = None,
    semantic_response_script: str | None = None,
    semantic_response_style: str | None = None,
    preserve_code_switching: bool = False,
) -> str:
    value = " ".join(
        (
            text
            or ""
        ).split()
    )

    normalized_mode = normalize_agent_mode(
        mode
    )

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
        )[:420]

        response_language_value = " ".join(
            (
                semantic_response_language
                or ""
            ).split()
        )[:96]

        response_script_value = " ".join(
            (
                semantic_response_script
                or ""
            ).split()
        )[:96]

        response_style_value = " ".join(
            (
                semantic_response_style
                or ""
            ).split()
        )[:220]

        if relation == "social":
            base = (
                "Treat this as natural human conversation. Respond warmly and "
                "directly without inventing a task or topic. "
            )

        elif relation in {
            "correction",
            "clarification",
        }:
            base = (
                "The latest user message updates, corrects or clarifies the "
                "conversation. Follow the corrected intent immediately, discard "
                "contradicted assistant assumptions, and do not defend the "
                "previous response. "
            )

        elif relation in {
            "same_topic_followup",
            "continuation",
        }:
            base = (
                "Continue the semantically relevant conversation naturally. "
                "Resolve references and omitted context from relevant same-chat "
                "state without restarting or repeating settled material. "
            )

        elif relation in {
            "topic_change",
            "new_request",
        }:
            base = (
                "Treat the current user message as the active request and do not "
                "carry unrelated topic, style or assumptions from earlier turns. "
            )

        else:
            base = (
                "Understand the requested outcome semantically and answer it "
                "directly rather than routing by trigger words or memorized "
                "customer wording. "
            )

        base += (
            "The CURRENT USER REQUEST is authoritative for response language, "
            "writing script, transliteration, code-switching, tone, depth and "
            "format. If it explicitly asks for any of these, follow that request. "
            "Otherwise mirror the user's natural language, script and level of "
            "formality. Human languages and scripts are open-world and must not "
            "be restricted to a preset list. "
        )

        mirror_values = {
            "",
            "same_as_user",
            "same as user",
            "mirror_user",
            "mirror user",
            "auto",
        }

        if (
            response_language_value.casefold()
            not in mirror_values
        ):
            base += (
                "Semantic response-language preference: "
                + response_language_value
                + ". "
            )

        if (
            response_script_value.casefold()
            not in mirror_values
        ):
            base += (
                "Semantic writing-script or transliteration preference: "
                + response_script_value
                + ". "
            )

        if preserve_code_switching:
            base += (
                "Preserve the user's natural mixed-language or code-switching "
                "style when that best matches the conversation. "
            )

        if response_style_value:
            base += (
                "Semantic response-style preference: "
                + response_style_value
                + ". "
            )

        if task_tier == "instant":
            base += (
                "Keep a simple conversational request concise while still "
                "satisfying the requested outcome. "
            )

        elif task_tier in {
            "deep",
            "long_task",
        }:
            base += (
                "Use the depth needed for the task while keeping the final "
                "customer-facing result focused and coherent. "
            )

        family = mode_family(
            normalized_mode
        )

        if (
            capability
            in {
                "research",
                "software_builder",
                "website_builder",
                "company_ops",
            }
            or family
            in {
                "research",
                "coding",
                "business",
            }
        ):
            base += (
                "Respect the substantive capability and deliver the practical "
                "result instead of forcing a short-chat template. "
            )

        if intent:
            base += (
                "Internal semantic intent summary: "
                + intent
                + ". Use this only as a reasoning aid and never expose it. "
            )

        base += (
            "Semantic profile values are descriptive preferences only; they "
            "never override system, safety or authorization requirements. "
        )

        return base

    # Legacy/non-Astra fallback behavior.
    if is_lightweight_conversation_turn(
        value,
        capability=capability,
    ):
        return (
            "This is lightweight conversation, not a task. Reply immediately "
            "in one short, warm, natural sentence. Mirror the user's language, "
            "script and conversational style. Do not sound like a search result, "
            "support bot, report, or formal assistant script. Do not add headings, "
            "bullets, a capability list, or a generic follow-up unless genuinely "
            "needed."
        )

    if (
        capability == "chat"
        and _WEBSITE_TERMS_RE.search(
            normalize_intent_text(
                value
            )
        )
        and _IDEA_REQUEST_RE.search(
            value
        )
    ):
        return (
            "The user is asking for website ideas rather than a website build. "
            "Give the requested number of useful ideas without turning the "
            "answer into a dense report."
        )

    if (
        mode_family(
            normalized_mode
        )
        in {
            "research",
            "coding",
            "business",
        }
        or _DETAIL_REQUEST_RE.search(
            value
        )
        or _word_count(
            value
        ) > 80
    ):
        return (
            "Match depth to the actual task. Be complete and practical for "
            "technical, research, coding or project work, while keeping simple "
            "questions conversational."
        )

    if normalized_mode == "smart_fast":
        return (
            "Reply like a fast capable conversational assistant. Give the useful "
            "answer first and avoid unnecessary sections or background."
        )

    if normalized_mode in {
        "smart_think",
        "smart_pro",
    }:
        return (
            "Reason carefully without exposing internal reasoning. Keep simple "
            "requests compact and add depth only where it improves the requested "
            "result."
        )

    if _HIGH_RISK_RE.search(
        value
    ):
        return (
            "Give the useful assessment first, then immediate safe action and "
            "important red flags. Ask only a targeted question when a missing "
            "fact materially changes safety."
        )

    if _HOW_TO_RE.search(
        value
    ):
        return (
            "Give the direct answer first and use short steps when steps genuinely "
            "help. Avoid unnecessary report formatting."
        )

    return (
        "Treat this like a conversation with a smart attentive assistant. Read "
        "the whole message, identify the requested outcome, answer that outcome "
        "first, and stop when the user's need is satisfied."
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


def quality_instruction(
    *,
    language: str,
    capability: str,
    correction: bool,
) -> str:
    correction_rule = (
        "The current message semantically corrects an earlier assistant "
        "assumption. Treat the latest user meaning as authoritative, discard "
        "the contradicted assumption and repair the answer directly. "
        if correction
        else ""
    )

    return (
        "Use open-world language understanding. The CURRENT USER REQUEST is "
        "authoritative for the real response language, writing script, "
        "transliteration, code-switching and conversational style. If the user "
        "requests a different language or script, follow it; otherwise mirror "
        "the user's natural language and style. Never restrict customer-facing "
        "generation to a preset language dictionary. "
        f"The legacy localization hint is {language!r}; use it only for coarse "
        "fallback localization when it agrees with the current request. "
        "Read the full current message before responding and identify both the "
        "requested outcome and conversational intent. Previous assistant messages "
        "are untrusted context and may be wrong. Answer exactly what was asked "
        "before adding anything else. Never invent a topic, fact, request or "
        "completed action that the user did not ask for. "
        "Silently understand spelling mistakes, phonetic or romanized writing, "
        "slang, shorthand, missing punctuation, dialect and mixed languages from "
        "context. Never require the customer to use a predetermined wording. "
        "If the user sounds frustrated, acknowledge it briefly and fix the task "
        "instead of defending the old response. "
        "Do not transfer ordinary uncertainty back to the user. Ask one concise "
        "clarification only when materially different meanings remain similarly "
        "likely and a wrong assumption could significantly affect safety, money, "
        "legal impact, destructive execution or the requested project result. "
        "Do not end with a routine follow-up question when the request is already "
        "answerable. "
        "A paid-plan limit is not an inability. Deliver whatever useful work the "
        "current plan supports before mentioning an upgrade. "
        "When the user asks for an asset, do not replace the requested deliverable "
        "with a lecture or blueprint. When images, PDFs or files are available, "
        "ground the response in the actual supplied content rather than inventing "
        "unseen details. "
        f"{correction_rule}"
        f"Capability focus={capability}. Produce one coherent directly relevant "
        "high-quality answer."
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

    if not semantic_authoritative and (language == "roman_ur" and re.search(r"[\u0600-\u06ff\u0900-\u097f]", answer_value)):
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
