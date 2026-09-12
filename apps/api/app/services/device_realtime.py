from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any
from uuid import uuid4

from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import DeviceCredential, ExecutiveDevice
from app.services.audit import record_audit_event
from app.services.device_security import hash_secret

DEVICE_PRESENCE_STATES = {
    "idle",
    "listening",
    "thinking",
    "working",
    "speaking",
    "reminder",
    "alert",
}
_PRESENCE_PRIORITY = {
    "idle": 0,
    "listening": 1,
    "thinking": 2,
    "working": 3,
    "speaking": 4,
    "reminder": 5,
    "alert": 6,
}


class DeviceRealtimeAuthError(RuntimeError):
    pass


@dataclass(frozen=True)
class DeviceAuthContext:
    tenant_id: str
    device_id: str
    credential_id: str
    owner_user_id: str
    device_key: str


@dataclass(frozen=True)
class DevicePresenceSnapshot:
    device_id: str
    connection_state: str
    presence_state: str
    active_sessions: int
    last_seen_at: datetime | None


class DevicePresenceBroker:
    def __init__(
        self,
        redis_url: str,
        *,
        prefix: str,
        stale_seconds: int,
        client: Any | None = None,
    ) -> None:
        self.client = client or Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=3,
            health_check_interval=30,
        )
        self.prefix = prefix
        self.stale_seconds = stale_seconds

    def ping(self) -> bool:
        return bool(self.client.ping())

    def _sessions_key(self, tenant_id: str, device_id: str) -> str:
        return f"{self.prefix}:device-presence:{tenant_id}:{device_id}:sessions"

    def _states_key(self, tenant_id: str, device_id: str) -> str:
        return f"{self.prefix}:device-presence:{tenant_id}:{device_id}:states"

    def event_channel(self, tenant_id: str, device_id: str) -> str:
        return f"{self.prefix}:device-events:{tenant_id}:{device_id}"

    def _prune(self, tenant_id: str, device_id: str, now_epoch: float | None = None) -> None:
        now_value = now_epoch if now_epoch is not None else time.time()
        sessions_key = self._sessions_key(tenant_id, device_id)
        states_key = self._states_key(tenant_id, device_id)
        expired = self.client.zrangebyscore(sessions_key, "-inf", now_value)
        if not expired:
            return
        pipe = self.client.pipeline()
        pipe.zrem(sessions_key, *expired)
        pipe.hdel(states_key, *expired)
        pipe.execute()

    def touch_session(
        self,
        *,
        tenant_id: str,
        device_id: str,
        session_id: str,
        presence_state: str,
    ) -> DevicePresenceSnapshot:
        if presence_state not in DEVICE_PRESENCE_STATES:
            raise ValueError("Unsupported device presence state")
        now_epoch = time.time()
        expiry = now_epoch + self.stale_seconds
        sessions_key = self._sessions_key(tenant_id, device_id)
        states_key = self._states_key(tenant_id, device_id)
        payload = json.dumps(
            {"presence_state": presence_state, "last_seen_epoch": now_epoch},
            separators=(",", ":"),
        )
        pipe = self.client.pipeline()
        pipe.zadd(sessions_key, {session_id: expiry})
        pipe.hset(states_key, session_id, payload)
        pipe.expire(sessions_key, self.stale_seconds * 3)
        pipe.expire(states_key, self.stale_seconds * 3)
        pipe.execute()
        return self.snapshot(tenant_id=tenant_id, device_id=device_id)

    def remove_session(
        self,
        *,
        tenant_id: str,
        device_id: str,
        session_id: str,
    ) -> DevicePresenceSnapshot:
        sessions_key = self._sessions_key(tenant_id, device_id)
        states_key = self._states_key(tenant_id, device_id)
        pipe = self.client.pipeline()
        pipe.zrem(sessions_key, session_id)
        pipe.hdel(states_key, session_id)
        pipe.execute()
        return self.snapshot(tenant_id=tenant_id, device_id=device_id)

    def snapshot(self, *, tenant_id: str, device_id: str) -> DevicePresenceSnapshot:
        now_epoch = time.time()
        self._prune(tenant_id, device_id, now_epoch)
        sessions_key = self._sessions_key(tenant_id, device_id)
        states_key = self._states_key(tenant_id, device_id)
        session_ids = list(self.client.zrange(sessions_key, 0, -1))
        if not session_ids:
            return DevicePresenceSnapshot(
                device_id=device_id,
                connection_state="offline",
                presence_state="idle",
                active_sessions=0,
                last_seen_at=None,
            )

        raw_states = self.client.hmget(states_key, session_ids)
        aggregate_state = "idle"
        last_seen_epoch: float | None = None
        for raw in raw_states:
            if not raw:
                continue
            try:
                item = json.loads(raw)
            except (TypeError, json.JSONDecodeError):
                continue
            state = str(item.get("presence_state") or "idle")
            if (
                state in DEVICE_PRESENCE_STATES
                and _PRESENCE_PRIORITY[state] > _PRESENCE_PRIORITY[aggregate_state]
            ):
                aggregate_state = state
            try:
                seen_epoch = float(item.get("last_seen_epoch"))
            except (TypeError, ValueError):
                continue
            last_seen_epoch = max(last_seen_epoch or seen_epoch, seen_epoch)

        return DevicePresenceSnapshot(
            device_id=device_id,
            connection_state="online",
            presence_state=aggregate_state,
            active_sessions=len(session_ids),
            last_seen_at=datetime.fromtimestamp(last_seen_epoch, UTC) if last_seen_epoch else None,
        )

    def publish_event(
        self,
        *,
        tenant_id: str,
        device_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> int:
        event = {
            "event_id": str(uuid4()),
            "type": event_type,
            "tenant_id": tenant_id,
            "device_id": device_id,
            "created_at": datetime.now(UTC).isoformat(),
            "payload": payload or {},
        }
        return int(
            self.client.publish(
                self.event_channel(tenant_id, device_id),
                json.dumps(event, separators=(",", ":")),
            )
        )

    def open_pubsub(self) -> Any:
        return self.client.pubsub(ignore_subscribe_messages=True)


def normalize_presence_state(value: str | None) -> str:
    state = str(value or "idle").strip().lower()
    if state not in DEVICE_PRESENCE_STATES:
        raise ValueError("Unsupported device presence state")
    return state


def authenticate_device_secret(db: Session, raw_secret: str) -> DeviceAuthContext:
    secret = raw_secret.strip()
    if not secret.startswith("dvc_") or len(secret) < 24 or len(secret) > 200:
        raise DeviceRealtimeAuthError("Invalid device credential")

    credential = db.scalar(
        select(DeviceCredential).where(
            DeviceCredential.secret_hash == hash_secret(secret),
            DeviceCredential.status == "active",
        )
    )
    if credential is None:
        raise DeviceRealtimeAuthError("Invalid device credential")

    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == credential.device_id,
            ExecutiveDevice.tenant_id == credential.tenant_id,
        )
    )
    if (
        device is None
        or device.status != "trusted"
        or device.trust_level != "paired"
        or device.revoked_at is not None
    ):
        raise DeviceRealtimeAuthError("Device is not trusted")

    return DeviceAuthContext(
        tenant_id=device.tenant_id,
        device_id=device.id,
        credential_id=credential.id,
        owner_user_id=device.owner_user_id,
        device_key=device.device_key,
    )


