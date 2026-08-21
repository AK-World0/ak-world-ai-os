from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.research_intelligence import _conversation_history


class _ScalarRows:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return list(self._rows)


class _FakeSession:
    def __init__(self, rows):
        self._rows = list(rows)
        self._conversation = SimpleNamespace(conversation_metadata={})

    def scalar(self, _statement):
        return self._conversation

    def scalars(self, _statement):
        return _ScalarRows(list(reversed(self._rows)))


def _row(message_id: str, role: str, content: str, minute: int):
    return SimpleNamespace(
        id=message_id,
        role=role,
        content=content,
        created_at=(
            datetime(2026, 8, 21, tzinfo=timezone.utc)
            + timedelta(minutes=minute)
        ),
        message_metadata={},
    )


def _rows():
    return [
        _row("u1", "user", "OLDER USER TOPIC THAT MUST NOT LEAK", 1),
        _row("a1", "assistant", "OLDER ASSISTANT TOPIC THAT MUST NOT LEAK", 2),
        _row("u2", "user", "RECENT USER REFERENT SOURCE", 3),
        _row("a2", "assistant", "RECENT ASSISTANT REFERENT SOURCE", 4),
    ]


def test_high_confidence_new_request_keeps_only_recent_reference_pair() -> None:
    history = _conversation_history(
        _FakeSession(_rows()),
        tenant_id="tenant",
        conversation_id="conversation",
        query="opaque-current-turn",
        semantic_relation="new_request",
        semantic_confidence=0.98,
    )
    assert "RECENT USER REFERENT SOURCE" in history
    assert "RECENT ASSISTANT REFERENT SOURCE" in history
    assert "OLDER USER TOPIC THAT MUST NOT LEAK" not in history
    assert "OLDER ASSISTANT TOPIC THAT MUST NOT LEAK" not in history
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history


def test_high_confidence_topic_change_keeps_only_recent_reference_pair() -> None:
    history = _conversation_history(
        _FakeSession(_rows()),
        tenant_id="tenant",
        conversation_id="conversation",
        query="opaque-current-turn",
        semantic_relation="topic_change",
        semantic_confidence=0.91,
    )
    assert "RECENT USER REFERENT SOURCE" in history
    assert "RECENT ASSISTANT REFERENT SOURCE" in history
    assert "OLDER USER TOPIC THAT MUST NOT LEAK" not in history
    assert "RECENT SAME-CHAT REFERENCE BUFFER" in history


def test_low_confidence_detach_cannot_erase_recent_context() -> None:
    history = _conversation_history(
        _FakeSession(_rows()),
        tenant_id="tenant",
        conversation_id="conversation",
        query="opaque-current-turn",
        semantic_relation="new_request",
        semantic_confidence=0.20,
    )
    assert "OLDER USER TOPIC THAT MUST NOT LEAK" in history
    assert "RECENT USER REFERENT SOURCE" in history
    assert "RECENT ASSISTANT REFERENT SOURCE" in history
    assert "RECENT SAME-CHAT REFERENCE BUFFER" not in history


def test_same_topic_followup_keeps_normal_recent_window() -> None:
    history = _conversation_history(
        _FakeSession(_rows()),
        tenant_id="tenant",
        conversation_id="conversation",
        query="opaque-current-turn",
        semantic_relation="same_topic_followup",
        semantic_confidence=0.99,
    )
    assert "OLDER USER TOPIC THAT MUST NOT LEAK" in history
    assert "RECENT USER REFERENT SOURCE" in history
    assert "RECENT ASSISTANT REFERENT SOURCE" in history
    assert "RECENT SAME-CHAT REFERENCE BUFFER" not in history
