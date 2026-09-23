from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Header, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import DbSession
from app.models import DeviceCredential, ExecutiveDevice
from app.schemas.devices import DevicePushAck, DevicePushRegister, DevicePushRegistrationRead
from app.services.device_push import register_device_push_token
from app.services.device_security import hash_secret
from app.services.notification_device_delivery import acknowledge_notification_delivery

router = APIRouter(prefix="/device-push", tags=["device-push"])


def _authenticate_device(
    db: DbSession,
    *,
    device_secret: str | None,
) -> tuple[ExecutiveDevice, DeviceCredential]:
    secret = str(device_secret or "").strip()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device credential required",
        )

    credential = db.scalar(
        select(DeviceCredential).where(
            DeviceCredential.secret_hash == hash_secret(secret),
            DeviceCredential.status == "active",
        )
    )
    if credential is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device credential",
        )

    device = db.get(ExecutiveDevice, credential.device_id)
    if (
        device is None
        or device.tenant_id != credential.tenant_id
        or device.status != "trusted"
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device credential is not trusted",
        )

    credential.last_used_at = datetime.now(UTC)
    return device, credential


@router.post("/register", response_model=DevicePushRegistrationRead)
def register_push(
    payload: DevicePushRegister,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> DevicePushRegistrationRead:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    try:
        result = register_device_push_token(
            db,
            device=device,
            token=payload.token,
            app_version=payload.app_version,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    db.commit()
    return DevicePushRegistrationRead(**result)


@router.post("/ack")
def acknowledge_push(
    payload: DevicePushAck,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, object]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    try:
        delivery = acknowledge_notification_delivery(
            db,
            tenant_id=device.tenant_id,
            device_id=device.id,
            delivery_id=payload.delivery_id,
            notification_id=payload.notification_id,
            session_id="fcm-http",
            displayed=payload.displayed,
            note=payload.note,
            transport="fcm",
            external_delivery=True,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    return {
        "ok": True,
        "delivery_id": delivery.id,
        "status": delivery.status,
    }
