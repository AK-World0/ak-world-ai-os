from __future__ import annotations

from collections import Counter
import hashlib
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import BuilderArtifact, BuilderProject, BuilderRevision, JobRun
from app.schemas.builders import (
    BuilderArtifactRead,
    BuilderCapabilityRead,
    BuilderGenerationCreate,
    BuilderGenerationRead,
    BuilderProjectCreate,
    BuilderProjectRead,
    BuilderProjectUpdate,
    BuilderRevisionRead,
)
from app.services.audit import record_audit_event
from app.services.brain_storage import BrainStorageError, get_brain_storage
from app.services.builder_runtime import (
    BUILDER_GENERATION_MODE,
    BuilderRuntimeError,
    builder_module_key,
    create_generation_job,
    ensure_builder_runtime_enabled,
    validate_linked_project,
)
from app.services.entitlements import tenant_has_module


router = APIRouter(prefix="/workspaces/{workspace}/builders", tags=["builders"])


def _require_builder_entitlement(
    db: DbSession,
    access: WorkspaceAccess,
    builder_kind: str,
) -> None:
    module_key = builder_module_key(builder_kind)
    if not tenant_has_module(
        db,
        tenant_id=access.membership.tenant_id,
        module_key=module_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{builder_kind.title()} Builder is not included in the active plan",
        )


def _require_runtime() -> None:
    try:
        ensure_builder_runtime_enabled()
    except BuilderRuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