def validate_device_auth_context(db: Session, context: DeviceAuthContext) -> None:
    credential = db.scalar(
        select(DeviceCredential).where(
            DeviceCredential.id == context.credential_id,
            DeviceCredential.tenant_id == context.tenant_id,
            DeviceCredential.device_id == context.device_id,
            DeviceCredential.status == "active",
        )
    )
    if credential is None:
        raise DeviceRealtimeAuthError("Device credential is no longer active")

    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == context.device_id,
            ExecutiveDevice.tenant_id == context.tenant_id,
        )
    )
    if (
        device is None
        or device.status != "trusted"
        or device.trust_level != "paired"
        or device.revoked_at is not None
    ):
        raise DeviceRealtimeAuthError("Device is no longer trusted")


def mark_device_online(
    db: Session,
    context: DeviceAuthContext,
    *,
    session_id: str,
    now: datetime | None = None,
) -> None:
    current = now or datetime.now(UTC)
    credential = db.scalar(
        select(DeviceCredential).where(
            DeviceCredential.id == context.credential_id,
            DeviceCredential.status == "active",
        )
    )
    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == context.device_id,
            ExecutiveDevice.tenant_id == context.tenant_id,
        )
    )
    if credential is None or device is None:
        raise DeviceRealtimeAuthError("Device authentication state is unavailable")

    was_online = device.connection_state == "online"
    credential.last_used_at = current
    device.last_seen_at = current
    device.connection_state = "online"
    if not was_online:
        record_audit_event(
            db,
            tenant_id=context.tenant_id,
            actor_user_id=None,
            action="device.realtime.connected",
            resource_type="device",
            resource_id=context.device_id,
            metadata={"session_id": session_id},
        )
    db.commit()


def mark_device_heartbeat(
    db: Session,
    context: DeviceAuthContext,
    *,
    now: datetime | None = None,
) -> None:
    current = now or datetime.now(UTC)
    credential = db.scalar(
        select(DeviceCredential).where(
            DeviceCredential.id == context.credential_id,
            DeviceCredential.status == "active",
        )
    )
    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == context.device_id,
            ExecutiveDevice.tenant_id == context.tenant_id,
        )
    )
    if credential is None or device is None:
        raise DeviceRealtimeAuthError("Device authentication state is unavailable")
    credential.last_used_at = current
    device.last_seen_at = current
    device.connection_state = "online"
    db.commit()


def mark_device_offline(
    db: Session,
    context: DeviceAuthContext,
    *,
    session_id: str,
    now: datetime | None = None,
) -> None:
    current = now or datetime.now(UTC)
    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == context.device_id,
            ExecutiveDevice.tenant_id == context.tenant_id,
        )
    )
    if device is None:
        return
    if device.connection_state != "offline":
        device.connection_state = "offline"
        device.last_seen_at = current
        record_audit_event(
            db,
            tenant_id=context.tenant_id,
            actor_user_id=None,
            action="device.realtime.disconnected",
            resource_type="device",
            resource_id=context.device_id,
            metadata={"session_id": session_id},
        )
        db.commit()


@lru_cache
def get_device_presence_broker() -> DevicePresenceBroker:
    settings: Settings = get_settings()
    return DevicePresenceBroker(
        settings.redis_url,
        prefix=settings.queue_prefix,
        stale_seconds=settings.device_realtime_stale_seconds,
    )
