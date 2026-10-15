from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import ApprovalRequest, JobRun, JobRunEvent, JobSchedule, WorkerHeartbeat
from app.schemas.governance import (
    JobAction,
    JobCreate,
    JobEventRead,
    JobRead,
    RuntimeRead,
    SafeHandlerRead,
    ScheduleAction,
    ScheduleCreate,
    ScheduleRead,
    ScheduleUpdate,
    WorkerHeartbeatRead,
)
from app.services.audit import record_audit_event
from app.services.entitlements import tenant_has_module
from app.services.job_runtime import SAFE_HANDLER_KEYS, USER_CONFIGURABLE_HANDLER_CATALOG, append_job_event
from app.services.queue_broker import RedisQueueBroker

router = APIRouter(prefix="/workspaces/{workspace}/jobs", tags=["jobs"])


def _require_workflow_entitlement(db: DbSession, access: WorkspaceAccess) -> None:
    if access.user.is_platform_admin:
        return
    if not tenant_has_module(db, tenant_id=access.membership.tenant_id, module_key="workflows"):
        raise HTTPException(status_code=403, detail="Current subscription does not include workflow automation")


def serialize_job(item: JobRun) -> JobRead:
    return JobRead(
        id=item.id,
        job_key=item.job_key,
        handler_key=item.handler_key,
        name=item.name,
        status=item.status,
        progress=item.progress,
        owner_type=item.owner_type,
        owner_id=item.owner_id,
        queue_name=item.queue_name,
        idempotency_key=item.idempotency_key,
        requires_approval=item.requires_approval,
        approval_request_id=item.approval_request_id,
        attempt=item.attempt,
        max_attempts=item.max_attempts,
        next_run_at=item.next_run_at,
        started_at=item.started_at,
        completed_at=item.completed_at,
        locked_by=item.locked_by,
        heartbeat_at=item.heartbeat_at,
        error_message=item.error_message,
        result=item.result,
        metadata=item.run_metadata,
        created_at=item.created_at,
    )


