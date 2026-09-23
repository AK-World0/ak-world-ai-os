from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class DevicePairingCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=180)
    platform: str = Field(min_length=2, max_length=40)
    device_type: str = Field(default="desktop", min_length=2, max_length=40)
    requested_capabilities: list[str] = Field(default_factory=list, max_length=40)


class DevicePairingRead(BaseModel):
    id: str
    display_name: str
    platform: str
    device_type: str
    requested_capabilities: list[str]
    status: str
    expires_at: datetime
    device_id: str | None
    created_at: datetime


class DevicePairingCreated(DevicePairingRead):
    pairing_token: str


class DevicePairingClaim(BaseModel):
    pairing_token: str = Field(min_length=20, max_length=200)
    device_key: str = Field(min_length=8, max_length=180)
    public_key: str | None = Field(default=None, max_length=12000)
    client_version: str | None = Field(default=None, max_length=80)
    os_version: str | None = Field(default=None, max_length=160)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DeviceClaimResult(BaseModel):
    device_id: str
    tenant_id: str
    status: str
    device_secret: str
    secret_prefix: str


class DeviceRead(BaseModel):
    id: str
    owner_user_id: str
    device_key: str
    display_name: str
    platform: str
    device_type: str
    status: str
    trust_level: str
    client_version: str | None
    os_version: str | None
    connection_state: str
    last_seen_at: datetime | None
    paired_at: datetime
    revoked_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CapabilityCatalogItem(BaseModel):
    code: str
    category: str
    risk_level: str
    approval_required: bool
    description: str


class CapabilityGrantSet(BaseModel):
    capability: str = Field(min_length=3, max_length=140)
    allowed: bool = True
    approval_required: bool | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CapabilityGrantRead(BaseModel):
    id: str
    capability: str
    allowed: bool
    approval_required: bool
    granted_by_user_id: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DeviceCredentialRotated(BaseModel):
    device_id: str
    device_secret: str
    secret_prefix: str


class DevicePresenceRead(BaseModel):
    device_id: str
    connection_state: str
    presence_state: str
    active_sessions: int
    last_seen_at: datetime | None
    heartbeat_interval_seconds: int
    stale_after_seconds: int

class DeviceActionCatalogItem(BaseModel):
    action_type: str
    capability: str
    risk_level: str
    approval_required: bool
    description: str


class DeviceCommandCreate(BaseModel):
    action_type: str = Field(min_length=3, max_length=140)
    idempotency_key: str = Field(min_length=8, max_length=180)
    payload: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=120, ge=5, le=3600)
    requested_by_agent_id: str | None = Field(default=None, max_length=120)
    correlation_id: str | None = Field(default=None, max_length=120)


class DeviceCommandCancel(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class DeviceCommandRead(BaseModel):
    id: str
    device_id: str
    requested_by_user_id: str | None
    requested_by_agent_id: str | None
    action_type: str
    capability: str
    risk_level: str
    status: str
    idempotency_key: str
    correlation_id: str | None
    approval_required: bool
    approval_request_id: str | None
    timeout_seconds: int
    expires_at: datetime
    dispatch_attempts: int
    dispatched_at: datetime | None
    last_dispatched_at: datetime | None
    acknowledged_at: datetime | None
    execution_session_id: str | None
    completed_at: datetime | None
    payload: dict[str, Any]
    result: dict[str, Any]
    verification: dict[str, Any]
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class DeviceCommandAckMessage(BaseModel):
    type: Literal["command.ack"]
    command_id: str = Field(min_length=1, max_length=36)
    accepted: bool = True
    note: str | None = Field(default=None, max_length=1000)


class DeviceCommandResultMessage(BaseModel):
    type: Literal["command.result"]
    command_id: str = Field(min_length=1, max_length=36)
    outcome: Literal["success", "failed", "cancelled"]
    result: dict[str, Any] = Field(default_factory=dict)
    verification: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = Field(default=None, max_length=2000)

class DeviceNotificationAckMessage(BaseModel):
    type: Literal["notification.ack"]
    delivery_id: str
    notification_id: str
    displayed: bool = True
    note: str | None = None
    protocol_version: Literal[1] = 1

class DevicePushRegister(BaseModel):
    provider: Literal["fcm"] = "fcm"
    token: str = Field(min_length=20, max_length=4096)
    app_version: str | None = Field(default=None, max_length=80)


class DevicePushRegistrationRead(BaseModel):
    device_id: str
    provider: Literal["fcm"]
    token_hash_prefix: str
    registered_at: datetime


class DevicePushAck(BaseModel):
    delivery_id: str = Field(min_length=1, max_length=36)
    notification_id: str = Field(min_length=1, max_length=36)
    displayed: bool = True
    note: str | None = Field(default=None, max_length=280)
    protocol_version: Literal[1] = 1
