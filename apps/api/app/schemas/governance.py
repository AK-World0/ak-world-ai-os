from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ApprovalCreate(BaseModel):
    action_type: str = Field(min_length=2, max_length=120)
    risk_level: Literal["P1", "P2", "P3", "P4"] = "P3"
    title: str = Field(min_length=3, max_length=220)
    summary: str = Field(min_length=3)
    evidence: dict[str, Any] = Field(default_factory=dict)
    required_permission: str | None = None
    requested_by_agent_id: str | None = None


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = None


class ApprovalRead(BaseModel):
    id: str
    action_type: str
    risk_level: str
    status: str
    title: str
    summary: str
    evidence: dict[str, Any]
    required_permission: str | None
    requested_by_user_id: str | None
    requested_by_agent_id: str | None
    resolved_by_user_id: str | None
    resolution_note: str | None
    created_at: datetime
    resolved_at: datetime | None


class AuditRead(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    actor_user_id: str | None
    outcome: str
    metadata: dict[str, Any]
    created_at: datetime


class JobCreate(BaseModel):
    job_key: str = Field(min_length=2, max_length=140)
    handler_key: str = Field(default="internal.system_snapshot", min_length=2, max_length=140)
    name: str = Field(min_length=3, max_length=220)
    owner_type: Literal["system", "agent", "human"] = "system"
    owner_id: str | None = None
    queue_name: str = Field(default="default", min_length=1, max_length=80)
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=180)
    requires_approval: bool = False
    max_attempts: int = Field(default=3, ge=1, le=20)
    next_run_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class JobAction(BaseModel):
    action: Literal["start", "pause", "retry", "complete", "fail", "cancel"]
    note: str | None = Field(default=None, max_length=1000)


class JobRead(BaseModel):
    id: str
    job_key: str
    handler_key: str
    name: str
    status: str
    progress: int
    owner_type: str
    owner_id: str | None
    queue_name: str
    idempotency_key: str | None
    requires_approval: bool
    approval_request_id: str | None
    attempt: int
    max_attempts: int
    next_run_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    locked_by: str | None
    heartbeat_at: datetime | None
    error_message: str | None
    result: dict[str, Any]
    metadata: dict[str, Any]
    created_at: datetime


class JobEventRead(BaseModel):
    id: str
    event_type: str
    level: str
    message: str
    progress: int | None
    evidence: dict[str, Any]
    created_at: datetime


class WorkerHeartbeatRead(BaseModel):
    worker_key: str
    queue_name: str
    status: str
    current_job_id: str | None
    started_at: datetime
    last_seen_at: datetime
    metadata: dict[str, Any]
    is_stale: bool


class RuntimeRead(BaseModel):
    broker_available: bool
    broker_detail: str
    queue_name: str
    workers: list[WorkerHeartbeatRead]


class SafeHandlerRead(BaseModel):
    handler_key: str
    display_name: str
    description: str
    metadata_fields: list[str] = Field(default_factory=list)
    allowed_focus: list[str] = Field(default_factory=list)
    external_execution: bool = False


class ScheduleCreate(BaseModel):
    schedule_key: str = Field(min_length=3, max_length=160)
    name: str = Field(min_length=3, max_length=220)
    handler_key: str = Field(default="internal.system_snapshot", min_length=2, max_length=140)
    queue_name: str = Field(default="default", min_length=1, max_length=80)
    interval_seconds: int = Field(ge=60, le=31_536_000)
    enabled: bool = True
    next_run_at: datetime
    max_attempts: int = Field(default=3, ge=1, le=20)
    requires_approval: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class ScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=220)
    interval_seconds: int | None = Field(default=None, ge=60, le=31_536_000)
    enabled: bool | None = None
    requires_approval: bool | None = None
    max_attempts: int | None = Field(default=None, ge=1, le=20)
    metadata: dict[str, Any] | None = None


class ScheduleAction(BaseModel):
    action: Literal["enable", "disable", "run_now"]


class ScheduleRead(BaseModel):
    id: str
    schedule_key: str
    name: str
    handler_key: str
    queue_name: str
    interval_seconds: int
    enabled: bool
    next_run_at: datetime
    last_run_at: datetime | None
    max_attempts: int
    requires_approval: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
