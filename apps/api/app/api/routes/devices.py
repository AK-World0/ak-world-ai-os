from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import DeviceCapabilityGrant, DeviceCredential, DevicePairingSession, ExecutiveDevice
from app.schemas.devices import (
    CapabilityCatalogItem,
    CapabilityGrantRead,
    CapabilityGrantSet,
    DeviceClaimResult,
    DeviceCredentialRotated,
    DevicePairingClaim,
    DevicePairingCreate,
    DevicePairingCreated,
    DevicePairingRead,
    DeviceRead,
)
from app.services.audit import record_audit_event
from app.services.device_security import (
    DEVICE_CAPABILITIES,
    hash_secret,
    new_device_secret,
    new_pairing_token,
    secret_prefix,
)


PAIRING_TTL_MINUTES = 10


def _as_utc(value: datetime) -> datetime:
    """Normalize DB datetimes for SQLite/PostgreSQL-safe UTC comparison."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


router = APIRouter(prefix="/workspaces/{workspace}/devices", tags=["devices"])
public_router = APIRouter(prefix="/device-pairing", tags=["device-pairing"])


def _device_read(item: ExecutiveDevice) -> DeviceRead:
    return DeviceRead(
        id=item.id,
        owner_user_id=item.owner_user_id,
        device_key=item.device_key,
        display_name=item.display_name,
        platform=item.platform,
        device_type=item.device_type,
        status=item.status,
        trust_level=item.trust_level,
        client_version=item.client_version,
        os_version=item.os_version,
        connection_state=item.connection_state,
        last_seen_at=item.last_seen_at,
        paired_at=item.paired_at,
        revoked_at=item.revoked_at,
        metadata=item.device_metadata,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _pairing_read(item: DevicePairingSession) -> DevicePairingRead:
    return DevicePairingRead(
        id=item.id,
        display_name=item.requested_name,
        platform=item.requested_platform,
        device_type=item.requested_device_type,
        requested_capabilities=list(item.requested_capabilities or []),
        status=item.status,
        expires_at=item.expires_at,
        device_id=item.device_id,
        created_at=item.created_at,
    )


def _grant_read(item: DeviceCapabilityGrant) -> CapabilityGrantRead:
    return CapabilityGrantRead(
        id=item.id,
        capability=item.capability,
        allowed=item.allowed,
        approval_required=item.approval_required,
        granted_by_user_id=item.granted_by_user_id,
        metadata=item.grant_metadata,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _get_device(db: DbSession, tenant_id: str, device_id: str) -> ExecutiveDevice:
    item = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.id == device_id,
            ExecutiveDevice.tenant_id == tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return item


def _validate_capabilities(values: list[str]) -> list[str]:
    cleaned = sorted(set(values))
    unknown = [code for code in cleaned if code not in DEVICE_CAPABILITIES]
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"message": "Unknown device capabilities", "capabilities": unknown},
        )
    return cleaned


@router.get("/capabilities/catalog", response_model=list[CapabilityCatalogItem])
def capability_catalog(
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.view"))],
) -> list[CapabilityCatalogItem]:
    _ = access
    return [
        CapabilityCatalogItem(
            code=item.code,
            category=item.category,
            risk_level=item.risk_level,
            approval_required=item.approval_required,
            description=item.description,
        )
        for item in DEVICE_CAPABILITIES.values()
    ]


@router.get("", response_model=list[DeviceRead])
def list_devices(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.view"))],
) -> list[DeviceRead]:
    items = db.scalars(
        select(ExecutiveDevice)
        .where(ExecutiveDevice.tenant_id == access.membership.tenant_id)
        .order_by(ExecutiveDevice.created_at.desc())
    ).all()
    return [_device_read(item) for item in items]


@router.get("/pairings", response_model=list[DevicePairingRead])
def list_pairings(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.view"))],
) -> list[DevicePairingRead]:
    items = db.scalars(
        select(DevicePairingSession)
        .where(DevicePairingSession.tenant_id == access.membership.tenant_id)
        .order_by(DevicePairingSession.created_at.desc())
    ).all()
    return [_pairing_read(item) for item in items]


@router.post("/pairings", response_model=DevicePairingCreated, status_code=status.HTTP_201_CREATED)
def create_pairing(
    payload: DevicePairingCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.pair"))],
) -> DevicePairingCreated:
    capabilities = _validate_capabilities(payload.requested_capabilities)
    raw_token = new_pairing_token()
    now = datetime.now(UTC)
    item = DevicePairingSession(
        tenant_id=access.membership.tenant_id,
        requested_by_user_id=access.user.id,
        token_hash=hash_secret(raw_token),
        requested_name=payload.display_name.strip(),
        requested_platform=payload.platform.strip().lower(),
        requested_device_type=payload.device_type.strip().lower(),
        requested_capabilities=capabilities,
        status="pending",
        expires_at=now + timedelta(minutes=PAIRING_TTL_MINUTES),
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="device.pairing.created",
        resource_type="device_pairing",
        resource_id=item.id,
        metadata={
            "platform": item.requested_platform,
            "device_type": item.requested_device_type,
            "capability_count": len(capabilities),
            "expires_in_minutes": PAIRING_TTL_MINUTES,
        },
    )
    db.commit()
    db.refresh(item)
    base = _pairing_read(item)
    return DevicePairingCreated(**base.model_dump(), pairing_token=raw_token)


@public_router.post("/claim", response_model=DeviceClaimResult)
def claim_pairing(payload: DevicePairingClaim, db: DbSession) -> DeviceClaimResult:
    now = datetime.now(UTC)
    token_hash = hash_secret(payload.pairing_token)
    pairing = db.scalar(select(DevicePairingSession).where(DevicePairingSession.token_hash == token_hash))

    if pairing is None or pairing.status != "pending" or _as_utc(pairing.expires_at) <= now:
        if pairing is not None and pairing.status == "pending" and _as_utc(pairing.expires_at) <= now:
            pairing.status = "expired"
            db.commit()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pairing token invalid or expired")

    existing = db.scalar(
        select(ExecutiveDevice).where(
            ExecutiveDevice.tenant_id == pairing.tenant_id,
            ExecutiveDevice.device_key == payload.device_key,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Device key is already registered")

    device = ExecutiveDevice(
        tenant_id=pairing.tenant_id,
        owner_user_id=pairing.requested_by_user_id,
        device_key=payload.device_key.strip(),
        display_name=pairing.requested_name,
        platform=pairing.requested_platform,
        device_type=pairing.requested_device_type,
        status="trusted",
        trust_level="paired",
        public_key=payload.public_key,
        client_version=payload.client_version,
        os_version=payload.os_version,
        connection_state="offline",
        paired_at=now,
        device_metadata=dict(payload.metadata or {}),
    )
    db.add(device)
    db.flush()

    raw_secret = new_device_secret()
    credential = DeviceCredential(
        tenant_id=pairing.tenant_id,
        device_id=device.id,
        secret_hash=hash_secret(raw_secret),
        secret_prefix=secret_prefix(raw_secret),
        status="active",
    )
    db.add(credential)

    for capability in list(pairing.requested_capabilities or []):
        spec = DEVICE_CAPABILITIES[capability]
        db.add(
            DeviceCapabilityGrant(
                tenant_id=pairing.tenant_id,
                device_id=device.id,
                capability=capability,
                allowed=True,
                approval_required=spec.approval_required,
                granted_by_user_id=pairing.requested_by_user_id,
                grant_metadata={"source": "pairing"},
            )
        )

    pairing.status = "claimed"
    pairing.claimed_at = now
    pairing.device_id = device.id

    record_audit_event(
        db,
        tenant_id=pairing.tenant_id,
        actor_user_id=None,
        action="device.pairing.claimed",
        resource_type="device",
        resource_id=device.id,
        metadata={
            "pairing_id": pairing.id,
            "requested_by_user_id": pairing.requested_by_user_id,
            "platform": device.platform,
            "device_type": device.device_type,
            "capability_count": len(pairing.requested_capabilities or []),
        },
    )
    db.commit()

    return DeviceClaimResult(
        device_id=device.id,
        tenant_id=device.tenant_id,
        status=device.status,
        device_secret=raw_secret,
        secret_prefix=credential.secret_prefix,
    )


@router.get("/{device_id}/capabilities", response_model=list[CapabilityGrantRead])
def list_device_capabilities(
    device_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.view"))],
) -> list[CapabilityGrantRead]:
    device = _get_device(db, access.membership.tenant_id, device_id)
    items = db.scalars(
        select(DeviceCapabilityGrant)
        .where(
            DeviceCapabilityGrant.tenant_id == access.membership.tenant_id,
            DeviceCapabilityGrant.device_id == device.id,
        )
        .order_by(DeviceCapabilityGrant.capability)
    ).all()
    return [_grant_read(item) for item in items]


@router.put("/{device_id}/capabilities/{capability}", response_model=CapabilityGrantRead)
def set_device_capability(
    device_id: str,
    capability: str,
    payload: CapabilityGrantSet,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.capabilities.manage"))],
) -> CapabilityGrantRead:
    if payload.capability != capability:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Capability path/body mismatch")
    if capability not in DEVICE_CAPABILITIES:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown capability")

    device = _get_device(db, access.membership.tenant_id, device_id)
    if device.status == "revoked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Revoked device cannot receive capability changes")

    spec = DEVICE_CAPABILITIES[capability]
    item = db.scalar(
        select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.tenant_id == access.membership.tenant_id,
            DeviceCapabilityGrant.device_id == device.id,
            DeviceCapabilityGrant.capability == capability,
        )
    )
    if item is None:
        item = DeviceCapabilityGrant(
            tenant_id=access.membership.tenant_id,
            device_id=device.id,
            capability=capability,
            granted_by_user_id=access.user.id,
        )
        db.add(item)

    item.allowed = payload.allowed
    # A critical/default approval requirement cannot be weakened through this endpoint.
    item.approval_required = spec.approval_required or bool(payload.approval_required)
    item.granted_by_user_id = access.user.id
    item.grant_metadata = dict(payload.metadata or {})
    db.flush()

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="device.capability.updated",
        resource_type="device",
        resource_id=device.id,
        metadata={
            "capability": capability,
            "allowed": item.allowed,
            "approval_required": item.approval_required,
            "risk_level": spec.risk_level,
        },
    )
    db.commit()
    db.refresh(item)
    return _grant_read(item)


@router.post("/{device_id}/credentials/rotate", response_model=DeviceCredentialRotated)
def rotate_device_credential(
    device_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.manage"))],
) -> DeviceCredentialRotated:
    device = _get_device(db, access.membership.tenant_id, device_id)
    if device.status == "revoked":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Revoked device cannot rotate credentials")

    now = datetime.now(UTC)
    credentials = db.scalars(
        select(DeviceCredential).where(
            DeviceCredential.tenant_id == access.membership.tenant_id,
            DeviceCredential.device_id == device.id,
            DeviceCredential.status == "active",
        )
    ).all()
    for item in credentials:
        item.status = "revoked"
        item.revoked_at = now

    raw_secret = new_device_secret()
    new_credential = DeviceCredential(
        tenant_id=access.membership.tenant_id,
        device_id=device.id,
        secret_hash=hash_secret(raw_secret),
        secret_prefix=secret_prefix(raw_secret),
        status="active",
    )
    db.add(new_credential)
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="device.credential.rotated",
        resource_type="device",
        resource_id=device.id,
        metadata={"revoked_credentials": len(credentials), "new_prefix": new_credential.secret_prefix},
    )
    db.commit()
    return DeviceCredentialRotated(
        device_id=device.id,
        device_secret=raw_secret,
        secret_prefix=new_credential.secret_prefix,
    )


@router.post("/{device_id}/revoke", response_model=DeviceRead)
def revoke_device(
    device_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("devices.manage"))],
) -> DeviceRead:
    device = _get_device(db, access.membership.tenant_id, device_id)
    now = datetime.now(UTC)
    device.status = "revoked"
    device.connection_state = "offline"
    device.revoked_at = now

    credentials = db.scalars(
        select(DeviceCredential).where(
            DeviceCredential.tenant_id == access.membership.tenant_id,
            DeviceCredential.device_id == device.id,
            DeviceCredential.status == "active",
        )
    ).all()
    for item in credentials:
        item.status = "revoked"
        item.revoked_at = now

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="device.revoked",
        resource_type="device",
        resource_id=device.id,
        metadata={"revoked_credentials": len(credentials)},
    )
    db.commit()
    db.refresh(device)
    return _device_read(device)
