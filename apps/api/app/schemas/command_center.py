from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class CommandCenterMetric(BaseModel):
    key: str
    label: str
    value: int
    status: str


class CommandCenterActivity(BaseModel):
    id: str
    action: str
    resource_type: str
    resource_id: str | None
    outcome: str
    metadata: dict[str, Any]
    created_at: datetime


class CommandCenterSnapshot(BaseModel):
    workspace_id: str
    workspace_slug: str
    workspace_name: str
    tenant_number: str
    role: str
    system_status: str
    pending_approvals: int
    critical_approvals: int
    running_jobs: int
    queued_jobs: int
    failed_jobs: int
    audit_events_24h: int
    metrics: list[CommandCenterMetric]
    recent_activity: list[CommandCenterActivity]
