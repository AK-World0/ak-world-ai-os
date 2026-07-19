from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import AIEmployee, Department, OrganizationRelation
from app.schemas.workforce import AIEmployeeCreate, AIEmployeeRead, AIEmployeeUpdate, OperatingTeamRead
from app.services.audit import record_audit_event
from app.services.operating_team import ensure_ak_world_operating_team, operating_team_status
from app.services.quotas import QuotaExceededError, ensure_quota_available

router = APIRouter(prefix="/workspaces/{workspace}/agents", tags=["ai-employees"])


def ensure_department(db: DbSession, *, tenant_id: str, department_id: str | None) -> Department | None:
    if department_id is None:
        return None
    item = db.scalar(select(Department).where(Department.id == department_id, Department.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    return item


def sync_department_relation(db: DbSession, *, tenant_id: str, agent_id: str, department_id: str | None) -> None:
    relations = db.scalars(
        select(OrganizationRelation).where(
            OrganizationRelation.tenant_id == tenant_id,
            OrganizationRelation.parent_type == "department",
            OrganizationRelation.child_type == "agent",
            OrganizationRelation.child_id == agent_id,
            OrganizationRelation.relation_type == "manages",
        )
    ).all()
    for relation in relations:
        db.delete(relation)
    if department_id:
        db.add(
            OrganizationRelation(
                tenant_id=tenant_id,
                parent_type="department",
                parent_id=department_id,
                child_type="agent",
                child_id=agent_id,
                relation_type="manages",
                relation_metadata={"automatic": True},
            )
        )


def serialize_agent(item: AIEmployee) -> AIEmployeeRead:
    return AIEmployeeRead(
        id=item.id,
        department_id=item.department_id,
        agent_key=item.agent_key,
        display_name=item.display_name,
        role_title=item.role_title,
        department=item.department,
        status=item.status,
        current_work=item.current_work,
        skills=list(item.skills or []),
        tasks_completed=item.tasks_completed,
        success_rate=item.success_rate,
        monthly_cost_cents=item.monthly_cost_cents,
        autonomy_level=item.autonomy_level,
        permission_codes=list(item.permission_codes or []),
        brain_access=list(item.brain_access or []),
        kpis=dict(item.kpis or {}),
        is_active=item.is_active,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("/operating-team", response_model=OperatingTeamRead)
def get_operating_team(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("agents.view"))],
) -> OperatingTeamRead:
    if access.membership.tenant.slug != "ak-world":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Internal operating team is only available in the AK World workspace")
    return OperatingTeamRead(**operating_team_status(db, access.membership.tenant))


@router.post("/operating-team/bootstrap", response_model=OperatingTeamRead)
def bootstrap_operating_team(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))],
) -> OperatingTeamRead:
    if access.membership.tenant.slug != "ak-world" or not access.user.is_platform_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AK World platform administrator access required")

    ensure_ak_world_operating_team(db, access.membership.tenant)
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="agent.operating_team.reconciled",
        resource_type="ai_employee",
        resource_id=None,
        metadata={
            "agent_count": 5,
            "runtime_mode": "internal_read_only",
            "external_ai_connected": False,
            "outbound_enabled": False,
        },
    )
    db.commit()
    return OperatingTeamRead(**operating_team_status(db, access.membership.tenant))


@router.get("", response_model=list[AIEmployeeRead])
def list_agents(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("agents.view"))],
    department: str | None = Query(default=None, max_length=120),
    agent_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[AIEmployeeRead]:
    stmt = select(AIEmployee).where(AIEmployee.tenant_id == access.membership.tenant_id)
    if department:
        stmt = stmt.where(AIEmployee.department == department)
    if agent_status:
        stmt = stmt.where(AIEmployee.status == agent_status)
    stmt = stmt.order_by(AIEmployee.department.asc(), AIEmployee.display_name.asc())
    return [serialize_agent(item) for item in db.scalars(stmt).all()]


@router.post("", response_model=AIEmployeeRead, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AIEmployeeCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))],
) -> AIEmployeeRead:
    tenant_id = access.membership.tenant_id
    try:
        ensure_quota_available(db, tenant_id=tenant_id, resource="agents")
    except QuotaExceededError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    existing = db.scalar(
        select(AIEmployee).where(AIEmployee.tenant_id == tenant_id, AIEmployee.agent_key == payload.agent_key)
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent key already exists")

    ensure_department(db, tenant_id=tenant_id, department_id=payload.department_id)
    item = AIEmployee(tenant_id=tenant_id, **payload.model_dump())
    db.add(item)
    db.flush()
    sync_department_relation(db, tenant_id=tenant_id, agent_id=item.id, department_id=item.department_id)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="agent.created",
        resource_type="ai_employee",
        resource_id=item.id,
        metadata={"agent_key": item.agent_key, "department": item.department},
    )
    db.commit()
    db.refresh(item)
    return serialize_agent(item)


@router.patch("/{agent_id}", response_model=AIEmployeeRead)
def update_agent(
    agent_id: str,
    payload: AIEmployeeUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("agents.manage"))],
) -> AIEmployeeRead:
    item = db.scalar(
        select(AIEmployee).where(
            AIEmployee.id == agent_id,
            AIEmployee.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="AI employee not found")

    changes = payload.model_dump(exclude_unset=True)
    if "department_id" in changes:
        ensure_department(db, tenant_id=access.membership.tenant_id, department_id=changes["department_id"])
    for field, value in changes.items():
        setattr(item, field, value)
    if "department_id" in payload.model_fields_set:
        sync_department_relation(
            db,
            tenant_id=access.membership.tenant_id,
            agent_id=item.id,
            department_id=item.department_id,
        )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="agent.updated",
        resource_type="ai_employee",
        resource_id=item.id,
        metadata={"fields": sorted(changes), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return serialize_agent(item)
