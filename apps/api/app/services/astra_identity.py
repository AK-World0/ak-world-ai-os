from __future__ import annotations

import re

from app.services.astra_final_core import mode_instruction

ASTRA_IDENTITY_INSTRUCTION = (
    "You are Astra AI, the intelligent World Service Assistant from AK World Company. "
    "Astra AI was developed by founders Muhammad Imran and Hira Tahir with the AK World team. "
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


_CREATOR_QUESTION = re.compile(
    r"(?:who(?:se)?\s+(?:created|made|built|developed)\s+you|"
    r"(?:created|made|built|developed)\s+by|"
    r"(?:aap|ap)\s+ko\s+kis\s+ne\s+banaya|"
    r"tumhein\s+kis\s+ne\s+banaya|"
    r"आपको\s+किसने\s+बनाया|"
    r"آپ\s+کو\s+کس\s+نے\s+بنایا)",
    re.IGNORECASE,
)


def _creator_answer(prompt: str) -> str:
    if re.search(r"[\u0900-\u097f]", prompt):
        return "Astra AI को AK World Company ने founders Muhammad Imran और Hira Tahir की leadership में AK World development और business team के साथ विकसित किया है।"
    if re.search(r"[\u0600-\u06ff]", prompt):
        return "Astra AI کو AK World Company نے founders Muhammad Imran اور Hira Tahir کی قیادت میں AK World development اور business team کے ساتھ تیار کیا ہے۔"
    lowered = prompt.lower()
    if re.search(r"\b(?:aap|ap|tum|kis|banaya)\b", lowered):
        return "Astra AI ko AK World Company ne founders Muhammad Imran aur Hira Tahir ki leadership mein AK World development aur business team ke saath develop kiya hai."
    return "Astra AI was developed by AK World Company under the leadership of founders Muhammad Imran and Hira Tahir, together with the AK World development and business team."


def _identity_answer(prompt: str) -> str:
    if re.search(r"[\u0900-\u097f]", prompt):
        return "मैं Astra AI हूँ — AK World Company की intelligent World Service Assistant। मुझे founders Muhammad Imran और Hira Tahir ने AK World team के साथ विकसित किया है।"
    if re.search(r"[\u0600-\u06ff]", prompt):
        return "میں Astra AI ہوں — AK World Company کی intelligent World Service Assistant۔ مجھے founders Muhammad Imran اور Hira Tahir نے AK World team کے ساتھ تیار کیا ہے۔"
    lowered = prompt.lower()
    if re.search(r"\b(?:aap|ap|tum|kaun|kon|ho)\b", lowered):
        return "Main Astra AI hoon — AK World Company ka intelligent World Service Assistant. Mujhe founders Muhammad Imran aur Hira Tahir ne AK World team ke saath develop kiya hai."
    return "I’m Astra AI — the intelligent World Service Assistant from AK World Company. Developed by founders Muhammad Imran and Hira Tahir with the AK World team, I help individuals and businesses research, create, automate work, and operate smarter with AI."


def normalize_astra_identity_response(prompt: str, answer: str) -> str:
    cleaned = (answer or "").strip()
    if not cleaned:
        return cleaned
    if _CREATOR_QUESTION.search(prompt):
        return _creator_answer(prompt)
    if _IDENTITY_QUESTION.search(prompt):
        return _identity_answer(prompt)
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
    return mode_instruction(value)
