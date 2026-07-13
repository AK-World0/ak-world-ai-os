from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ProjectStatus = Literal["planned", "active", "on_hold", "completed", "archived"]
TaskStatus = Literal["todo", "in_progress", "review", "done", "blocked"]
Priority = Literal["P1", "P2", "P3", "P4"]
OwnerType = Literal["human", "agent", "system"]
AssigneeType = Literal["human", "agent", "unassigned"]


class ProjectCreate(BaseModel):
    project_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=3, max_length=220)
    description: str = Field(default="", max_length=4000)
    status: ProjectStatus = "planned"
    priority: Priority = "P3"
    progress: int = Field(default=0, ge=0, le=100)
    owner_type: OwnerType = "human"
    owner_id: str | None = Field(default=None, max_length=120)
    due_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=220)
    description: str | None = Field(default=None, max_length=4000)
    status: ProjectStatus | None = None
    priority: Priority | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    owner_type: OwnerType | None = None
    owner_id: str | None = Field(default=None, max_length=120)
    due_at: datetime | None = None
    metadata: dict[str, Any] | None = None


class ProjectRead(BaseModel):
    id: str
    project_key: str
    name: str
    description: str
    status: str
    priority: str
    progress: int
    owner_type: str
    owner_id: str | None
    due_at: datetime | None
    metadata: dict[str, Any]
    task_count: int
    completed_task_count: int
    created_at: datetime
    updated_at: datetime


class TaskCreate(BaseModel):
    project_id: str | None = None
    title: str = Field(min_length=3, max_length=240)
    description: str = Field(default="", max_length=4000)
    status: TaskStatus = "todo"
    priority: Priority = "P3"
    progress: int = Field(default=0, ge=0, le=100)
    assignee_type: AssigneeType = "unassigned"
    assignee_id: str | None = Field(default=None, max_length=120)
    due_at: datetime | None = None
    labels: list[str] = Field(default_factory=list, max_length=40)
    dependencies: list[str] = Field(default_factory=list, max_length=80)
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskUpdate(BaseModel):
    project_id: str | None = None
    title: str | None = Field(default=None, min_length=3, max_length=240)
    description: str | None = Field(default=None, max_length=4000)
    status: TaskStatus | None = None
    priority: Priority | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    assignee_type: AssigneeType | None = None
    assignee_id: str | None = Field(default=None, max_length=120)
    due_at: datetime | None = None
    labels: list[str] | None = Field(default=None, max_length=40)
    dependencies: list[str] | None = Field(default=None, max_length=80)
    metadata: dict[str, Any] | None = None


class TaskRead(BaseModel):
    id: str
    project_id: str | None
    title: str
    description: str
    status: str
    priority: str
    progress: int
    assignee_type: str
    assignee_id: str | None
    due_at: datetime | None
    labels: list[str]
    dependencies: list[str]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
