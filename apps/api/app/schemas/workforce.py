from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field

AgentStatus = Literal["working", "review", "idle", "paused"]
DepartmentStatus = Literal["healthy", "needs_approval", "at_risk", "paused"]
PersonType = Literal["human", "agent", "system", "unassigned"]
HumanStatus = Literal["available", "on_shift", "focused", "busy", "offline", "leave"]
HandoffStatus = Literal["pending", "accepted", "in_progress", "completed", "rejected", "cancelled"]
HandoffAction = Literal["accept", "start", "complete", "reject", "cancel", "reopen"]
RelationType = Literal["reports_to", "manages", "collaborates"]
OrganizationNodeType = Literal["department", "human", "agent"]


class DepartmentCreate(BaseModel):
    department_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=4000)
    status: DepartmentStatus = "healthy"
    goal: str = Field(default="", max_length=4000)
    focus: str = Field(default="", max_length=2000)
    manager_type: PersonType = "unassigned"
    manager_id: str | None = Field(default=None, max_length=120)
    performance: int = Field(default=0, ge=0, le=100)
    monthly_budget_cents: int = Field(default=0, ge=0)
    max_autonomy_level: int = Field(default=1, ge=1, le=4)
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    status: DepartmentStatus | None = None
    goal: str | None = Field(default=None, max_length=4000)
    focus: str | None = Field(default=None, max_length=2000)
    manager_type: PersonType | None = None
    manager_id: str | None = Field(default=None, max_length=120)
    performance: int | None = Field(default=None, ge=0, le=100)
    monthly_budget_cents: int | None = Field(default=None, ge=0)
    max_autonomy_level: int | None = Field(default=None, ge=1, le=4)
    metadata: dict[str, Any] | None = None
    is_active: bool | None = None


class DepartmentRead(BaseModel):
    id: str
    department_key: str
    name: str
    description: str
    status: str
    goal: str
    focus: str
    manager_type: str
    manager_id: str | None
    manager_name: str | None
    performance: int
    monthly_budget_cents: int
    max_autonomy_level: int
    metadata: dict[str, Any]
    is_active: bool
    ai_count: int
    human_count: int
    active_task_count: int
    open_handoff_count: int
    created_at: datetime
    updated_at: datetime


class AIEmployeeCreate(BaseModel):
    agent_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    display_name: str = Field(min_length=2, max_length=160)
    role_title: str = Field(min_length=2, max_length=180)
    department: str = Field(min_length=2, max_length=120)
    department_id: str | None = None
    status: AgentStatus = "idle"
    current_work: str = Field(default="", max_length=2000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    tasks_completed: int = Field(default=0, ge=0)
    success_rate: int = Field(default=0, ge=0, le=100)
    monthly_cost_cents: int = Field(default=0, ge=0)
    autonomy_level: int = Field(default=1, ge=1, le=4)
    permission_codes: list[str] = Field(default_factory=list, max_length=80)
    brain_access: list[str] = Field(default_factory=list, max_length=80)
    kpis: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class AIEmployeeUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    role_title: str | None = Field(default=None, min_length=2, max_length=180)
    department: str | None = Field(default=None, min_length=2, max_length=120)
    department_id: str | None = None
    status: AgentStatus | None = None
    current_work: str | None = Field(default=None, max_length=2000)
    skills: list[str] | None = Field(default=None, max_length=40)
    tasks_completed: int | None = Field(default=None, ge=0)
    success_rate: int | None = Field(default=None, ge=0, le=100)
    monthly_cost_cents: int | None = Field(default=None, ge=0)
    autonomy_level: int | None = Field(default=None, ge=1, le=4)
    permission_codes: list[str] | None = Field(default=None, max_length=80)
    brain_access: list[str] | None = Field(default=None, max_length=80)
    kpis: dict[str, Any] | None = None
    is_active: bool | None = None


class AIEmployeeRead(BaseModel):
    id: str
    department_id: str | None
    agent_key: str
    display_name: str
    role_title: str
    department: str
    status: str
    current_work: str
    skills: list[str]
    tasks_completed: int
    success_rate: int
    monthly_cost_cents: int
    autonomy_level: int
    permission_codes: list[str]
    brain_access: list[str]
    kpis: dict[str, Any]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class OperatingTeamMemberRead(BaseModel):
    agent_key: str
    display_name: str
    role_title: str
    department: str
    status: str
    schedule_key: str
    schedule_enabled: bool
    next_run_at: datetime | None
    last_run_at: datetime | None


class OperatingTeamRead(BaseModel):
    configured: bool
    runtime_mode: str
    external_ai_connected: bool
    outbound_enabled: bool
    members: list[OperatingTeamMemberRead]


class HumanEmployeeCreate(BaseModel):
    employee_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    display_name: str = Field(min_length=2, max_length=160)
    role_title: str = Field(min_length=2, max_length=180)
    department_id: str | None = None
    membership_id: str | None = None
    contact_email: EmailStr | None = None
    status: HumanStatus = "available"
    workload_percent: int = Field(default=0, ge=0, le=100)
    current_work: str = Field(default="", max_length=2000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    permission_codes: list[str] = Field(default_factory=list, max_length=80)
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class HumanEmployeeUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=160)
    role_title: str | None = Field(default=None, min_length=2, max_length=180)
    department_id: str | None = None
    membership_id: str | None = None
    contact_email: EmailStr | None = None
    status: HumanStatus | None = None
    workload_percent: int | None = Field(default=None, ge=0, le=100)
    current_work: str | None = Field(default=None, max_length=2000)
    skills: list[str] | None = Field(default=None, max_length=40)
    permission_codes: list[str] | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] | None = None
    is_active: bool | None = None