def serialize_schedule(item: JobSchedule) -> ScheduleRead:
    return ScheduleRead(
        id=item.id,
        schedule_key=item.schedule_key,
        name=item.name,
        handler_key=item.handler_key,
        queue_name=item.queue_name,
        interval_seconds=item.interval_seconds,
        enabled=item.enabled,
        next_run_at=item.next_run_at,
        last_run_at=item.last_run_at,
        max_attempts=item.max_attempts,
        requires_approval=item.requires_approval,
        metadata=item.job_payload,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get("", response_model=list[JobRead])
def list_jobs(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.view"))]) -> list[JobRead]:
    stmt = select(JobRun).where(JobRun.tenant_id == access.membership.tenant_id).order_by(JobRun.created_at.desc())
    return [serialize_job(item) for item in db.scalars(stmt).all()]


@router.get("/runtime", response_model=RuntimeRead)
def runtime_status(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.view"))]) -> RuntimeRead:
    settings = get_settings()
    broker_ok = False
    detail = "Redis broker is not reachable. Database records remain safe; workers cannot dequeue jobs."
    try:
        broker_ok = RedisQueueBroker(settings.redis_url, settings.queue_prefix).ping()
        if broker_ok:
            detail = "Redis broker is reachable."
    except Exception as exc:
        detail = f"Redis broker unavailable: {exc.__class__.__name__}"
    now = datetime.now(UTC)
    workers = db.scalars(select(WorkerHeartbeat).order_by(WorkerHeartbeat.last_seen_at.desc())).all()
    visible_job_ids = set(db.scalars(select(JobRun.id).where(JobRun.tenant_id == access.membership.tenant_id)).all())
    def seconds_since(value: datetime) -> float:
        normalized = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
        return (now - normalized).total_seconds()
    return RuntimeRead(
        broker_available=broker_ok,
        broker_detail=detail,
        queue_name=settings.default_queue,
        workers=[
            WorkerHeartbeatRead(
                worker_key=item.worker_key,
                queue_name=item.queue_name,
                status=item.status,
                current_job_id=item.current_job_id if item.current_job_id in visible_job_ids else None,
                started_at=item.started_at,
                last_seen_at=item.last_seen_at,
                metadata=item.worker_metadata,
                is_stale=seconds_since(item.last_seen_at) > settings.worker_stale_seconds,
            )
            for item in workers
        ],
    )


@router.get("/handlers", response_model=list[SafeHandlerRead])
def list_safe_handlers(
    access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.view"))],
) -> list[SafeHandlerRead]:
    del access
    return [SafeHandlerRead(**item) for item in USER_CONFIGURABLE_HANDLER_CATALOG]


@router.get("/schedules", response_model=list[ScheduleRead])
def list_schedules(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.view"))]) -> list[ScheduleRead]:
    items = db.scalars(
        select(JobSchedule).where(JobSchedule.tenant_id == access.membership.tenant_id).order_by(JobSchedule.created_at.desc())
    ).all()
    return [serialize_schedule(item) for item in items]


@router.post("/schedules", response_model=ScheduleRead, status_code=status.HTTP_201_CREATED)
def create_schedule(payload: ScheduleCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.manage"))]) -> ScheduleRead:
    schedule_metadata = dict(payload.metadata)
    if schedule_metadata.get("workflow_builder") is True:
        _require_workflow_entitlement(db, access)
        configurable = {entry["handler_key"]: entry for entry in USER_CONFIGURABLE_HANDLER_CATALOG}
        definition = configurable.get(payload.handler_key)
        if definition is None:
            raise HTTPException(status_code=400, detail="Handler is not available to the Workflow Builder")
        focus = schedule_metadata.get("focus")
        allowed_focus = set(definition.get("allowed_focus") or [])
        if allowed_focus and focus not in allowed_focus:
            raise HTTPException(status_code=400, detail="Unsupported workflow evidence focus")
        schedule_metadata.update({"workflow_builder": True, "external_execution": False, "outbound_enabled": False})
    if payload.handler_key.startswith("companion.") or payload.queue_name == "executive-companion-v1":
        raise HTTPException(status_code=400,detail="Use the identity-bound Companion endpoint")
    if payload.handler_key not in SAFE_HANDLER_KEYS:
        raise HTTPException(status_code=400, detail="Handler is not enabled in the controlled worker registry")
    item = JobSchedule(
        tenant_id=access.membership.tenant_id,
        schedule_key=payload.schedule_key,
        name=payload.name,
        handler_key=payload.handler_key,
        queue_name=payload.queue_name,
        interval_seconds=payload.interval_seconds,
        enabled=payload.enabled,
        next_run_at=payload.next_run_at,
        max_attempts=payload.max_attempts,
        requires_approval=payload.requires_approval,
        job_payload=schedule_metadata,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Schedule key already exists in this workspace") from exc
    record_audit_event(db, tenant_id=access.membership.tenant_id, actor_user_id=access.user.id, action="job_schedule.created", resource_type="job_schedule", resource_id=item.id, metadata={"schedule_key": item.schedule_key})
    db.commit(); db.refresh(item)
    return serialize_schedule(item)


@router.patch("/schedules/{schedule_id}", response_model=ScheduleRead)
def update_schedule(
    schedule_id: str,
    payload: ScheduleUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.manage"))],
) -> ScheduleRead:
    item = db.scalar(
        select(JobSchedule).where(
            JobSchedule.id == schedule_id,
            JobSchedule.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if (item.job_payload or {}).get("workflow_builder") is not True:
        raise HTTPException(status_code=409, detail="System-managed schedules cannot be edited from the workflow builder")
    _require_workflow_entitlement(db, access)
    if item.handler_key not in {entry["handler_key"] for entry in USER_CONFIGURABLE_HANDLER_CATALOG}:
        raise HTTPException(status_code=409, detail="System-managed schedules cannot be edited from the workflow builder")

    if payload.name is not None:
        item.name = payload.name
    if payload.interval_seconds is not None:
        item.interval_seconds = payload.interval_seconds
    if payload.enabled is not None:
        item.enabled = payload.enabled
    if payload.requires_approval is not None:
        item.requires_approval = payload.requires_approval
    if payload.max_attempts is not None:
        item.max_attempts = payload.max_attempts
    if payload.metadata is not None:
        definition = next((entry for entry in USER_CONFIGURABLE_HANDLER_CATALOG if entry["handler_key"] == item.handler_key), None)
        allowed_focus = set(definition.get("allowed_focus") or []) if definition else set()
        focus = payload.metadata.get("focus")
        if allowed_focus and focus not in allowed_focus:
            raise HTTPException(status_code=400, detail="Unsupported workflow evidence focus")
        item.job_payload = {
            **payload.metadata,
            "workflow_builder": True,
            "external_execution": False,
            "outbound_enabled": False,
        }

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="job_schedule.updated",
        resource_type="job_schedule",
        resource_id=item.id,
        metadata={
            "schedule_key": item.schedule_key,
            "enabled": item.enabled,
            "requires_approval": item.requires_approval,
            "interval_seconds": item.interval_seconds,
        },
    )
    db.commit()
    db.refresh(item)
    return serialize_schedule(item)


@router.post("/schedules/{schedule_id}/action", response_model=ScheduleRead)
def act_on_schedule(schedule_id: str, payload: ScheduleAction, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.manage"))]) -> ScheduleRead:
    item = db.scalar(select(JobSchedule).where(JobSchedule.id == schedule_id, JobSchedule.tenant_id == access.membership.tenant_id))
    if item is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    if (item.job_payload or {}).get("workflow_builder") is True:
        _require_workflow_entitlement(db, access)
    if payload.action == "enable": item.enabled = True
    elif payload.action == "disable": item.enabled = False
    elif payload.action == "run_now": item.next_run_at = datetime.now(UTC); item.enabled = True
    record_audit_event(db, tenant_id=access.membership.tenant_id, actor_user_id=access.user.id, action=f"job_schedule.{payload.action}", resource_type="job_schedule", resource_id=item.id)
    db.commit(); db.refresh(item)
    return serialize_schedule(item)


@router.get("/{job_id}/events", response_model=list[JobEventRead])
def list_job_events(job_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.view"))]) -> list[JobEventRead]:
    job = db.scalar(select(JobRun).where(JobRun.id == job_id, JobRun.tenant_id == access.membership.tenant_id))
    if job is None:
        raise HTTPException(status_code=404, detail="Job run not found")
    events = db.scalars(select(JobRunEvent).where(JobRunEvent.job_run_id == job.id).order_by(JobRunEvent.created_at.asc())).all()
    return [JobEventRead(id=e.id, event_type=e.event_type, level=e.level, message=e.message, progress=e.progress, evidence=e.evidence, created_at=e.created_at) for e in events]


@router.post("", response_model=JobRead, status_code=status.HTTP_201_CREATED)
def create_job(payload: JobCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.manage"))]) -> JobRead:
    if payload.handler_key.startswith("companion.") or payload.queue_name == "executive-companion-v1":
        raise HTTPException(status_code=400,detail="Use the identity-bound Companion endpoint")
    if payload.handler_key not in SAFE_HANDLER_KEYS:
        raise HTTPException(status_code=400, detail="Handler is not enabled in the controlled worker registry")
    if payload.idempotency_key:
        existing = db.scalar(select(JobRun).where(JobRun.tenant_id == access.membership.tenant_id, JobRun.idempotency_key == payload.idempotency_key))
        if existing:
            raise HTTPException(status_code=409, detail={"message": "Idempotency key already used", "job_id": existing.id})
    now = datetime.now(UTC)
    approval = None
    if payload.requires_approval:
        approval = ApprovalRequest(
            tenant_id=access.membership.tenant_id,
            requested_by_user_id=access.user.id,
            action_type="job.execute",
            risk_level="P3",
            status="pending",
            title=f"Approve controlled job: {payload.name}",
            summary="This internal job is held until an authorized human approves execution.",
            evidence={"handler_key": payload.handler_key, "job_key": payload.job_key, "external_execution": False},
            required_permission="jobs.manage",
        )
        db.add(approval); db.flush()
    if approval:
        job_status = "waiting_approval"
    elif payload.next_run_at and payload.next_run_at > now:
        job_status = "scheduled"
    else:
        job_status = "queued"
    item = JobRun(
        tenant_id=access.membership.tenant_id,
        job_key=payload.job_key,
        handler_key=payload.handler_key,
        name=payload.name,
        status=job_status,
        progress=0,
        owner_type=payload.owner_type,
        owner_id=payload.owner_id,
        queue_name=payload.queue_name,
        idempotency_key=payload.idempotency_key,
        requires_approval=payload.requires_approval,
        approval_request_id=approval.id if approval else None,
        max_attempts=payload.max_attempts,
        next_run_at=payload.next_run_at,
        run_metadata=payload.metadata,
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Idempotency key already used") from exc
    append_job_event(db, item, event_type="created", message=f"Job created in {job_status} state.", evidence={"handler_key": item.handler_key})
    record_audit_event(db, tenant_id=access.membership.tenant_id, actor_user_id=access.user.id, action="job.created", resource_type="job_run", resource_id=item.id, metadata={"job_key": item.job_key, "handler_key": item.handler_key, "status": item.status})
    db.commit(); db.refresh(item)
    return serialize_job(item)


@router.post("/{job_id}/action", response_model=JobRead)
def act_on_job(job_id: str, payload: JobAction, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("jobs.manage"))]) -> JobRead:
    item = db.scalar(select(JobRun).where(JobRun.id == job_id, JobRun.tenant_id == access.membership.tenant_id))
    if item is None:
        raise HTTPException(status_code=404, detail="Job run not found")
    now = datetime.now(UTC); action = payload.action
    if action == "start":
        if item.status not in {"queued", "scheduled", "paused"}: raise HTTPException(status_code=409, detail="Only queued, scheduled or paused jobs can start")
        item.status = "running"; item.started_at = item.started_at or now; item.completed_at = None
        item.locked_by = f"manual:{access.user.id}"; item.locked_at = now; item.heartbeat_at = now
    elif action == "pause":
        if item.status not in {"running", "queued", "scheduled"}: raise HTTPException(status_code=409, detail="Only active jobs can pause")
        item.status = "paused"
    elif action == "retry":
        if item.status not in {"failed", "cancelled"}: raise HTTPException(status_code=409, detail="Only failed or cancelled jobs can retry")
        if item.attempt >= item.max_attempts: raise HTTPException(status_code=409, detail="Maximum retry attempts reached")
        item.attempt += 1; item.status = "queued"; item.progress = 0; item.error_message = None; item.started_at = None; item.completed_at = None; item.next_run_at = now; item.last_enqueued_at = None
    elif action == "complete":
        if item.status not in {"running", "paused"}: raise HTTPException(status_code=409, detail="Only active jobs can complete")
        item.status = "completed"; item.progress = 100; item.completed_at = now
    elif action == "fail":
        if item.status not in {"running", "paused", "queued", "scheduled"}: raise HTTPException(status_code=409, detail="This job cannot be marked failed")
        item.status = "failed"; item.error_message = payload.note or "Marked failed by an authorized user"; item.completed_at = now
    elif action == "cancel":
        if item.status in {"completed", "cancelled"}: raise HTTPException(status_code=409, detail="Completed or cancelled jobs cannot cancel")
        item.status = "cancelled"; item.completed_at = now
    append_job_event(db, item, event_type=f"manual_{action}", message=payload.note or f"Authorized user performed {action}.", level="warning" if action in {"fail", "cancel"} else "info")
    record_audit_event(db, tenant_id=access.membership.tenant_id, actor_user_id=access.user.id, action=f"job.{action}", resource_type="job_run", resource_id=item.id, metadata={"note": payload.note or "", "status": item.status})
    db.commit(); db.refresh(item)
    return serialize_job(item)

