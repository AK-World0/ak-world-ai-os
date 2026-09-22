from __future__ import annotations

import asyncio
import json
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import ExecutiveDevice
from app.schemas.devices import (
    DeviceCommandAckMessage,
    DeviceCommandResultMessage,
    DeviceNotificationAckMessage,
    DevicePresenceRead,
)
from app.services.device_commands import (
    acknowledge_device_command,
    dispatch_pending_device_commands,
    expire_active_device_commands,
    record_device_command_result,
)
from app.services.notification_device_delivery import (
    acknowledge_notification_delivery,
    dispatch_pending_notification_deliveries,
)
from app.services.device_realtime import (
    DevicePresenceBroker,
    DeviceRealtimeAuthError,
    authenticate_device_secret,
    get_device_presence_broker,
    mark_device_heartbeat,
    mark_device_offline,
    mark_device_online,
    normalize_presence_state,
    validate_device_auth_context,
)

router = APIRouter(tags=["device-realtime"])


def _device_secret(websocket: WebSocket) -> str:
    direct = str(websocket.headers.get("x-ak-device-secret") or "").strip()
    if direct:
        return direct
    authorization = str(websocket.headers.get("authorization") or "").strip()
    if authorization.lower().startswith("device "):
        return authorization[7:].strip()
    return ""


async def _send_json(websocket: WebSocket, lock: asyncio.Lock, payload: dict[str, object]) -> None:
    async with lock:
        await websocket.send_json(payload)


async def _forward_device_events(
    websocket: WebSocket,
    *,
    broker: DevicePresenceBroker,
    tenant_id: str,
    device_id: str,
    send_lock: asyncio.Lock,
    ready_event: asyncio.Event,
) -> None:
    pubsub = broker.open_pubsub()
    channel = broker.event_channel(tenant_id, device_id)
    try:
        await asyncio.to_thread(pubsub.subscribe, channel)
        ready_event.set()
        while True:
            message = await asyncio.to_thread(
                pubsub.get_message,
                ignore_subscribe_messages=True,
                timeout=1.0,
            )
            if not message or message.get("type") != "message":
                await asyncio.sleep(0)
                continue
            raw = message.get("data")
            try:
                payload = json.loads(raw) if isinstance(raw, str) else {}
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                await _send_json(websocket, send_lock, payload)
    finally:
        with suppress(Exception):
            await asyncio.to_thread(pubsub.unsubscribe, channel)
        with suppress(Exception):
            await asyncio.to_thread(pubsub.close)