class HumanEmployeeRead(BaseModel):
    id: str
    employee_key: str
    display_name: str
    role_title: str
    department_id: str | None
    department_name: str | None
    membership_id: str | None
    contact_email: str | None
    status: str
    workload_percent: int
    current_work: str
    skills: list[str]
    permission_codes: list[str]
    metadata: dict[str, Any]
    is_active: bool
    open_handoff_count: int
    created_at: datetime
    updated_at: datetime


class OrganizationRelationCreate(BaseModel):
    parent_type: OrganizationNodeType
    parent_id: str = Field(min_length=1, max_length=120)
    child_type: OrganizationNodeType
    child_id: str = Field(min_length=1, max_length=120)
    relation_type: RelationType = "reports_to"
    metadata: dict[str, Any] = Field(default_factory=dict)


class OrganizationRelationRead(BaseModel):
    id: str
    parent_type: str
    parent_id: str
    child_type: str
    child_id: str
    relation_type: str
    metadata: dict[str, Any]
    created_at: datetime


class OrganizationNode(BaseModel):
    id: str
    node_type: OrganizationNodeType
    name: str
    role: str
    status: str
    department_id: str | None


class OrganizationSnapshot(BaseModel):
    nodes: list[OrganizationNode]
    relations: list[OrganizationRelationRead]


class WorkHandoffCreate(BaseModel):
    department_id: str | None = None
    task_id: str | None = None
    from_type: PersonType
    from_id: str = Field(min_length=1, max_length=120)
    to_type: PersonType
    to_id: str = Field(min_length=1, max_length=120)
    priority: Literal["P1", "P2", "P3", "P4"] = "P3"
    title: str = Field(min_length=2, max_length=240)
    reason: str = Field(default="", max_length=4000)
    summary: str = Field(default="", max_length=4000)
    required_action: str = Field(default="", max_length=4000)
    due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkHandoffActionRequest(BaseModel):
    action: HandoffAction
    note: str | None = Field(default=None, max_length=2000)


class WorkHandoffRead(BaseModel):
    id: str
    department_id: str | None
    department_name: str | None
    task_id: str | None
    from_type: str
    from_id: str
    from_name: str
    to_type: str
    to_id: str
    to_name: str
    priority: str
    status: str
    title: str
    reason: str
    summary: str
    required_action: str
    due_at: datetime | None
    accepted_at: datetime | None
    completed_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
