from __future__ import annotations

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import Project, WorkTask
from app.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
    TaskCreate,
    TaskRead,
    TaskUpdate,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/workspaces/{workspace}", tags=["projects-and-tasks"])


def serialize_project(item: Project, counts: Counter[str], completed: Counter[str]) -> ProjectRead:
    return ProjectRead(
        id=item.id,
        project_key=item.project_key,
        name=item.name,
        description=item.description,
        status=item.status,
        priority=item.priority,
        progress=item.progress,
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        due_at=item.due_at,
        metadata=dict(item.project_metadata or {}),
        task_count=counts[item.id],
        completed_task_count=completed[item.id],
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_task(item: WorkTask) -> TaskRead:
    return TaskRead(
        id=item.id,
        project_id=item.project_id,
        title=item.title,
        description=item.description,
        status=item.status,
        priority=item.priority,
        progress=item.progress,
        assignee_type=item.assignee_type,
        assignee_id=item.assignee_id,
        due_at=item.due_at,
        labels=list(item.labels or []),
        dependencies=list(item.dependencies or []),
        metadata=dict(item.task_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def ensure_project(db: DbSession, *, tenant_id: str, project_id: str | None) -> None:
    if project_id is None:
        return
    item = db.scalar(select(Project.id).where(Project.id == project_id, Project.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")


@router.get("/projects", response_model=list[ProjectRead])
def list_projects(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[ProjectRead]:
    tenant_id = access.membership.tenant_id
    projects = db.scalars(
        select(Project).where(Project.tenant_id == tenant_id).order_by(Project.created_at.desc())
    ).all()
    tasks = db.scalars(select(WorkTask).where(WorkTask.tenant_id == tenant_id)).all()
    counts = Counter(item.project_id for item in tasks if item.project_id)
    completed = Counter(item.project_id for item in tasks if item.project_id and item.status == "done")
    return [serialize_project(item, counts, completed) for item in projects]


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> ProjectRead:
    tenant_id = access.membership.tenant_id
    existing = db.scalar(
        select(Project).where(Project.tenant_id == tenant_id, Project.project_key == payload.project_key)
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Project key already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = Project(tenant_id=tenant_id, project_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="project.created",
        resource_type="project",
        resource_id=item.id,
        metadata={"project_key": item.project_key, "priority": item.priority},
    )
    db.commit()
    db.refresh(item)
    return serialize_project(item, Counter(), Counter())


@router.patch("/projects/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> ProjectRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(Project).where(Project.id == project_id, Project.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.project_metadata = changes.pop("metadata")
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="project.updated",
        resource_type="project",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    tasks = db.scalars(select(WorkTask).where(WorkTask.tenant_id == tenant_id, WorkTask.project_id == item.id)).all()
    counts = Counter({item.id: len(tasks)})
    completed = Counter({item.id: sum(task.status == "done" for task in tasks)})
    return serialize_project(item, counts, completed)


@router.get("/tasks", response_model=list[TaskRead])
def list_tasks(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
    project_id: str | None = Query(default=None),
    task_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[TaskRead]:
    stmt = select(WorkTask).where(WorkTask.tenant_id == access.membership.tenant_id)
    if project_id:
        stmt = stmt.where(WorkTask.project_id == project_id)
    if task_status:
        stmt = stmt.where(WorkTask.status == task_status)
    stmt = stmt.order_by(WorkTask.created_at.desc())
    return [serialize_task(item) for item in db.scalars(stmt).all()]


@router.post("/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> TaskRead:
    tenant_id = access.membership.tenant_id
    ensure_project(db, tenant_id=tenant_id, project_id=payload.project_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = WorkTask(tenant_id=tenant_id, task_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="task.created",
        resource_type="work_task",
        resource_id=item.id,
        metadata={"project_id": item.project_id, "status": item.status, "assignee_type": item.assignee_type},
    )
    db.commit()
    db.refresh(item)
    return serialize_task(item)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> TaskRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(WorkTask).where(WorkTask.id == task_id, WorkTask.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    changes = payload.model_dump(exclude_unset=True)
    if "project_id" in changes:
        ensure_project(db, tenant_id=tenant_id, project_id=changes["project_id"])
    if "metadata" in changes:
        item.task_metadata = changes.pop("metadata")
    for field, value in changes.items():
        setattr(item, field, value)
    if item.status == "done":
        item.progress = 100
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="task.updated",
        resource_type="work_task",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return serialize_task(item)
