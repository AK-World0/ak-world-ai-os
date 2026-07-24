from __future__ import annotations

import json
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


def _default_state(*, run_id: str, tenant_id: str, user_id: str, plan_code: str, mode: str) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "tenant_id": tenant_id,
        "user_id": user_id,
        "plan_code": plan_code,
        "mode": mode,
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
        _redis().setex(_key(str(state["run_id"])), RUN_TTL_SECONDS, json.dumps(state, separators=(",", ":")))
    except RedisError as exc:
        raise AstraRunStateError("Astra run-state service is unavailable") from exc


def begin_run(*, run_id: str, tenant_id: str, user_id: str, plan_code: str, mode: str) -> dict[str, Any]:
    state = _default_state(run_id=run_id, tenant_id=tenant_id, user_id=user_id, plan_code=plan_code, mode=mode)
    _save(state)
    emit_run_event(run_id, code="request_received", label="Understanding your request", category="system")
    return state


def emit_run_event(run_id: str | None, *, code: str, label: str, category: str = "system", detail: str | None = None) -> None:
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
        # Progress reporting must never break the core AI response path.
        return



def set_run_partial_text(run_id: str | None, text: str) -> None:
    if not run_id:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        state["partial_text"] = text[:200_000]
        _save(state)
    except AstraRunStateError:
        return


def append_run_partial_text(run_id: str | None, delta: str) -> None:
    if not run_id or not delta:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        current = str(state.get("partial_text") or "")
        if len(current) >= 200_000:
            return
        state["partial_text"] = (current + delta)[:200_000]
        _save(state)
    except AstraRunStateError:
        return


class RunTextPublisher:
    def __init__(self, run_id: str | None, *, prefix: str = "") -> None:
        self.run_id = run_id
        self.pending = prefix
        # Flush the first visible provider chunk immediately, then batch tiny
        # deltas briefly so the UI feels live without hammering Redis.
        self.last_flush = 0.0

    def __call__(self, delta: str) -> None:
        if not delta:
            return
        self.pending += delta
        now = time.monotonic()
        if len(self.pending) >= 96 or now - self.last_flush >= 0.12:
            self.flush()

    def flush(self) -> None:
        if self.pending:
            append_run_partial_text(self.run_id, self.pending)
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


def finish_run(run_id: str | None, *, status: str, detail: str | None = None) -> None:
    if not run_id:
        return
    try:
        state = _load(run_id)
        if state is None:
            return
        state["status"] = status
        if detail:
            state["detail"] = detail[:500]
        _save(state)
    except AstraRunStateError:
        return
