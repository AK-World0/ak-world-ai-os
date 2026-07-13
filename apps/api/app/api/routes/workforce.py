from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    AIEmployee,
    Department,
    HumanEmployee,
    Membership,
    OrganizationRelation,
    WorkHandoff,
    WorkTask,
)
from app.schemas.workforce import (
    DepartmentCreate,
    DepartmentRead,
    DepartmentUpdate,
    HumanEmployeeCreate,
    HumanEmployeeRead,
    HumanEmployeeUpdate,
    OrganizationNode,
    OrganizationRelationCreate,
    OrganizationRelationRead,
    OrganizationSnapshot,
    WorkHandoffActionRequest,
    WorkHandoffCreate,
    WorkHandoffRead,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/workspaces/{workspace}/workforce", tags=["workforce"])


def _department(db: DbSession, tenant_id: str, department_id: str | None) -> Department | None:
    if department_id is None:
        return None
    item = db.scalar(select(Department).where(Department.id == department_id, Department.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    return item


def _membership(db: DbSession, tenant_id: str, membership_id: str | None) -> Membership | None:
    if membership_id is None:
        return None
    item = db.scalar(
        select(Membership).where(Membership.id == membership_id, Membership.tenant_id == tenant_id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")
    return item


def _person_name(db: DbSession, tenant_id: str, person_type: str, person_id: str | None) -> str | None:
    if not person_id:
        return None
    if person_type == "agent":
        item = db.scalar(select(AIEmployee).where(AIEmployee.id == person_id, AIEmployee.tenant_id == tenant_id))
        return item.display_name if item else None
    if person_type == "human":
        item = db.scalar(
            select(HumanEmployee).where(HumanEmployee.id == person_id, HumanEmployee.tenant_id == tenant_id)
        )
        return item.display_name if item else None
    if person_type == "department":
        item = db.scalar(select(Department).where(Department.id == person_id, Department.tenant_id == tenant_id))
        return item.name if item else None
    if person_type == "system":
        return person_id.replace("-", " ").replace("_", " ").title()
    if person_type == "unassigned":
        return "Unassigned"
    return None


def _validate_person(db: DbSession, tenant_id: str, person_type: str, person_id: str | None) -> str:
    name = _person_name(db, tenant_id, person_type, person_id)
    if name is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{person_type.title()} participant not found")
    return name


def _ensure_org_node(db: DbSession, tenant_id: str, node_type: str, node_id: str) -> None:
    if node_type == "department":
        _department(db, tenant_id, node_id)
        return
    _validate_person(db, tenant_id, node_type, node_id)


def _sync_membership_relation(
    db: DbSession,
    *,
    tenant_id: str,
    child_type: str,
    child_id: str,
    department_id: str | None,
) -> None:
    existing = db.scalars(
        select(OrganizationRelation).where(
            OrganizationRelation.tenant_id == tenant_id,
            OrganizationRelation.child_type == child_type,
            OrganizationRelation.child_id == child_id,
            OrganizationRelation.parent_type == "department",
            OrganizationRelation.relation_type == "manages",
        )
    ).all()
    for item in existing:
        db.delete(item)
    if department_id:
        db.add(
            OrganizationRelation(
                tenant_id=tenant_id,
                parent_type="department",
                parent_id=department_id,
                child_type=child_type,
                child_id=child_id,
                relation_type="manages",
                relation_metadata={"automatic": True},
            )
        )


def _department_read(db: DbSession, item: Department) -> DepartmentRead:
    tenant_id = item.tenant_id
    agents = db.scalars(select(AIEmployee).where(AIEmployee.tenant_id == tenant_id, AIEmployee.department_id == item.id)).all()
    humans = db.scalars(
        select(HumanEmployee).where(HumanEmployee.tenant_id == tenant_id, HumanEmployee.department_id == item.id)
    ).all()
    member_ids = {person.id for person in agents} | {person.id for person in humans}
    active_tasks = 0
    if member_ids:
        active_tasks = len(
            db.scalars(
                select(WorkTask).where(
                    WorkTask.tenant_id == tenant_id,
                    WorkTask.status.not_in(["done"]),
                    WorkTask.assignee_id.in_(member_ids),
                )
            ).all()
        )
    open_handoffs = len(
        db.scalars(
            select(WorkHandoff).where(
                WorkHandoff.tenant_id == tenant_id,
                WorkHandoff.department_id == item.id,
                WorkHandoff.status.in_(["pending", "accepted", "in_progress"]),
            )
        ).all()
    )
    return DepartmentRead(
        id=item.id,
        department_key=item.department_key,
        name=item.name,
        description=item.description,
        status=item.status,
        goal=item.goal,
        focus=item.focus,
        manager_type=item.manager_type,
        manager_id=item.manager_id,
        manager_name=_person_name(db, tenant_id, item.manager_type, item.manager_id),
        performance=item.performance,
        monthly_budget_cents=item.monthly_budget_cents,
        max_autonomy_level=item.max_autonomy_level,
        metadata=dict(item.department_metadata or {}),
        is_active=item.is_active,
        ai_count=len(agents),
        human_count=len(humans),
        active_task_count=active_tasks,
        open_handoff_count=open_handoffs,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _human_read(db: DbSession, item: HumanEmployee) -> HumanEmployeeRead:
    department = _department(db, item.tenant_id, item.department_id) if item.department_id else None
    open_handoff_count = len(
        db.scalars(
            select(WorkHandoff).where(
                WorkHandoff.tenant_id == item.tenant_id,
                WorkHandoff.to_type == "human",
                WorkHandoff.to_id == item.id,
                WorkHandoff.status.in_(["pending", "accepted", "in_progress"]),
            )
        ).all()
    )
    return HumanEmployeeRead(
        id=item.id,
        employee_key=item.employee_key,
        display_name=item.display_name,
        role_title=item.role_title,
        department_id=item.department_id,
        department_name=department.name if department else None,
        membership_id=item.membership_id,
        contact_email=item.contact_email,
        status=item.status,
        workload_percent=item.workload_percent,
        current_work=item.current_work,
        skills=list(item.skills or []),
        permission_codes=list(item.permission_codes or []),
        metadata=dict(item.employee_metadata or {}),
        is_active=item.is_active,
        open_handoff_count=open_handoff_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _relation_read(item: OrganizationRelation) -> OrganizationRelationRead:
    return OrganizationRelationRead(
        id=item.id,
        parent_type=item.parent_type,
        parent_id=item.parent_id,
        child_type=item.child_type,
        child_id=item.child_id,
        relation_type=item.relation_type,
        metadata=dict(item.relation_metadata or {}),
        created_at=item.created_at,
    )


def _handoff_read(db: DbSession, item: WorkHandoff) -> WorkHandoffRead:
    department = _department(db, item.tenant_id, item.department_id) if item.department_id else None
    return WorkHandoffRead(
        id=item.id,
        department_id=item.department_id,
        department_name=department.name if department else None,
        task_id=item.task_id,
        from_type=item.from_type,
        from_id=item.from_id,
        from_name=_person_name(db, item.tenant_id, item.from_type, item.from_id) or item.from_id,
        to_type=item.to_type,
        to_id=item.to_id,
        to_name=_person_name(db, item.tenant_id, item.to_type, item.to_id) or item.to_id,
        priority=item.priority,
        status=item.status,
        title=item.title,
        reason=item.reason,
        summary=item.summary,
        required_action=item.required_action,
        due_at=item.due_at,
        accepted_at=item.accepted_at,
        completed_at=item.completed_at,
        metadata=dict(item.handoff_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("/departments", response_model=list[DepartmentRead])
def list_departments(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("departments.view"))],
) -> list[DepartmentRead]:
    items = db.scalars(
        select(Department)
        .where(Department.tenant_id == access.membership.tenant_id)
        .order_by(Department.name.asc())
    ).all()
    return [_department_read(db, item) for item in items]


@router.post("/departments", response_model=DepartmentRead, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("departments.manage"))],
) -> DepartmentRead:
    tenant_id = access.membership.tenant_id
    existing = db.scalar(
        select(Department).where(
            Department.tenant_id == tenant_id, Department.department_key == payload.department_key
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Department key already exists")
    if payload.manager_type not in {"unassigned", "system"}:
        _validate_person(db, tenant_id, payload.manager_type, payload.manager_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = Department(tenant_id=tenant_id, department_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="department.created",
        resource_type="department",
        resource_id=item.id,
        metadata={"department_key": item.department_key},
    )
    db.commit()
    db.refresh(item)
    return _department_read(db, item)


@router.patch("/departments/{department_id}", response_model=DepartmentRead)
def update_department(
    department_id: str,
    payload: DepartmentUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("departments.manage"))],
) -> DepartmentRead:
    tenant_id = access.membership.tenant_id
    item = _department(db, tenant_id, department_id)
    assert item is not None
    changes = payload.model_dump(exclude_unset=True)
    manager_type = changes.get("manager_type", item.manager_type)
    manager_id = changes.get("manager_id", item.manager_id)
    if manager_type not in {"unassigned", "system"}:
        _validate_person(db, tenant_id, manager_type, manager_id)
    if "metadata" in changes:
        item.department_metadata = changes.pop("metadata")
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="department.updated",
        resource_type="department",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set)},
    )
    db.commit()
    db.refresh(item)
    return _department_read(db, item)


@router.get("/humans", response_model=list[HumanEmployeeRead])
def list_humans(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("humans.view"))],
    department_id: str | None = Query(default=None),
    human_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[HumanEmployeeRead]:
    stmt = select(HumanEmployee).where(HumanEmployee.tenant_id == access.membership.tenant_id)
    if department_id:
        stmt = stmt.where(HumanEmployee.department_id == department_id)
    if human_status:
        stmt = stmt.where(HumanEmployee.status == human_status)
    stmt = stmt.order_by(HumanEmployee.display_name.asc())
    return [_human_read(db, item) for item in db.scalars(stmt).all()]


@router.post("/humans", response_model=HumanEmployeeRead, status_code=status.HTTP_201_CREATED)
def create_human(
    payload: HumanEmployeeCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("humans.manage"))],
) -> HumanEmployeeRead:
    tenant_id = access.membership.tenant_id
    existing = db.scalar(
        select(HumanEmployee).where(
            HumanEmployee.tenant_id == tenant_id, HumanEmployee.employee_key == payload.employee_key
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Employee key already exists")
    _department(db, tenant_id, payload.department_id)
    _membership(db, tenant_id, payload.membership_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    contact_email = data.pop("contact_email")
    item = HumanEmployee(
        tenant_id=tenant_id,
        employee_metadata=metadata,
        contact_email=str(contact_email) if contact_email else None,
        **data,
    )
    db.add(item)
    db.flush()
    _sync_membership_relation(
        db,
        tenant_id=tenant_id,
        child_type="human",
        child_id=item.id,
        department_id=item.department_id,
    )
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="human_employee.created",
        resource_type="human_employee",
        resource_id=item.id,
        metadata={"employee_key": item.employee_key, "department_id": item.department_id},
    )
    db.commit()
    db.refresh(item)
    return _human_read(db, item)


@router.patch("/humans/{human_id}", response_model=HumanEmployeeRead)
def update_human(
    human_id: str,
    payload: HumanEmployeeUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("humans.manage"))],
) -> HumanEmployeeRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(
        select(HumanEmployee).where(HumanEmployee.id == human_id, HumanEmployee.tenant_id == tenant_id)
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Human employee not found")
    changes = payload.model_dump(exclude_unset=True)
    if "department_id" in changes:
        _department(db, tenant_id, changes["department_id"])
    if "membership_id" in changes:
        _membership(db, tenant_id, changes["membership_id"])
    if "metadata" in changes:
        item.employee_metadata = changes.pop("metadata")
    if "contact_email" in changes:
        value = changes.pop("contact_email")
        item.contact_email = str(value) if value else None
    for field, value in changes.items():
        setattr(item, field, value)
    if "department_id" in payload.model_fields_set:
        _sync_membership_relation(
            db,
            tenant_id=tenant_id,
            child_type="human",
            child_id=item.id,
            department_id=item.department_id,
        )
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="human_employee.updated",
        resource_type="human_employee",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return _human_read(db, item)


@router.get("/organization", response_model=OrganizationSnapshot)
def get_organization(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("organization.view"))],
) -> OrganizationSnapshot:
    tenant_id = access.membership.tenant_id
    departments = db.scalars(select(Department).where(Department.tenant_id == tenant_id)).all()
    humans = db.scalars(select(HumanEmployee).where(HumanEmployee.tenant_id == tenant_id)).all()
    agents = db.scalars(select(AIEmployee).where(AIEmployee.tenant_id == tenant_id)).all()
    relations = db.scalars(
        select(OrganizationRelation)
        .where(OrganizationRelation.tenant_id == tenant_id)
        .order_by(OrganizationRelation.created_at.asc())
    ).all()
    nodes = [
        OrganizationNode(
            id=item.id,
            node_type="department",
            name=item.name,
            role=item.goal or "Department command center",
            status=item.status,
            department_id=item.id,
        )
        for item in departments
    ]
    nodes.extend(
        OrganizationNode(
            id=item.id,
            node_type="human",
            name=item.display_name,
            role=item.role_title,
            status=item.status,
            department_id=item.department_id,
        )
        for item in humans
    )
    nodes.extend(
        OrganizationNode(
            id=item.id,
            node_type="agent",
            name=item.display_name,
            role=item.role_title,
            status=item.status,
            department_id=item.department_id,
        )
        for item in agents
    )
    return OrganizationSnapshot(nodes=nodes, relations=[_relation_read(item) for item in relations])


