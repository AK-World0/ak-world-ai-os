from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import ApprovalRequest, DeviceCommand, JobRun
from app.schemas.governance import ApprovalCreate, ApprovalDecision, ApprovalRead
from app.services.audit import record_audit_event
from app.services.device_commands import attempt_dispatch_device_command
from app.services.job_runtime import append_job_event

router = APIRouter(prefix="/workspaces/{workspace}/approvals", tags=["approvals"])


def serialize_approval(item: ApprovalRequest) -> ApprovalRead:
    return ApprovalRead(
        id=item.id,
        action_type=item.action_type,
        risk_level=item.risk_level,
        status=item.status,
        title=item.title,
        summary=item.summary,
        evidence=item.evidence,
        required_permission=item.required_permission,
        requested_by_user_id=item.requested_by_user_id,
        requested_by_agent_id=item.requested_by_agent_id,
        resolved_by_user_id=item.resolved_by_user_id,
        resolution_note=item.resolution_note,
        created_at=item.created_at,
        resolved_at=item.resolved_at,
    )


@router.get("", response_model=list[ApprovalRead])
def list_approvals(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("approvals.view"))],
) -> list[ApprovalRead]:
    stmt = (
        select(ApprovalRequest)
        .where(ApprovalRequest.tenant_id == access.membership.tenant_id)
        .order_by(ApprovalRequest.created_at.desc())
    )
    return [serialize_approval(item) for item in db.scalars(stmt).all()]


@router.post("", response_model=ApprovalRead, status_code=status.HTTP_201_CREATED)
def create_approval(
    payload: ApprovalCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("approvals.manage"))],
) -> ApprovalRead:
    item = ApprovalRequest(
        tenant_id=access.membership.tenant_id,
        requested_by_user_id=access.user.id,
        requested_by_agent_id=payload.requested_by_agent_id,
        action_type=payload.action_type,
        risk_level=payload.risk_level,
        status="pending",
        title=payload.title,
        summary=payload.summary,
        evidence=payload.evidence,
        required_permission=payload.required_permission,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="approval.created",
        resource_type="approval",
        resource_id=item.id,
        metadata={"risk_level": item.risk_level, "action_type": item.action_type},
    )
    db.commit()
    db.refresh(item)
    return serialize_approval(item)


@router.post("/{approval_id}/decision", response_model=ApprovalRead)
def decide_approval(
    approval_id: str,
    payload: ApprovalDecision,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("approvals.manage"))],
) -> ApprovalRead:
    item = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if item.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approval request is already resolved",
        )
    if (
        item.required_permission
        and not access.user.is_platform_admin
        and item.required_permission not in access.permission_codes
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Approval requires permission: {item.required_permission}",
        )

    item.status = payload.decision
    item.resolved_by_user_id = access.user.id
    item.resolution_note = payload.note
    item.resolved_at = datetime.now(UTC)
    linked_jobs = db.scalars(
        select(JobRun).where(
            JobRun.tenant_id == access.membership.tenant_id,
            JobRun.approval_request_id == item.id,
        )
    ).all()
    for job in linked_jobs:
        if payload.decision == "approved" and job.status == "waiting_approval":
            job.status = "queued"
            job.next_run_at = datetime.now(UTC)
            job.last_enqueued_at = None
            append_job_event(
                db,
                job,
                event_type="approval_granted",
                message="Human approval granted; job released to queue.",
            )
        elif payload.decision == "rejected" and job.status == "waiting_approval":
            job.status = "cancelled"
            job.completed_at = datetime.now(UTC)
            append_job_event(
                db,
                job,
                event_type="approval_rejected",
                level="warning",
                message="Human approval rejected; job cancelled.",
            )

    linked_commands = db.scalars(
        select(DeviceCommand).where(
            DeviceCommand.tenant_id == access.membership.tenant_id,
            DeviceCommand.approval_request_id == item.id,
        )
    ).all()
    for command in linked_commands:
        if payload.decision == "approved" and command.status == "waiting_approval":
            command.status = "queued"
            command.error_message = None
            record_audit_event(
                db,
                tenant_id=access.membership.tenant_id,
                actor_user_id=access.user.id,
                action="device.command.approval_granted",
                resource_type="device_command",
                resource_id=command.id,
                metadata={"approval_request_id": item.id},
            )
        elif payload.decision == "rejected" and command.status == "waiting_approval":
            command.status = "cancelled"
            command.completed_at = datetime.now(UTC)
            command.error_message = "Human approval rejected."
            record_audit_event(
                db,
                tenant_id=access.membership.tenant_id,
                actor_user_id=access.user.id,
                action="device.command.approval_rejected",
                resource_type="device_command",
                resource_id=command.id,
                outcome="warning",
                metadata={"approval_request_id": item.id},
            )

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action=f"approval.{payload.decision}",
        resource_type="approval",
        resource_id=item.id,
        metadata={
            "note": payload.note or "",
            "linked_job_ids": [job.id for job in linked_jobs],
            "linked_device_command_ids": [command.id for command in linked_commands],
        },
    )
    db.commit()

    for command in linked_commands:
        if payload.decision == "approved" and command.status == "queued":
            attempt_dispatch_device_command(db, command)
    if linked_commands:
        db.commit()

    db.refresh(item)
    return serialize_approval(item)
