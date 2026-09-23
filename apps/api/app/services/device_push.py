from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.devices import ExecutiveDevice
from app.models.notifications import NotificationDelivery, OperatingNotification
from app.services.audit import record_audit_event
from app.services.device_realtime import get_device_presence_broker
from app.services.notifications import ensure_delivery

PUSH_METADATA_KEY = "push"
PUSH_PROVIDER = "fcm"
TOKEN_CONTEXT = b"ak-world-fcm-token-encryption-v1\x00"
MAX_FALLBACK_BATCH = 100


def utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _read_relay_secret(settings: Settings) -> bytes:
    path = Path(settings.fcm_relay_hmac_file)
    raw = path.read_bytes().strip()
    if len(raw) < 32 or len(raw) > 4096:
        raise RuntimeError("FCM relay HMAC secret file is invalid")
    return raw


def _token_key(settings: Settings) -> bytes:
    secret = _read_relay_secret(settings)
    return hashlib.sha256(TOKEN_CONTEXT + secret).digest()


def encrypt_push_token(token: str, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    nonce = os.urandom(12)
    ciphertext = AESGCM(_token_key(config)).encrypt(
        nonce,
        token.encode("utf-8"),
        b"ak-world-device-push-token",
    )
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_push_token(value: str, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    raw = base64.urlsafe_b64decode(value.encode("ascii"))
    if len(raw) <= 12:
        raise ValueError("Encrypted push token envelope is invalid")
    nonce, ciphertext = raw[:12], raw[12:]
    plain = AESGCM(_token_key(config)).decrypt(
        nonce,
        ciphertext,
        b"ak-world-device-push-token",
    )
    return plain.decode("utf-8")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def register_device_push_token(
    db: Session,
    *,
    device: ExecutiveDevice,
    token: str,
    app_version: str | None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    config = settings or get_settings()
    clean = token.strip()
    if len(clean) < 20 or len(clean) > 4096 or any(ch.isspace() for ch in clean):
        raise ValueError("Invalid FCM registration token")
    if device.platform.lower() != "android":
        raise ValueError("FCM registration is only supported for Android devices")
    if device.status != "trusted":
        raise ValueError("Device is not trusted")

    now = utc_now()
    digest = token_hash(clean)
    metadata = dict(device.device_metadata or {})
    metadata[PUSH_METADATA_KEY] = {
        "provider": PUSH_PROVIDER,
        "token_ciphertext": encrypt_push_token(clean, config),
        "token_hash": digest,
        "status": "active",
        "registered_at": now.isoformat(),
        "app_version": (app_version or "")[:80],
    }
    device.device_metadata = metadata

    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=None,
        action="device.push_token.registered",
        resource_type="device",
        resource_id=device.id,
        metadata={
            "provider": PUSH_PROVIDER,
            "token_hash_prefix": digest[:12],
            "platform": device.platform,
        },
    )
    return {
        "device_id": device.id,
        "provider": PUSH_PROVIDER,
        "token_hash_prefix": digest[:12],
        "registered_at": now,
    }


def active_device_push_token(
    device: ExecutiveDevice,
    *,
    settings: Settings | None = None,
) -> str | None:
    metadata = dict(device.device_metadata or {})
    push = metadata.get(PUSH_METADATA_KEY)
    if not isinstance(push, dict):
        return None
    if push.get("provider") != PUSH_PROVIDER or push.get("status") != "active":
        return None
    ciphertext = str(push.get("token_ciphertext") or "")
    if not ciphertext:
        return None
    try:
        return decrypt_push_token(ciphertext, settings)
    except Exception:
        return None


def _delivery_for_stage(
    db: Session,
    *,
    notification_id: str,
    device_id: str,
    stage: int,
) -> NotificationDelivery | None:
    rows = db.scalars(
        select(NotificationDelivery).where(
            NotificationDelivery.notification_id == notification_id,
            NotificationDelivery.device_id == device_id,
            NotificationDelivery.channel == "device",
        )
    ).all()
    for row in rows:
        meta = dict(row.delivery_metadata or {})
        try:
            row_stage = int(meta.get("stage", 0))
        except (TypeError, ValueError):
            row_stage = 0
        if row_stage == stage:
            return row
    return None


def ensure_android_push_fanout(
    db: Session,
    *,
    limit: int = MAX_FALLBACK_BATCH,
) -> int:
    changed = 0
    parents = db.scalars(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.channel == "device",
            NotificationDelivery.device_id.is_(None),
            NotificationDelivery.status.in_(("pending", "fanout")),
        )
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
    ).all()

    for parent in parents:
        notification = db.get(OperatingNotification, parent.notification_id)
        if notification is None or notification.status != "open":
            continue
        meta = dict(parent.delivery_metadata or {})
        try:
            stage = int(meta.get("stage", notification.escalation_stage or 0))
        except (TypeError, ValueError):
            stage = int(notification.escalation_stage or 0)

        devices = db.scalars(
            select(ExecutiveDevice).where(
                ExecutiveDevice.tenant_id == parent.tenant_id,
                ExecutiveDevice.owner_user_id == parent.recipient_user_id,
                ExecutiveDevice.status == "trusted",
                ExecutiveDevice.platform == "android",
            )
        ).all()
        for device in devices:
            if _delivery_for_stage(
                db,
                notification_id=notification.id,
                device_id=device.id,
                stage=stage,
            ) is not None:
                continue
            ensure_delivery(
                db,
                notification=notification,
                channel="device",
                stage=stage,
                status="pending",
                device_id=device.id,
                metadata={
                    "reason": "trusted_android_push_fanout",
                    "parent_delivery_id": parent.id,
                    "transport": "pending",
                    "external_delivery": False,
                },
            )
            changed += 1
    return changed


def _relay_payload(
    *,
    token: str,
    delivery: NotificationDelivery,
    notification: OperatingNotification,
) -> dict[str, Any]:
    meta = dict(delivery.delivery_metadata or {})
    stage = int(meta.get("stage", notification.escalation_stage or 0))
    data = {
        "type": "notification.deliver",
        "delivery_id": delivery.id,
        "notification_id": notification.id,
        "category": notification.category,
        "priority": notification.priority,
        "title": notification.title[:160],
        "message": notification.message[:1200],
        "escalation_stage": str(stage),
        "created_at": notification.created_at.isoformat(),
        "ack_required": "true",
        "protocol_version": "1",
    }
    return {
        "token": token,
        "data": data,
        "android_priority": "high" if notification.priority in {"P1", "P2"} else "normal",
    }


def send_fcm_delivery(
    db: Session,
    *,
    device: ExecutiveDevice,
    delivery: NotificationDelivery,
    notification: OperatingNotification,
    settings: Settings | None = None,
) -> bool:
    config = settings or get_settings()
    if not config.fcm_relay_enabled or not config.fcm_relay_url:
        return False

    token = active_device_push_token(device, settings=config)
    if not token:
        return False

    body = json.dumps(
        _relay_payload(token=token, delivery=delivery, notification=notification),
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    timestamp = str(int(time.time()))
    secret = _read_relay_secret(config)
    signature = hmac.new(
        secret,
        timestamp.encode("utf-8") + b"." + body,
        hashlib.sha256,
    ).hexdigest()

    try:
        response = httpx.post(
            config.fcm_relay_url.rstrip("/") + "/send",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-AK-Timestamp": timestamp,
                "X-AK-Signature": signature,
            },
            timeout=config.fcm_relay_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        delivery.error_message = f"FCM relay transport error: {type(exc).__name__}"
        return False

    if response.status_code != 200:
        delivery.error_message = f"FCM relay rejected request ({response.status_code})"
        return False

    try:
        payload = response.json()
    except ValueError:
        payload = {}

    now = utc_now()
    delivery.attempt_count = int(delivery.attempt_count or 0) + 1
    delivery.last_attempt_at = now
    delivery.error_message = None
    delivery.delivery_metadata = {
        **dict(delivery.delivery_metadata or {}),
        "transport": "fcm",
        "fcm_sent_at": now.isoformat(),
        "fcm_message_name": str(payload.get("message_name") or "")[:300],
        "external_delivery": True,
    }
    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=None,
        action="notification.delivery.dispatched",
        resource_type="notification",
        resource_id=notification.id,
        metadata={
            "delivery_id": delivery.id,
            "device_id": device.id,
            "attempt_count": delivery.attempt_count,
            "transport": "fcm",
            "external_delivery": True,
        },
    )
    return True


def process_pending_push_fallbacks(
    db: Session,
    *,
    settings: Settings | None = None,
    limit: int = MAX_FALLBACK_BATCH,
) -> int:
    config = settings or get_settings()
    if not config.fcm_relay_enabled:
        return 0

    changed = ensure_android_push_fanout(db, limit=limit)
    now = utc_now()
    fallback_before = now - timedelta(seconds=config.fcm_fallback_after_seconds)

    rows = db.scalars(
        select(NotificationDelivery)
        .where(
            NotificationDelivery.channel == "device",
            NotificationDelivery.status == "pending",
            NotificationDelivery.device_id.is_not(None),
        )
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
    ).all()

    broker = get_device_presence_broker()

    for delivery in rows:
        meta = dict(delivery.delivery_metadata or {})
        if meta.get("fcm_sent_at"):
            continue

        device = db.get(ExecutiveDevice, delivery.device_id)
        notification = db.get(OperatingNotification, delivery.notification_id)
        if (
            device is None
            or notification is None
            or device.status != "trusted"
            or device.platform.lower() != "android"
            or notification.status != "open"
        ):
            continue
        if active_device_push_token(device, settings=config) is None:
            continue

        online = False
        try:
            presence = broker.snapshot(
                tenant_id=device.tenant_id,
                device_id=device.id,
            )
            online = presence.connection_state == "online" and presence.active_sessions > 0
        except Exception:
            online = False

        if online:
            if delivery.last_attempt_at is None:
                continue
            if _as_utc(delivery.last_attempt_at) > fallback_before:
                continue

        if send_fcm_delivery(
            db,
            device=device,
            delivery=delivery,
            notification=notification,
            settings=config,
        ):
            changed += 1

    return changed