@router.post("/organization/relations", response_model=OrganizationRelationRead, status_code=status.HTTP_201_CREATED)
def create_relation(
    payload: OrganizationRelationCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("organization.manage"))],
) -> OrganizationRelationRead:
    tenant_id = access.membership.tenant_id
    if payload.parent_type == payload.child_type and payload.parent_id == payload.child_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A node cannot relate to itself")
    _ensure_org_node(db, tenant_id, payload.parent_type, payload.parent_id)
    _ensure_org_node(db, tenant_id, payload.child_type, payload.child_id)
    existing = db.scalar(
        select(OrganizationRelation).where(
            OrganizationRelation.tenant_id == tenant_id,
            OrganizationRelation.parent_type == payload.parent_type,
            OrganizationRelation.parent_id == payload.parent_id,
            OrganizationRelation.child_type == payload.child_type,
            OrganizationRelation.child_id == payload.child_id,
            OrganizationRelation.relation_type == payload.relation_type,
        )
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization relation already exists")
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = OrganizationRelation(tenant_id=tenant_id, relation_metadata=metadata, **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="organization.relation_created",
        resource_type="organization_relation",
        resource_id=item.id,
        metadata={"relation_type": item.relation_type},
    )
    db.commit()
    db.refresh(item)
    return _relation_read(item)


@router.delete("/organization/relations/{relation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_relation(
    relation_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("organization.manage"))],
) -> None:
    item = db.scalar(
        select(OrganizationRelation).where(
            OrganizationRelation.id == relation_id,
            OrganizationRelation.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization relation not found")
    if dict(item.relation_metadata or {}).get("automatic"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Automatic department membership must be changed on the employee record",
        )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="organization.relation_deleted",
        resource_type="organization_relation",
        resource_id=item.id,
        metadata={"relation_type": item.relation_type},
    )
    db.delete(item)
    db.commit()


@router.get("/handoffs", response_model=list[WorkHandoffRead])
def list_handoffs(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("handoffs.view"))],
    handoff_status: str | None = Query(default=None, alias="status", max_length=32),
    department_id: str | None = Query(default=None),
    to_type: str | None = Query(default=None, max_length=32),
    to_id: str | None = Query(default=None, max_length=120),
) -> list[WorkHandoffRead]:
    stmt = select(WorkHandoff).where(WorkHandoff.tenant_id == access.membership.tenant_id)
    if handoff_status:
        stmt = stmt.where(WorkHandoff.status == handoff_status)
    if department_id:
        stmt = stmt.where(WorkHandoff.department_id == department_id)
    if to_type:
        stmt = stmt.where(WorkHandoff.to_type == to_type)
    if to_id:
        stmt = stmt.where(WorkHandoff.to_id == to_id)
    stmt = stmt.order_by(WorkHandoff.created_at.desc())
    return [_handoff_read(db, item) for item in db.scalars(stmt).all()]


