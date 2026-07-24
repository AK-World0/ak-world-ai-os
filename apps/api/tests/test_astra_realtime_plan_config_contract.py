from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_realtime_allowed_plan_codes_parse_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "ASTRA_REALTIME_ALLOWED_PLAN_CODES",
        "astra_free, astra_pro,astra_max",
    )

    settings = Settings(_env_file=None)

    assert settings.astra_realtime_allowed_plan_codes == [
        "astra_free",
        "astra_pro",
        "astra_max",
    ]


def test_realtime_allowed_plan_codes_reject_unsupported_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ASTRA_REALTIME_ENABLED", "true")
    monkeypatch.setenv("OPENAI_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "validation-only-key")
    monkeypatch.setenv("OPENAI_MODEL", "validation-only-model")
    monkeypatch.setenv("OPENAI_FREE_MODEL", "validation-only-free-model")
    monkeypatch.setenv(
        "ASTRA_REALTIME_ALLOWED_PLAN_CODES",
        "astra_free,unsupported_plan",
    )

    with pytest.raises(
        ValidationError,
        match="ASTRA_REALTIME_ALLOWED_PLAN_CODES contains unsupported plan codes",
    ):
        Settings(_env_file=None)