@router.websocket("/device-realtime/connect")
async def device_realtime_connect(websocket: WebSocket) -> None:
    settings = get_settings()
    if not settings.device_realtime_enabled:
        await websocket.close(code=1013, reason="Device realtime is disabled")
        return

    secret = _device_secret(websocket)
    if not secret:
        await websocket.close(code=4401, reason="Device credential required")
        return

    try:
        with SessionLocal() as db:
            auth = authenticate_device_secret(db, secret)
    except DeviceRealtimeAuthError:
        await websocket.close(code=4401, reason="Invalid device credential")
        return

    broker = get_device_presence_broker()
    try:
        redis_ok = await asyncio.to_thread(broker.ping)
    except Exception:
        redis_ok = False
    if not redis_ok:
        await websocket.close(code=1013, reason="Realtime presence service unavailable")
        return

    session_id = str(uuid4())
    send_lock = asyncio.Lock()
    presence_state = "idle"

    try:
        snapshot = await asyncio.to_thread(
            broker.touch_session,
            tenant_id=auth.tenant_id,
            device_id=auth.device_id,
            session_id=session_id,
            presence_state=presence_state,
        )
        with SessionLocal() as db:
            mark_device_online(db, auth, session_id=session_id)
    except Exception:
        with suppress(Exception):
            await asyncio.to_thread(
                broker.remove_session,
                tenant_id=auth.tenant_id,
                device_id=auth.device_id,
                session_id=session_id,
            )
        await websocket.close(code=1013, reason="Could not establish device presence")
        return

    await websocket.accept()
    forward_ready = asyncio.Event()
    forward_task = asyncio.create_task(
        _forward_device_events(
            websocket,
            broker=broker,
            tenant_id=auth.tenant_id,
            device_id=auth.device_id,
            send_lock=send_lock,
            ready_event=forward_ready,
        )
    )
    try:
        await asyncio.wait_for(forward_ready.wait(), timeout=2)
    except TimeoutError:
        forward_task.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await forward_task
        await websocket.close(code=1013, reason="Could not subscribe device event channel")
        return

    last_db_touch = monotonic()

    await _send_json(
        websocket,
        send_lock,
        {
            "type": "presence.ready",
            "session_id": session_id,
            "device_id": auth.device_id,
            "tenant_id": auth.tenant_id,
            "connection_state": snapshot.connection_state,
            "presence_state": snapshot.presence_state,
            "active_sessions": snapshot.active_sessions,
            "heartbeat_interval_seconds": settings.device_realtime_heartbeat_seconds,
            "stale_after_seconds": settings.device_realtime_stale_seconds,
            "server_time": datetime.now(UTC).isoformat(),
        },
    )

    with SessionLocal() as db:
        dispatch_pending_device_commands(
            db,
            tenant_id=auth.tenant_id,
            device_id=auth.device_id,
            broker=broker,
        )
        dispatch_pending_notification_deliveries(
            db,
            tenant_id=auth.tenant_id,
            device_id=auth.device_id,
            broker=broker,
        )
        db.commit()

    try:
        while True:
            try:
                raw = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=settings.device_realtime_stale_seconds,
                )
            except TimeoutError:
                await websocket.close(code=4408, reason="Heartbeat timeout")
                break

            if len(raw.encode("utf-8")) > settings.device_realtime_max_message_bytes:
                await websocket.close(code=4413, reason="Realtime message too large")
                break

            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await _send_json(
                    websocket,
                    send_lock,
                    {"type": "error", "code": "invalid_json", "message": "Message must be JSON"},
                )
                continue
            if not isinstance(message, dict):
                await _send_json(
                    websocket,
                    send_lock,
                    {"type": "error", "code": "invalid_message", "message": "Message must be an object"},
                )
                continue

            message_type = str(message.get("type") or "").strip().lower()
            if message_type not in {
                "heartbeat",
                "presence.update",
                "pong",
                "disconnect",
                "command.ack",
                "command.result",
                "notification.ack",
            }:
                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "error",
                        "code": "unsupported_message",
                        "message": "Unsupported device realtime message",
                    },
                )
                continue

            try:
                with SessionLocal() as db:
                    validate_device_auth_context(db, auth)
            except DeviceRealtimeAuthError:
                await websocket.close(code=4401, reason="Device credential revoked")
                break

            if message_type == "disconnect":
                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "presence.goodbye",
                        "session_id": session_id,
                        "device_id": auth.device_id,
                        "server_time": datetime.now(UTC).isoformat(),
                    },
                )
                with suppress(Exception):
                    await websocket.close(code=1000, reason="Device disconnected")
                break

            if message_type == "notification.ack":
                try:
                    notification_message = DeviceNotificationAckMessage.model_validate(message)
                    with SessionLocal() as db:
                        delivery = acknowledge_notification_delivery(
                            db,
                            tenant_id=auth.tenant_id,
                            device_id=auth.device_id,
                            delivery_id=notification_message.delivery_id,
                            notification_id=notification_message.notification_id,
                            session_id=session_id,
                            displayed=notification_message.displayed,
                            note=notification_message.note,
                        )
                        db.commit()
                        delivery_status = delivery.status
                except ValidationError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_notification_ack",
                            "message": "Invalid notification acknowledgement payload",
                        },
                    )
                    continue
                except LookupError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "notification_delivery_not_found",
                            "message": "Notification delivery was not found for this device",
                        },
                    )
                    continue
                except ValueError as exc:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_notification_delivery_state",
                            "message": str(exc),
                        },
                    )
                    continue

                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "notification.state",
                        "delivery_id": notification_message.delivery_id,
                        "notification_id": notification_message.notification_id,
                        "status": delivery_status,
                        "server_time": datetime.now(UTC).isoformat(),
                    },
                )
                continue

            if message_type == "command.ack":
                try:
                    command_message = DeviceCommandAckMessage.model_validate(message)
                    with SessionLocal() as db:
                        command, execution_granted = acknowledge_device_command(
                            db,
                            tenant_id=auth.tenant_id,
                            device_id=auth.device_id,
                            command_id=command_message.command_id,
                            session_id=session_id,
                            accepted=command_message.accepted,
                            note=command_message.note,
                        )
                        db.commit()
                        command_status = command.status
                except ValidationError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_command_ack",
                            "message": "Invalid command acknowledgement payload",
                        },
                    )
                    continue
                except LookupError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "command_not_found",
                            "message": "Device command was not found for this device",
                        },
                    )
                    continue
                except ValueError as exc:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_command_state",
                            "message": str(exc),
                        },
                    )
                    continue

                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "command.state",
                        "command_id": command_message.command_id,
                        "status": command_status,
                        "execute": execution_granted,
                        "server_time": datetime.now(UTC).isoformat(),
                    },
                )
                continue

            if message_type == "command.result":
                try:
                    result_message = DeviceCommandResultMessage.model_validate(message)
                    with SessionLocal() as db:
                        command = record_device_command_result(
                            db,
                            tenant_id=auth.tenant_id,
                            device_id=auth.device_id,
                            command_id=result_message.command_id,
                            session_id=session_id,
                            outcome=result_message.outcome,
                            result=result_message.result,
                            verification=result_message.verification,
                            error_message=result_message.error_message,
                        )
                        db.commit()
                        command_status = command.status
                except ValidationError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_command_result",
                            "message": "Invalid command result payload",
                        },
                    )
                    continue
                except LookupError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "command_not_found",
                            "message": "Device command was not found for this device",
                        },
                    )
                    continue
                except ValueError as exc:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_command_state",
                            "message": str(exc),
                        },
                    )
                    continue

                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "command.state",
                        "command_id": result_message.command_id,
                        "status": command_status,
                        "server_time": datetime.now(UTC).isoformat(),
                    },
                )
                continue

            if message_type in {"heartbeat", "presence.update"}:
                try:
                    presence_state = normalize_presence_state(message.get("presence_state"))
                except ValueError:
                    await _send_json(
                        websocket,
                        send_lock,
                        {
                            "type": "error",
                            "code": "invalid_presence_state",
                            "message": "Unsupported presence state",
                        },
                    )
                    continue

            snapshot = await asyncio.to_thread(
                broker.touch_session,
                tenant_id=auth.tenant_id,
                device_id=auth.device_id,
                session_id=session_id,
                presence_state=presence_state,
            )

            with SessionLocal() as db:
                expired = expire_active_device_commands(
                    db,
                    tenant_id=auth.tenant_id,
                    device_id=auth.device_id,
                )
                dispatched = dispatch_pending_device_commands(
                    db,
                    tenant_id=auth.tenant_id,
                    device_id=auth.device_id,
                    broker=broker,
                )
                notification_changes = dispatch_pending_notification_deliveries(
                    db,
                    tenant_id=auth.tenant_id,
                    device_id=auth.device_id,
                    broker=broker,
                )
                if expired or dispatched or notification_changes:
                    db.commit()

            if monotonic() - last_db_touch >= min(60, settings.device_realtime_stale_seconds // 2):
                with SessionLocal() as db:
                    mark_device_heartbeat(db, auth)
                last_db_touch = monotonic()

            await _send_json(
                websocket,
                send_lock,
                {
                    "type": "heartbeat.ack",
                    "session_id": session_id,
                    "connection_state": snapshot.connection_state,
                    "presence_state": snapshot.presence_state,
                    "active_sessions": snapshot.active_sessions,
                    "server_time": datetime.now(UTC).isoformat(),
                },
            )
    except WebSocketDisconnect:
        pass
    finally:
        forward_task.cancel()

        # Cleanup presence before awaiting the background task so cancellation
        # cannot leave a graceful disconnect stuck online in Redis.
        try:
            snapshot = broker.remove_session(
                tenant_id=auth.tenant_id,
                device_id=auth.device_id,
                session_id=session_id,
            )
        except Exception:
            snapshot = None

        if snapshot is not None and snapshot.active_sessions == 0:
            with suppress(Exception):
                with SessionLocal() as db:
                    mark_device_offline(db, auth, session_id=session_id)

        with suppress(asyncio.CancelledError, Exception):
            await forward_task


@router.get(
    "/workspaces/{workspace}/devices/{device_id}/presence",
    response_model=DevicePresenceRead,
)
def read_device_presence(
    device_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.view"))],
) -> DevicePresenceRead:
    device = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == device_id,
            ExecutiveDevice.tenant_id == access.membership.tenant_id,
        )
    )
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

    broker = get_device_presence_broker()
    try:
        snapshot = broker.snapshot(
            tenant_id=access.membership.tenant_id,
            device_id=device.id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Realtime presence service unavailable",
        ) from exc

    changed = False
    if device.connection_state != snapshot.connection_state:
        device.connection_state = snapshot.connection_state
        changed = True
    if snapshot.last_seen_at is not None:
        device.last_seen_at = snapshot.last_seen_at
        changed = True
    if changed:
        db.commit()

    settings = get_settings()
    return DevicePresenceRead(
        device_id=device.id,
        connection_state=snapshot.connection_state,
        presence_state=snapshot.presence_state,
        active_sessions=snapshot.active_sessions,
        last_seen_at=snapshot.last_seen_at or device.last_seen_at,
        heartbeat_interval_seconds=settings.device_realtime_heartbeat_seconds,
        stale_after_seconds=settings.device_realtime_stale_seconds,
    )