def _project_read(
    item: BuilderProject,
    *,
    revision_count: int = 0,
    artifact_count: int = 0,
) -> BuilderProjectRead:
    return BuilderProjectRead(
        id=item.id,
        linked_project_id=item.linked_project_id,
        project_key=item.project_key,
        builder_kind=item.builder_kind,
        title=item.title,
        brief=item.brief,
        status=item.status,
        framework=item.framework,
        target_platform=item.target_platform,
        data_classification=item.data_classification,
        current_revision_number=item.current_revision_number,
        settings=dict(item.builder_settings or {}),
        metadata=dict(item.project_metadata or {}),
        revision_count=revision_count,
        artifact_count=artifact_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _revision_read(item: BuilderRevision) -> BuilderRevisionRead:
    return BuilderRevisionRead(
        id=item.id,
        builder_project_id=item.builder_project_id,
        job_run_id=item.job_run_id,
        ai_execution_id=item.ai_execution_id,
        revision_number=item.revision_number,
        status=item.status,
        generation_mode=item.generation_mode,
        request_text=item.request_text,
        specification=dict(item.specification or {}),
        architecture=dict(item.architecture or {}),
        file_manifest=list(item.file_manifest or []),
        artifact_count=item.artifact_count,
        total_bytes=item.total_bytes,
        error_message=item.error_message,
        metadata=dict(item.revision_metadata or {}),
        created_at=item.created_at,
        completed_at=item.completed_at,
    )


def _artifact_read(item: BuilderArtifact) -> BuilderArtifactRead:
    return BuilderArtifactRead(
        id=item.id,
        builder_project_id=item.builder_project_id,
        builder_revision_id=item.builder_revision_id,
        artifact_key=item.artifact_key,
        artifact_type=item.artifact_type,
        name=item.name,
        content_type=item.content_type,
        byte_size=item.byte_size,
        checksum=item.checksum,
        status=item.status,
        metadata=dict(item.artifact_metadata or {}),
        created_at=item.created_at,
    )


def _get_project(
    db: DbSession,
    *,
    tenant_id: str,
    builder_kind: str,
    project_id: str,
) -> BuilderProject:
    item = db.scalar(
        select(BuilderProject).where(
            BuilderProject.id == project_id,
            BuilderProject.tenant_id == tenant_id,
            BuilderProject.builder_kind == builder_kind,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Builder project not found")
    return item


@router.get("/{builder_kind}/capabilities", response_model=BuilderCapabilityRead)
def builder_capabilities(
    builder_kind: Literal["website", "software"],
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> BuilderCapabilityRead:
    _require_builder_entitlement(db, access, builder_kind)
    settings = get_settings()
    return BuilderCapabilityRead(
        runtime_enabled=settings.builder_runtime_enabled,
        ai_generation_enabled=settings.builder_ai_generation_enabled,
        builder_kind=builder_kind,
        module_key=builder_module_key(builder_kind),
        allowed_generation_mode=BUILDER_GENERATION_MODE,
        generated_source_enabled=False,
        preview_execution_enabled=False,
        repository_write_enabled=False,
        deployment_enabled=False,
        artifact_storage_backend=settings.brain_storage_backend,
        artifact_storage_private=True,
        sensitive_inputs_allowed=False,
        max_projects_per_tenant=settings.builder_max_projects_per_tenant,
        max_revisions_per_project=settings.builder_max_revisions_per_project,
        max_brief_characters=settings.builder_max_brief_characters,
        max_artifact_bytes=settings.builder_max_artifact_bytes,
        external_actions=False,
    )


@router.get("/{builder_kind}/projects", response_model=list[BuilderProjectRead])
def list_builder_projects(
    builder_kind: Literal["website", "software"],
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
    project_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[BuilderProjectRead]:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id

    stmt = select(BuilderProject).where(
        BuilderProject.tenant_id == tenant_id,
        BuilderProject.builder_kind == builder_kind,
    )
    if project_status:
        stmt = stmt.where(BuilderProject.status == project_status)
    projects = list(db.scalars(stmt.order_by(BuilderProject.updated_at.desc())).all())

    revision_counts = Counter(
        project_id
        for project_id, in db.execute(
            select(BuilderRevision.builder_project_id).where(
                BuilderRevision.tenant_id == tenant_id,
                BuilderRevision.builder_project_id.in_([item.id for item in projects] or [""]),
            )
        ).all()
    )
    artifact_counts = Counter(
        project_id
        for project_id, in db.execute(
            select(BuilderArtifact.builder_project_id).where(
                BuilderArtifact.tenant_id == tenant_id,
                BuilderArtifact.builder_project_id.in_([item.id for item in projects] or [""]),
            )
        ).all()
    )
    return [
        _project_read(
            item,
            revision_count=revision_counts[item.id],
            artifact_count=artifact_counts[item.id],
        )
        for item in projects
    ]


@router.post(
    "/{builder_kind}/projects",
    response_model=BuilderProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_builder_project(
    builder_kind: Literal["website", "software"],
    payload: BuilderProjectCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> BuilderProjectRead:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    settings = get_settings()
    tenant_id = access.membership.tenant_id
    if len(payload.brief) > settings.builder_max_brief_characters:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Builder brief exceeds the configured workspace limit",
        )

    count = int(
        db.scalar(
            select(func.count())
            .select_from(BuilderProject)
            .where(
                BuilderProject.tenant_id == tenant_id,
                BuilderProject.status != "archived",
            )
        )
        or 0
    )
    if count >= settings.builder_max_projects_per_tenant:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Builder project limit reached for this workspace",
        )

    existing = db.scalar(
        select(BuilderProject).where(
            BuilderProject.tenant_id == tenant_id,
            BuilderProject.project_key == payload.project_key,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Builder project key already exists")

    try:
        validate_linked_project(
            db,
            tenant_id=tenant_id,
            linked_project_id=payload.linked_project_id,
        )
    except BuilderRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    item = BuilderProject(
        tenant_id=tenant_id,
        linked_project_id=payload.linked_project_id,
        created_by_user_id=access.user.id,
        project_key=payload.project_key,
        builder_kind=builder_kind,
        title=payload.title,
        brief=payload.brief,
        status="draft",
        framework=payload.framework,
        target_platform=payload.target_platform,
        data_classification=payload.data_classification,
        builder_settings=dict(payload.settings or {}),
        project_metadata={
            **dict(payload.metadata or {}),
            "runtime_foundation": "builder-blueprint-v1",
            "data_classification": payload.data_classification,
            "source_code_generation": False,
            "repository_write": False,
            "preview_execution": False,
            "deployment": False,
            "external_actions": False,
        },
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="builder.project.created",
        resource_type="builder_project",
        resource_id=item.id,
        metadata={
            "builder_kind": builder_kind,
            "project_key": item.project_key,
            "data_classification": item.data_classification,
            "source_code_generation": False,
            "deployment": False,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(item)
    return _project_read(item)


@router.get("/{builder_kind}/projects/{project_id}", response_model=BuilderProjectRead)
def get_builder_project(
    builder_kind: Literal["website", "software"],
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> BuilderProjectRead:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id
    item = _get_project(db, tenant_id=tenant_id, builder_kind=builder_kind, project_id=project_id)
    revision_count = int(
        db.scalar(
            select(func.count())
            .select_from(BuilderRevision)
            .where(
                BuilderRevision.tenant_id == tenant_id,
                BuilderRevision.builder_project_id == item.id,
            )
        )
        or 0
    )
    artifact_count = int(
        db.scalar(
            select(func.count())
            .select_from(BuilderArtifact)
            .where(
                BuilderArtifact.tenant_id == tenant_id,
                BuilderArtifact.builder_project_id == item.id,
            )
        )
        or 0
    )
    return _project_read(item, revision_count=revision_count, artifact_count=artifact_count)


@router.patch("/{builder_kind}/projects/{project_id}", response_model=BuilderProjectRead)
def update_builder_project(
    builder_kind: Literal["website", "software"],
    project_id: str,
    payload: BuilderProjectUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> BuilderProjectRead:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id
    item = _get_project(db, tenant_id=tenant_id, builder_kind=builder_kind, project_id=project_id)

    changes = payload.model_dump(exclude_unset=True)
    if "linked_project_id" in changes:
        try:
            validate_linked_project(
                db,
                tenant_id=tenant_id,
                linked_project_id=changes["linked_project_id"],
            )
        except BuilderRuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if "settings" in changes:
        item.builder_settings = dict(changes.pop("settings") or {})
    if "metadata" in changes:
        item.project_metadata = {
            **(item.project_metadata or {}),
            **dict(changes.pop("metadata") or {}),
        }
    for field, value in changes.items():
        setattr(item, field, value)

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="builder.project.updated",
        resource_type="builder_project",
        resource_id=item.id,
        metadata={
            "builder_kind": builder_kind,
            "fields": sorted(payload.model_fields_set),
            "status": item.status,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(item)
    return _project_read(item)


@router.post(
    "/{builder_kind}/projects/{project_id}/generate",
    response_model=BuilderGenerationRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def generate_builder_project(
    builder_kind: Literal["website", "software"],
    project_id: str,
    payload: BuilderGenerationCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> BuilderGenerationRead:
    _require_builder_entitlement(db, access, builder_kind)
    tenant_id = access.membership.tenant_id
    item = _get_project(db, tenant_id=tenant_id, builder_kind=builder_kind, project_id=project_id)

    try:
        revision, job = create_generation_job(
            db,
            project=item,
            actor_user_id=access.user.id,
            instruction=payload.instruction,
            idempotency_key=payload.idempotency_key,
        )
    except BuilderRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="builder.blueprint.queued",
        resource_type="builder_revision",
        resource_id=revision.id,
        metadata={
            "builder_project_id": item.id,
            "builder_kind": builder_kind,
            "revision_number": revision.revision_number,
            "job_run_id": job.id,
            "source_code_generation": False,
            "repository_write": False,
            "preview_execution": False,
            "deployment": False,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(item)
    db.refresh(revision)
    db.refresh(job)
    return BuilderGenerationRead(
        project=_project_read(item),
        revision=_revision_read(revision),
        job_id=job.id,
        job_status=job.status,
    )


@router.get(
    "/{builder_kind}/projects/{project_id}/revisions",
    response_model=list[BuilderRevisionRead],
)
def list_builder_revisions(
    builder_kind: Literal["website", "software"],
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[BuilderRevisionRead]:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id
    _get_project(db, tenant_id=tenant_id, builder_kind=builder_kind, project_id=project_id)
    items = db.scalars(
        select(BuilderRevision)
        .where(
            BuilderRevision.tenant_id == tenant_id,
            BuilderRevision.builder_project_id == project_id,
        )
        .order_by(BuilderRevision.revision_number.desc())
    ).all()
    return [_revision_read(item) for item in items]


@router.get(
    "/{builder_kind}/projects/{project_id}/artifacts",
    response_model=list[BuilderArtifactRead],
)
def list_builder_artifacts(
    builder_kind: Literal["website", "software"],
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[BuilderArtifactRead]:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id
    _get_project(db, tenant_id=tenant_id, builder_kind=builder_kind, project_id=project_id)
    items = db.scalars(
        select(BuilderArtifact)
        .where(
            BuilderArtifact.tenant_id == tenant_id,
            BuilderArtifact.builder_project_id == project_id,
        )
        .order_by(BuilderArtifact.created_at.desc())
    ).all()
    return [_artifact_read(item) for item in items]


@router.get("/{builder_kind}/artifacts/{artifact_id}/download")
def download_builder_artifact(
    builder_kind: Literal["website", "software"],
    artifact_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> Response:
    _require_builder_entitlement(db, access, builder_kind)
    _require_runtime()
    tenant_id = access.membership.tenant_id
    artifact = db.scalar(
        select(BuilderArtifact)
        .join(BuilderProject, BuilderProject.id == BuilderArtifact.builder_project_id)
        .where(
            BuilderArtifact.id == artifact_id,
            BuilderArtifact.tenant_id == tenant_id,
            BuilderProject.tenant_id == tenant_id,
            BuilderProject.builder_kind == builder_kind,
            BuilderArtifact.status == "ready",
        )
    )
    if artifact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Builder artifact not found")

    try:
        payload = get_brain_storage().get_bytes(artifact.storage_path)
    except BrainStorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    if hashlib.sha256(payload).hexdigest() != artifact.checksum:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Builder artifact checksum verification failed",
        )

    safe_name = artifact.name.replace('"', "")
    return Response(
        content=payload,
        media_type=artifact.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
