from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.astra import AstraUserMemory

_SENSITIVE_PATTERNS = [
    re.compile(r"\b(?:password|passcode|pin|otp|api[ _-]?key|client[ _-]?secret|private[ _-]?key)\b", re.I),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
]

_MEMORY_HINTS = re.compile(
    r"\b(?:remember|from now on|going forward|my project|working on|continue|preference|prefer|"
    r"mera project|meri preference|yaad rakh|ainda|aglay din|kal wala|"
    r"मेरा प्रोजेक्ट|याद रखना|आगे से|कल वाला|"
    r"میرا پروجیکٹ|یاد رکھ|آئندہ|کل والا)\b",
    re.I,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"\w{3,}", value.lower(), flags=re.UNICODE) if not token.isdigit()}


def _category(value: str) -> str:
    lowered = value.lower()
    if any(token in lowered for token in ("prefer", "preference", "from now on", "ainda", "आगे से", "آئندہ")):
        return "preference"
    if any(token in lowered for token in ("project", "website", "portfolio", "campaign", "प्रोजेक्ट", "پروجیکٹ")):
        return "project"
    if any(token in lowered for token in ("decision", "decided", "final", "approved", "फाइनल", "فیصلہ")):
        return "decision"
    return "conversation_context"


def is_safe_memory_candidate(value: str) -> bool:
    text = value.strip()
    if len(text) < 24:
        return False
    if any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS):
        return False
    return bool(_MEMORY_HINTS.search(text) or len(text) >= 80)


def remember_user_message(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    message_id: str,
    content: str,
    max_items: int = 200,
) -> AstraUserMemory | None:
    normalized = " ".join(content.strip().split())
    if not is_safe_memory_candidate(normalized):
        return None
    memory_key = hashlib.sha256(normalized.lower().encode("utf-8")).hexdigest()
    existing = db.scalar(
        select(AstraUserMemory).where(
            AstraUserMemory.tenant_id == tenant_id,
            AstraUserMemory.user_id == user_id,
            AstraUserMemory.memory_key == memory_key,
        )
    )
    if existing is not None:
        existing.updated_at = utc_now()
        existing.source_conversation_id = conversation_id
        existing.source_message_id = message_id
        existing.is_active = True
        return existing

    item = AstraUserMemory(
        tenant_id=tenant_id,
        user_id=user_id,
        memory_key=memory_key,
        category=_category(normalized),
        memory_text=normalized[:1800],
        source_conversation_id=conversation_id,
        source_message_id=message_id,
        confidence=80 if _MEMORY_HINTS.search(normalized) else 60,
        is_active=True,
    )
    db.add(item)
    db.flush()

    ids = list(
        db.scalars(
            select(AstraUserMemory.id)
            .where(
                AstraUserMemory.tenant_id == tenant_id,
                AstraUserMemory.user_id == user_id,
                AstraUserMemory.is_active.is_(True),
            )
            .order_by(AstraUserMemory.updated_at.desc())
            .offset(max_items)
        ).all()
    )
    if ids:
        db.execute(delete(AstraUserMemory).where(AstraUserMemory.id.in_(ids)))
    return item



_MEMORY_RELEVANCE_STOPWORDS = {
    "aap", "ap", "aik", "ek", "ik",
    "hai", "hain", "hy", "hay",
    "main", "mein", "me", "mera", "meri", "mere",
    "mujhe", "muje", "meje", "mje",
    "ham", "hum", "hamara", "hamari",
    "kar", "karo", "karna", "kr", "kro",
    "banao", "banana", "banvani", "banwani",
    "chahiye", "chahta", "chahti",
    "please", "plz",
    "the", "a", "an", "i", "me", "my",
    "want", "need", "would", "like",
    "make", "create", "build", "do",
    "this", "that", "it", "is", "are",
    "to", "for", "of", "and", "or",
    "ka", "ki", "ke", "ko", "se", "pe", "par",
    "ye", "yeh", "wo", "woh",
    "yar", "yaar",
}

# Broad domain words alone are not sufficient evidence for importing
# unrelated cross-chat details. Same-chat history and project memory
# remain available through their dedicated context channels.
_MEMORY_BROAD_TOPIC_TOKENS = {
    "website",
    "business",
    "company",
    "project",
    "service",
    "services",
    "sales",
    "software",
    "application",
    "app",
}


def _memory_relevance_tokens(value: str) -> set[str]:
    return {
        token
        for token in _tokens(value)
        if len(token) >= 3
        and token not in _MEMORY_RELEVANCE_STOPWORDS
    }


def relevant_memory_text(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    query: str,
    limit: int = 6,
    max_chars: int = 1800,
) -> str:
    items = list(
        db.scalars(
            select(AstraUserMemory)
            .where(
                AstraUserMemory.tenant_id == tenant_id,
                AstraUserMemory.user_id == user_id,
                AstraUserMemory.is_active.is_(True),
            )
            .order_by(AstraUserMemory.updated_at.desc())
            .limit(120)
        ).all()
    )
    query_tokens = _memory_relevance_tokens(query)
    if not query_tokens:
        return ""

    ranked: list[tuple[float, AstraUserMemory]] = []
    now = utc_now()
    for item in items:
        memory_tokens = _memory_relevance_tokens(
            item.memory_text
        )
        overlap_tokens = query_tokens & memory_tokens
        overlap = len(overlap_tokens)

        # Recency/category importance may rank genuinely relevant memories,
        # but can never create relevance. Common filler words and one broad
        # topic label alone are insufficient to import cross-chat context.
        if overlap <= 0:
            continue

        if (
            overlap == 1
            and overlap_tokens.issubset(
                _MEMORY_BROAD_TOPIC_TOKENS
            )
        ):
            continue

        coverage = (
            overlap
            / max(1, len(query_tokens))
        )

        if (
            len(query_tokens) >= 3
            and coverage < 0.30
        ):
            continue

        age_days = max(
            0.0,
            (
                now - item.updated_at
            ).total_seconds() / 86400,
        )

        recency = max(
            0.0,
            1.0
            - min(age_days, 30.0) / 30.0,
        )

        hint_bonus = (
            1.25
            if item.category
            in {
                "project",
                "preference",
                "decision",
            }
            else 0.0
        )

        score = (
            overlap * 3.0
            + coverage * 2.0
            + recency
            + hint_bonus
        )
        if score > 0.4:
            ranked.append((score, item))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    lines: list[str] = []
    for _score, item in ranked[:limit]:
        candidate = f"- [{item.category}] {item.memory_text}"
        if sum(len(line) + 1 for line in lines) + len(candidate) > max_chars:
            break
        lines.append(candidate)
    return "\n".join(lines)
