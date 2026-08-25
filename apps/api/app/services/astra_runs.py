from __future__ import annotations

import hmac
import json
import secrets
import time
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

RUN_TTL_SECONDS = 30 * 60


class AstraRunStateError(RuntimeError):
    pass


def utc_iso() -> str:
    return datetime.now(UTC).isoformat()


@lru_cache(maxsize=1)
def _redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)


def _key(run_id: str) -> str:
    return f"astra:run:{run_id}"


def _default_state(
    *,
    run_id: str,
    tenant_id: str,
    user_id: str,
    plan_code: str,
    mode: str,
    conversation_id: str | None = None,
    client_turn_id: str | None = None,
    stream_token: str,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "plan_code": plan_code,
        "mode": mode,
        "conversation_id": conversation_id,
        "client_turn_id": client_turn_id,
        "stream_token": stream_token,
        "status": "running",
        "cancel_requested": False,
        "events": [],
        "partial_text": "",
        "created_at": utc_iso(),
        "updated_at": utc_iso(),
    }


def _load(run_id: str) -> dict[str, Any] | None:
    try:
        raw = _redis().get(_key(run_id))
    except RedisError as exc:
        raise AstraRunStateError("Astra run-state service is unavailable") from exc
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _save(state: dict[str, Any]) -> None:
    state["updated_at"] = utc_iso()
    try:
        _redis().setex(
            _key(str(state["run_id"])),
            RUN_TTL_SECONDS,
            json.dumps(state, separators=(",", ":")),
        )
    except RedisError as exc:
        raise AstraRunStateError("Astra run-state service is unavailable") from exc


def _stream_token_matches(state: dict[str, Any], stream_token: str | None) -> bool:
    expected = str(state.get("stream_token") or "")
    if not expected:
        # Compatibility for legacy/test states created before stream tokens.
        return True
    supplied = str(stream_token or "")
    return bool(supplied and hmac.compare_digest(expected, supplied))


def begin_run(
    *,
    run_id: str,
    tenant_id: str,
    user_id: str,
    plan_code: str,
    mode: str,
    conversation_id: str | None = None,
    client_turn_id: str | None = None,
) -> dict[str, Any]:
    stream_token = secrets.token_urlsafe(24)
    state = _default_state(
        run_id=run_id,
        tenant_id=tenant_id,
        user_id=user_id,
        plan_code=plan_code,
        mode=mode,
        conversation_id=conversation_id,
        client_turn_id=client_turn_id,
        stream_token=stream_token,
    )
    state["updated_at"] = utc_iso()
    try:
        created = _redis().set(
            _key(run_id),
            json.dumps(state, separators=(",", ":")),
            ex=RUN_TTL_SECONDS,
            nx=True,
        )
    except RedisError as exc:
        raise AstraRunStateError("Astra run-state service is unavailable") from exc
    if not created:
        raise AstraRunStateError("Astra run id is already active or retained")
    emit_run_event(
        run_id,
        code="request_received",
        label="Understanding your request",
        category="system",
    )
    return state


def emit_run_event(
    run_id: str | None,
    *,
    code: str,
    label: str,
    category: str = "system",
    detail: str | None = None,
) -> None:
    if not run_id:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        events = list(state.get("events") or [])
        if any(str(item.get("code")) == code for item in events if isinstance(item, dict)):
            return
        event = {"code": code, "label": label, "category": category, "at": utc_iso()}
        if detail:
            event["detail"] = detail[:240]
        events.append(event)
        state["events"] = events[-24:]
        _save(state)
    except AstraRunStateError:
        return


def set_run_partial_text(
    run_id: str | None,
    text: str,
    *,
    stream_token: str | None = None,
) -> None:
    if not run_id:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        if stream_token is not None and not _stream_token_matches(state, stream_token):
            return
        state["partial_text"] = text[:200_000]
        _save(state)
    except AstraRunStateError:
        return


def append_run_partial_text(
    run_id: str | None,
    delta: str,
    *,
    stream_token: str | None = None,
) -> None:
    if not run_id or not delta:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        if not _stream_token_matches(state, stream_token):
            return
        current = str(state.get("partial_text") or "")
        if len(current) >= 200_000:
            return
        state["partial_text"] = (current + delta)[:200_000]
        _save(state)
    except AstraRunStateError:
        return


class RunTextPublisher:
    def __init__(
        self,
        run_id: str | None,
        *,
        prefix: str = "",
        stream_token: str | None = None,
    ) -> None:
        self.run_id = run_id
        self.stream_token = stream_token
        self.pending = prefix
        self.full_text = prefix
        self.last_flush = 0.0

    def __call__(self, delta: str) -> None:
        if not delta:
            return
        self.pending += delta
        self.full_text += delta
        now = time.monotonic()
        if len(self.pending) >= 96 or now - self.last_flush >= 0.12:
            self.flush()

    def flush(self) -> None:
        if self.pending:
            append_run_partial_text(
                self.run_id,
                self.pending,
                stream_token=self.stream_token,
            )
            self.pending = ""
        self.last_flush = time.monotonic()


def read_run(*, run_id: str, tenant_id: str, user_id: str) -> dict[str, Any] | None:
    state = _load(run_id)
    if state is None:
        return None
    if state.get("tenant_id") != tenant_id or state.get("user_id") != user_id:
        return None
    return state


def request_cancel(*, run_id: str, tenant_id: str, user_id: str) -> dict[str, Any] | None:
    state = read_run(run_id=run_id, tenant_id=tenant_id, user_id=user_id)
    if state is None:
        return None
    state["cancel_requested"] = True
    state["status"] = "cancel_requested"
    events = list(state.get("events") or [])
    events.append({"code": "cancel_requested", "label": "Stopping generation", "category": "system", "at": utc_iso()})
    state["events"] = events[-24:]
    _save(state)
    return state


def is_cancel_requested(run_id: str | None) -> bool:
    if not run_id:
        return False
    try:
        state = _load(run_id)
    except AstraRunStateError:
        return False
    return bool(state and state.get("cancel_requested"))


def finish_run(
    run_id: str | None,
    *,
    status: str,
    detail: str | None = None,
    stream_token: str | None = None,
) -> None:
    if not run_id:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        if stream_token is not None and not _stream_token_matches(state, stream_token):
            return
        state["status"] = status
        if detail:
            state["detail"] = detail[:500]
        _save(state)
    except AstraRunStateError:
        return
