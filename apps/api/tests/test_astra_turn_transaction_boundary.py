from __future__ import annotations

import inspect as pyinspect
from pathlib import Path

from sqlalchemy import Integer, String, create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.services.research_intelligence import execute_workspace_turn


REPO = Path(__file__).resolve().parents[3]


def test_workspace_turn_commits_user_message_before_provider_generation() -> None:
    source = pyinspect.getsource(execute_workspace_turn)

    creation = source.index("user_message = AIWorkspaceMessage(")
    add = source.index("db.add(user_message)", creation)
    flush = source.index("db.flush()", add)
    commit = source.index("db.commit()", flush)
    refresh = source.index("db.refresh(user_message)", commit)
    generation = source.index(
        "execution, model, provider = execute_safe_text_analysis(",
        refresh,
    )

    assert creation < add < flush < commit < refresh < generation


def test_committed_customer_row_survives_later_session_rollback() -> None:
    class Base(DeclarativeBase):
        pass

    class Message(Base):
        __tablename__ = "messages"
        id: Mapped[int] = mapped_column(Integer, primary_key=True)
        content: Mapped[str] = mapped_column(String(200))

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        message = Message(content="durable customer turn")
        db.add(message)
        db.flush()
        db.commit()
        db.refresh(message)

        assert inspect(message).persistent is True
        message_id = message.id

        speculative = Message(content="provider-local speculative state")
        db.add(speculative)
        db.flush()
        db.rollback()

        assert inspect(message).persistent is True
        db.refresh(message)
        assert message.id == message_id
        assert message.content == "durable customer turn"

        persisted = db.get(Message, message_id)
        assert persisted is not None
        assert persisted.content == "durable customer turn"


def test_regression_contract_matches_real_http_500_root_cause() -> None:
    source = (
        REPO / "apps/api/app/services/research_intelligence.py"
    ).read_text(encoding="utf-8")

    creation = source.index("user_message = AIWorkspaceMessage(")
    generation = source.index(
        "execution, model, provider = execute_safe_text_analysis(",
        creation,
    )
    pre_provider = source[creation:generation]

    assert "db.add(user_message)" in pre_provider
    assert "db.flush()" in pre_provider
    assert "db.commit()" in pre_provider
    assert "db.refresh(user_message)" in pre_provider