@router.post("/handoffs", response_model=WorkHandoffRead, status_code=status.HTTP_201_CREATED)
def create_handoff(
    payload: WorkHandoffCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("handoffs.manage"))],
) -> WorkHandoffRead:
    tenant_id = access.membership.tenant_id
    _department(db, tenant_id, payload.department_id)
    if payload.task_id:
        task = db.scalar(select(WorkTask).where(WorkTask.id == payload.task_id, WorkTask.tenant_id == tenant_id))
        if task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    if payload.from_type == "unassigned" or payload.to_type == "unassigned":
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Handoff participants cannot be unassigned")
    _validate_person(db, tenant_id, payload.from_type, payload.from_id)
    _validate_person(db, tenant_id, payload.to_type, payload.to_id)
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = WorkHandoff(tenant_id=tenant_id, handoff_metadata=metadata, status="pending", **data)
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="handoff.created",
        resource_type="work_handoff",
        resource_id=item.id,
        metadata={"priority": item.priority, "from_type": item.from_type, "to_type": item.to_type},
    )
    db.commit()
    db.refresh(item)
    return _handoff_read(db, item)


@router.post("/handoffs/{handoff_id}/action", response_model=WorkHandoffRead)
def handoff_action(
    handoff_id: str,
    payload: WorkHandoffActionRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("handoffs.manage"))],
) -> WorkHandoffRead:
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(WorkHandoff).where(WorkHandoff.id == handoff_id, WorkHandoff.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Handoff not found")
    transitions: dict[str, dict[str, str]] = {
        "pending": {"accept": "accepted", "reject": "rejected", "cancel": "cancelled"},
        "accepted": {"start": "in_progress", "complete": "completed", "reject": "rejected", "cancel": "cancelled"},
        "in_progress": {"complete": "completed", "cancel": "cancelled"},
        "completed": {"reopen": "pending"},
        "rejected": {"reopen": "pending"},
        "cancelled": {"reopen": "pending"},
    }
    next_status = transitions.get(item.status, {}).get(payload.action)
    if next_status is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot {payload.action} a {item.status} handoff",
        )
    now = datetime.now(UTC)
    item.status = next_status
    if next_status == "accepted":
        item.accepted_at = now
    if next_status == "completed":
        item.completed_at = now
    if next_status == "pending":
        item.accepted_at = None
        item.completed_at = None
    if payload.note:
        metadata = dict(item.handoff_metadata or {})
        notes = list(metadata.get("action_notes", []))
        notes.append({"action": payload.action, "note": payload.note, "at": now.isoformat()})
        metadata["action_notes"] = notes
        item.handoff_metadata = metadata
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action=f"handoff.{payload.action}",
        resource_type="work_handoff",
        resource_id=item.id,
        metadata={"status": next_status},
    )
    db.commit()
    db.refresh(item)
    return _handoff_read(db, item)
