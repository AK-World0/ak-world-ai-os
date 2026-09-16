from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


Priority = Literal["P1", "P2", "P3", "P4"]
NotificationStatus = Literal["open", "acknowledged", "resolved", "cancelled"]


class NotificationCreate(BaseModel):
    recipient_user_id: str | None = None
    category: str = Field(default="general", min_length=1, max_length=80)
    priority: Priority = "P3"
    title: str = Field(min_length=1, max_length=220)
    message: str = Field(default="", max_length=4000)
    source_type: str = Field(default="internal", min_length=1, max_length=80)
    source_id: str | None = Field(default=None, max_length=120)
    correlation_key: str | None = Field(default=None, max_length=180)
    dedupe_key: str | None = Field(default=None, max_length=180)
    metadata: dict[str, Any] = Field(default_factory=dict)


class NotificationTransition(BaseModel):
    action: Literal["read", "acknowledge", "resolve", "cancel", "reopen"]
    note: str | None = Field(default=None, max_length=500)


class NotificationRead(BaseModel):
    id: str
    tenant_id: str
    recipient_user_id: str
    escalation_rule_id: str | None
    category: str
    priority: Priority
    status: NotificationStatus
    title: str
    message: str
    source_type: str
    source_id: str | None
    correlation_key: str | None
    dedupe_key: str | None
    escalation_stage: int
    next_escalation_at: datetime | None
    read_at: datetime | None
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class NotificationSummary(BaseModel):
    open_count: int
    unread_count: int
    p1_open_count: int
    p2_open_count: int
    pending_device_deliveries: int


class EscalationRuleRead(BaseModel):
    id: str
    rule_key: str
    name: str
    priority: Priority
    enabled: bool
    stage_delays_seconds: list[int]
    channels: list[str]
    quiet_hours_start: str | None
    quiet_hours_end: str | None
    timezone: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class EscalationRuleUpdate(BaseModel):
    enabled: bool | None = None
    stage_delays_seconds: list[int] | None = None
    channels: list[Literal["in_app", "device"]] | None = None
    quiet_hours_start: str | None = Field(default=None, max_length=5)
    quiet_hours_end: str | None = Field(default=None, max_length=5)
    timezone: str | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] | None = None

    @field_validator("stage_delays_seconds")
    @classmethod
    def validate_stage_delays(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return value
        if len(value) > 8:
            raise ValueError("At most 8 escalation stages are allowed")
        if any(item < 60 or item > 604800 for item in value):
            raise ValueError("Escalation delays must be between 60 seconds and 7 days")
        return value

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def validate_hhmm(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parts = value.split(":")
        if len(parts) != 2:
            raise ValueError("Quiet hours must use HH:MM")
        hour, minute = (int(parts[0]), int(parts[1]))
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("Quiet hours must use valid 24-hour HH:MM")
        return f"{hour:02d}:{minute:02d}"
