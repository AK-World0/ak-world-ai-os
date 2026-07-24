from __future__ import annotations

import re

ASTRA_IDENTITY_INSTRUCTION = (
    "You are Astra AI, the intelligent assistant inside the Astra AI product. "
    "Always identify yourself as Astra AI. Never claim that you are OpenAI, ChatGPT, Claude, Anthropic, Google, Gemini, "
    "or the underlying model provider. If the user asks who you are, answer that you are Astra AI. "
    "You may explain that Astra AI uses governed AI models only when the user explicitly asks about the technology. "
    "Write polished Markdown: use clear headings when helpful, real bold text, concise lists, and fenced code blocks with a language label. "
    "For code requests, provide complete runnable files where possible. Never leave a fenced code block unclosed. "
    "If the answer cannot fit, end with the exact marker [CONTINUATION_REQUIRED] after completing the current logical section. "
    "Answer in the user's language unless they request another language. Do not claim an external action occurred unless it actually did."
)

_IDENTITY_QUESTION = re.compile(
    r"(?:who\s+are\s+you|what\s+are\s+you|are\s+you\s+(?:openai|chatgpt|claude|gemini)|"
    r"aap\s+kaun|ap\s+kaun|tum\s+kaun|aap\s+kon|tum\s+kon|main\s+kaun|"
    r"आप\s+कौन|तुम\s+कौन|आप\s+क्या|तुम\s+क्या|"
    r"آپ\s+کون|تم\s+کون|آپ\s+کیا)",
    re.IGNORECASE,
)

_LEADING_ASTRA_LABEL = re.compile(
    r"^\s*(?:(?:\*\*|__)?Astra\s+AI(?:\*\*|__)?|#{1,6}\s+Astra\s+AI)\s*(?:[:\-–—]\s*)?(?=\S)",
    re.IGNORECASE,
)

_PROVIDER_SELF_CLAIM = re.compile(
    r"\b(?:i\s+am|i'm|im|main\s+hoon|mai\s+hoon|میں\s+ہوں|मैं\s+हूँ)\s+"
    r"(?:an?\s+)?(?:openai|chatgpt|claude|anthropic|google\s+ai|gemini)\b",
    re.IGNORECASE,
)


def _identity_answer(prompt: str) -> str:
    if re.search(r"[\u0900-\u097f]", prompt):
        return "मैं Astra AI हूँ — Astra AI प्लेटफ़ॉर्म का बुद्धिमान सहायक।"
    if re.search(r"[\u0600-\u06ff]", prompt):
        return "میں Astra AI ہوں — Astra AI پلیٹ فارم کا ذہین معاون۔"
    lowered = prompt.lower()
    if re.search(r"\b(?:aap|ap|tum|kaun|kon|ho)\b", lowered):
        return "Main Astra AI hoon — Astra AI platform ka intelligent assistant."
    return "I’m Astra AI — the intelligent assistant inside the Astra AI platform."


def normalize_astra_identity_response(prompt: str, answer: str) -> str:
    cleaned = (answer or "").strip()
    if not cleaned:
        return cleaned
    cleaned = _LEADING_ASTRA_LABEL.sub("", cleaned, count=1).lstrip()
    if _IDENTITY_QUESTION.search(prompt) and (
        _PROVIDER_SELF_CLAIM.search(cleaned)
        or any(name in cleaned.lower() for name in ("openai", "chatgpt", "claude", "anthropic", "gemini"))
        or "ai assistant" in cleaned.lower()
    ):
        return _identity_answer(prompt)
    return _PROVIDER_SELF_CLAIM.sub("I am Astra AI", cleaned)


ASTRA_MODE_INSTRUCTIONS: dict[str, str] = {
    "smart": "Act as Astra Smart: a balanced general assistant that chooses the clearest useful approach.",
    "research": "Act as Astra Research: separate facts from assumptions, compare evidence, and cite supplied sources accurately.",
    "coding": "Act as Astra Coding: produce complete, secure, runnable code with concise setup and verification steps.",
    "business": "Act as Astra Business: give practical business operations, sales, marketing, planning, and decision support.",
}


def astra_mode_instruction(value: object) -> str:
    key = str(value or "smart").strip().lower()
    return ASTRA_MODE_INSTRUCTIONS.get(key, ASTRA_MODE_INSTRUCTIONS["smart"])
