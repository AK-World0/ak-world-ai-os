from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    ApprovalRequest,
    MediaArtifact,
    MediaProductionPackage,
    MediaProject,
    MediaRenderRequest,
)
from app.schemas.media_runtime import (
    MediaArtifactRead,
    MediaCapabilitiesRead,
    MediaGenerateRead,
    MediaGenerateRequest,
    MediaProductionPackageRead,
    MediaProjectCreate,
    MediaProjectRead,
    MediaRenderRequestCreate,
    MediaRenderRequestRead,
)
from app.services.audit import record_audit_event
from app.services.brain_storage import get_brain_storage
from app.services.entitlements import tenant_has_module
from app.services.media_runtime import (
    MEDIA_GENERATION_MODE,
    MediaRuntimeError,
    create_production_generation_job,
    ensure_media_runtime_enabled,
    sync_render_request_status,
    validate_linked_project,
)


video_router = APIRouter(prefix="/workspaces/{workspace}/video", tags=["video"])
voice_router = APIRouter(prefix="/workspaces/{workspace}/voice", tags=["voice"])
media_router = APIRouter(prefix="/workspaces/{workspace}/media", tags=["media"])


def _require_module(
    db: DbSession,
    access: WorkspaceAccess,
    module_key: str,
) -> None:
    if access.user.is_platform_admin:
        return
    if not tenant_has_module(
        db,
        tenant_id=access.membership.tenant_id,
        module_key=module_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Current subscription does not include this Video and Voice capability",
        )


def _serialize_project(item: MediaProject) -> MediaProjectRead:
    return MediaProjectRead(
        id=item.id,
        linked_project_id=item.linked_project_id,
        created_by_user_id=item.created_by_user_id,
        project_key=item.project_key,
        media_kind=item.media_kind,
        name=item.name,
        objective=item.objective,
        status=item.status,
        format=item.format,
        target_duration_seconds=item.target_duration_seconds,
        data_classification=item.data_classification,
        settings=dict(item.project_settings or {}),
        metadata=dict(item.project_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _serialize_package(item: MediaProductionPackage) -> MediaProductionPackageRead:
    return MediaProductionPackageRead(
        id=item.id,
        media_project_id=item.media_project_id,
        created_by_user_id=item.created_by_user_id,
        job_run_id=item.job_run_id,
        ai_execution_id=item.ai_execution_id,
        package_key=item.package_key,
        title=item.title,
        brief=item.brief,
        status=item.status,
        generation_mode=item.generation_mode,
        structured_package=dict(item.structured_package or {}),
        error_message=item.error_message,
        metadata=dict(item.package_metadata or {}),
        created_at=item.created_at,
        completed_at=item.completed_at,
    )


def _serialize_artifact(item: MediaArtifact) -> MediaArtifactRead:
    return MediaArtifactRead(
        id=item.id,
        media_project_id=item.media_project_id,
        production_package_id=item.production_package_id,
        artifact_key=item.artifact_key,
        asset_type=item.asset_type,
        name=item.name,
        content_type=item.content_type,
        byte_size=item.byte_size,
        checksum=item.checksum,
        status=item.status,
        metadata=dict(item.artifact_metadata or {}),
        created_at=item.created_at,
    )


def _serialize_render_request(item: MediaRenderRequest) -> MediaRenderRequestRead:
    return MediaRenderRequestRead(
        id=item.id,
        media_project_id=item.media_project_id,
        production_package_id=item.production_package_id,
        requested_by_user_id=item.requested_by_user_id,
        approval_request_id=item.approval_request_id,
        request_type=item.request_type,
        status=item.status,
        execution_mode=item.execution_mode,
        payload_summary=item.payload_summary,
        execution_enabled=item.execution_enabled,
        metadata=dict(item.request_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _capabilities(media_kind: str) -> MediaCapabilitiesRead:
    settings = get_settings()
    return MediaCapabilitiesRead(
        media_kind=media_kind,
        runtime_enabled=settings.media_runtime_enabled,
        ai_generation_enabled=settings.media_ai_generation_enabled,
        production_package_generation=settings.media_ai_generation_enabled,
        private_artifact_storage=True,
        render_execution_enabled=False,
        voice_synthesis_enabled=False,
        transcription_enabled=False,
        voice_cloning_enabled=False,
        real_person_impersonation_enabled=False,
        web_search_enabled=False,
        external_upload_enabled=False,
        publishing_enabled=False,
        human_approval_required_before_execution=True,
        generation_mode=MEDIA_GENERATION_MODE,
    )


def _list_projects(
    db: DbSession,
    access: WorkspaceAccess,
    media_kind: str,
    module_key: str,
) -> list[MediaProjectRead]:
    ensure_media_runtime_enabled()
    _require_module(db, access, module_key)
    items = db.scalars(
        select(MediaProject)
        .where(
            MediaProject.tenant_id == access.membership.tenant_id,
            MediaProject.media_kind == media_kind,
        )
        .order_by(MediaProject.created_at.desc())
    ).all()
    return [_serialize_project(item) for item in items]


def _create_project(
    payload: MediaProjectCreate,
    db: DbSession,
    access: WorkspaceAccess,
    media_kind: str,
    module_key: str,
) -> MediaProjectRead:
    ensure_media_runtime_enabled()
    _require_module(db, access, module_key)
    settings = get_settings()

    count = int(
        db.scalar(
            select(func.count())
            .select_from(MediaProject)
            .where(
                MediaProject.tenant_id == access.membership.tenant_id,
                MediaProject.media_kind == media_kind,
            )
        )
        or 0
    )
    if count >= settings.media_max_projects_per_tenant:
        raise HTTPException(status_code=409, detail="Media project limit reached")

    try:
        validate_linked_project(
            db,
            tenant_id=access.membership.tenant_id,
            linked_project_id=payload.linked_project_id,
        )
    except MediaRuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    item = MediaProject(
        tenant_id=access.membership.tenant_id,
        linked_project_id=payload.linked_project_id,
        created_by_user_id=access.user.id,
        project_key=payload.project_key,
        media_kind=media_kind,
        name=payload.name,
        objective=payload.objective,
        status="draft",
        format=payload.format,
        target_duration_seconds=payload.target_duration_seconds,
        data_classification=payload.data_classification,
        project_settings={
            **payload.settings,
            "controlled_media_runtime": True,
            "human_approval_required": True,
        },
        project_metadata={
            **payload.metadata,
            "video_generation": False,
            "audio_generation": False,
            "voice_synthesis": False,
            "transcription": False,
            "voice_cloning": False,
            "real_person_impersonation": False,
            "render_execution": False,
            "external_upload": False,
            "publishing": False,
            "external_actions": False,
        },
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Project key already exists in this workspace",
        ) from exc

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="media.project.created",
        resource_type="media_project",
        resource_id=item.id,
        metadata={
            "media_kind": media_kind,
            "project_key": item.project_key,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(item)
    return _serialize_project(item)


def _get_project(
    project_id: str,
    db: DbSession,
    access: WorkspaceAccess,
    media_kind: str,
    module_key: str,
) -> MediaProject:
    ensure_media_runtime_enabled()
    _require_module(db, access, module_key)
    item = db.scalar(
        select(MediaProject).where(
            MediaProject.id == project_id,
            MediaProject.tenant_id == access.membership.tenant_id,
            MediaProject.media_kind == media_kind,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Media project not found")
    return item


def _generate(
    project_id: str,
    payload: MediaGenerateRequest,
    db: DbSession,
    access: WorkspaceAccess,
    media_kind: str,
    module_key: str,
) -> MediaGenerateRead:
    project = _get_project(project_id, db, access, media_kind, module_key)
    try:
        package, job = create_production_generation_job(
            db,
            project=project,
            actor_user_id=access.user.id,
            package_key=payload.package_key,
            title=payload.title,
            brief=payload.brief,
            instruction=payload.instruction,
            idempotency_key=payload.idempotency_key,
            metadata=payload.metadata,
        )
    except MediaRuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="media.production_package.queued",
        resource_type="media_production_package",
        resource_id=package.id,
        metadata={
            "media_project_id": project.id,
            "media_kind": project.media_kind,
            "job_id": job.id,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(package)
    db.refresh(job)

    return MediaGenerateRead(
        media_project_id=project.id,
        production_package_id=package.id,
        job_id=job.id,
        status=job.status,
        generation_mode=package.generation_mode,
        execution_boundary={
            "video_generation": False,
            "audio_generation": False,
            "voice_synthesis": False,
            "transcription": False,
            "voice_cloning": False,
            "render_execution": False,
            "external_upload": False,
            "publishing": False,
        },
    )


@video_router.get("/capabilities", response_model=MediaCapabilitiesRead)
def video_capabilities(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MediaCapabilitiesRead:
    _require_module(db, access, "video_api")
    return _capabilities("video")


@voice_router.get("/capabilities", response_model=MediaCapabilitiesRead)
def voice_capabilities(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MediaCapabilitiesRead:
    _require_module(db, access, "voice_api")
    return _capabilities("voice")


@video_router.get("/projects", response_model=list[MediaProjectRead])
def list_video_projects(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MediaProjectRead]:
    return _list_projects(db, access, "video", "video_api")


@voice_router.get("/projects", response_model=list[MediaProjectRead])
def list_voice_projects(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MediaProjectRead]:
    return _list_projects(db, access, "voice", "voice_api")


@video_router.post("/projects", response_model=MediaProjectRead, status_code=status.HTTP_201_CREATED)
def create_video_project(
    payload: MediaProjectCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MediaProjectRead:
    return _create_project(payload, db, access, "video", "video_api")


@voice_router.post("/projects", response_model=MediaProjectRead, status_code=status.HTTP_201_CREATED)
def create_voice_project(
    payload: MediaProjectCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MediaProjectRead:
    return _create_project(payload, db, access, "voice", "voice_api")


@video_router.get("/projects/{project_id}", response_model=MediaProjectRead)
def get_video_project(
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MediaProjectRead:
    return _serialize_project(_get_project(project_id, db, access, "video", "video_api"))


@voice_router.get("/projects/{project_id}", response_model=MediaProjectRead)
def get_voice_project(
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MediaProjectRead:
    return _serialize_project(_get_project(project_id, db, access, "voice", "voice_api"))


@video_router.post("/projects/{project_id}/generate", response_model=MediaGenerateRead, status_code=status.HTTP_202_ACCEPTED)
def generate_video_package(
    project_id: str,
    payload: MediaGenerateRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MediaGenerateRead:
    return _generate(project_id, payload, db, access, "video", "video_api")


@voice_router.post("/projects/{project_id}/generate", response_model=MediaGenerateRead, status_code=status.HTTP_202_ACCEPTED)
def generate_voice_package(
    project_id: str,
    payload: MediaGenerateRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MediaGenerateRead:
    return _generate(project_id, payload, db, access, "voice", "voice_api")


@video_router.get("/projects/{project_id}/packages", response_model=list[MediaProductionPackageRead])
def list_video_packages(
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MediaProductionPackageRead]:
    project = _get_project(project_id, db, access, "video", "video_api")
    items = db.scalars(
        select(MediaProductionPackage)
        .where(
            MediaProductionPackage.tenant_id == access.membership.tenant_id,
            MediaProductionPackage.media_project_id == project.id,
        )
        .order_by(MediaProductionPackage.created_at.desc())
    ).all()
    return [_serialize_package(item) for item in items]


@voice_router.get("/projects/{project_id}/packages", response_model=list[MediaProductionPackageRead])
def list_voice_packages(
    project_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MediaProductionPackageRead]:
    project = _get_project(project_id, db, access, "voice", "voice_api")
    items = db.scalars(
        select(MediaProductionPackage)
        .where(
            MediaProductionPackage.tenant_id == access.membership.tenant_id,
            MediaProductionPackage.media_project_id == project.id,
        )
        .order_by(MediaProductionPackage.created_at.desc())
    ).all()
    return [_serialize_package(item) for item in items]


@media_router.get("/artifacts", response_model=list[MediaArtifactRead])
def list_media_artifacts(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MediaArtifactRead]:
    ensure_media_runtime_enabled()
    _require_module(db, access, "media_api")
    items = db.scalars(
        select(MediaArtifact)
        .where(MediaArtifact.tenant_id == access.membership.tenant_id)
        .order_by(MediaArtifact.created_at.desc())
    ).all()
    return [_serialize_artifact(item) for item in items]


@media_router.get("/artifacts/{artifact_id}/download")
def download_media_artifact(
    artifact_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> Response:
    ensure_media_runtime_enabled()
    _require_module(db, access, "media_api")
    item = db.scalar(
        select(MediaArtifact).where(
            MediaArtifact.id == artifact_id,
            MediaArtifact.tenant_id == access.membership.tenant_id,
            MediaArtifact.status == "ready",
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Media artifact not found")
    payload = get_brain_storage().get_bytes(item.storage_path)
    return Response(
        content=payload,
        media_type=item.content_type,
        headers={"Content-Disposition": f'attachment; filename="{item.name}"'},
    )


@media_router.get("/render-requests", response_model=list[MediaRenderRequestRead])
def list_render_requests(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("approvals.manage"))],
) -> list[MediaRenderRequestRead]:
    ensure_media_runtime_enabled()
    _require_module(db, access, "media_api")
    items = db.scalars(
        select(MediaRenderRequest)
        .where(MediaRenderRequest.tenant_id == access.membership.tenant_id)
        .order_by(MediaRenderRequest.created_at.desc())
    ).all()
    changed = False
    for item in items:
        before = item.status
        sync_render_request_status(db, item)
        changed = changed or item.status != before
    if changed:
        db.commit()
    return [_serialize_render_request(item) for item in items]


@media_router.post(
    "/render-requests",
    response_model=MediaRenderRequestRead,
    status_code=status.HTTP_201_CREATED,
)
def create_render_request(
    payload: MediaRenderRequestCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("approvals.manage"))],
) -> MediaRenderRequestRead:
    ensure_media_runtime_enabled()
    _require_module(db, access, "media_api")

    project = db.scalar(
        select(MediaProject).where(
            MediaProject.id == payload.media_project_id,
            MediaProject.tenant_id == access.membership.tenant_id,
        )
    )
    package = db.scalar(
        select(MediaProductionPackage).where(
            MediaProductionPackage.id == payload.production_package_id,
            MediaProductionPackage.tenant_id == access.membership.tenant_id,
            MediaProductionPackage.media_project_id == payload.media_project_id,
        )
    )
    if project is None or package is None:
        raise HTTPException(status_code=404, detail="Media project or package not found")
    if package.status != "ready":
        raise HTTPException(status_code=409, detail="Production package is not ready")

    if payload.request_type == "video_render" and project.media_kind != "video":
        raise HTTPException(status_code=400, detail="Video render requires a video project")
    if payload.request_type == "voice_synthesis" and project.media_kind != "voice":
        raise HTTPException(status_code=400, detail="Voice synthesis requires a voice project")

    approval = ApprovalRequest(
        tenant_id=access.membership.tenant_id,
        requested_by_user_id=access.user.id,
        requested_by_agent_id=None,
        action_type="media.execution.request",
        risk_level="P3",
        status="pending",
        title=f"Review {payload.request_type.replace('_', ' ')} intent",
        summary=(
            "Human review is required. This controlled foundation records execution intent only; "
            "it cannot render video, synthesize or clone voices, transcribe media, run FFmpeg, "
            "upload or publish externally."
        ),
        evidence={
            "media_project_id": project.id,
            "production_package_id": package.id,
            "request_type": payload.request_type,
            "execution_available": False,
            "connector_credentials_accessed": False,
            "external_upload_performed": False,
            "publishing_performed": False,
        },
        required_permission="approvals.manage",
    )
    db.add(approval)
    db.flush()

    item = MediaRenderRequest(
        tenant_id=access.membership.tenant_id,
        media_project_id=project.id,
        production_package_id=package.id,
        requested_by_user_id=access.user.id,
        approval_request_id=approval.id,
        request_type=payload.request_type,
        status="waiting_approval",
        execution_mode="approval_only",
        payload_summary=payload.payload_summary,
        execution_enabled=False,
        request_metadata={
            **payload.metadata,
            "controlled_media_runtime": True,
            "approval_required": True,
            "execution_available": False,
            "video_generation": False,
            "audio_generation": False,
            "voice_synthesis": False,
            "transcription": False,
            "voice_cloning": False,
            "real_person_impersonation": False,
            "render_execution": False,
            "ffmpeg_execution": False,
            "external_upload": False,
            "publishing": False,
            "connector_credentials_accessed": False,
            "external_actions": False,
        },
    )
    db.add(item)
    db.flush()

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="media.execution_request.created",
        resource_type="media_render_request",
        resource_id=item.id,
        metadata={
            "approval_request_id": approval.id,
            "request_type": item.request_type,
            "execution_available": False,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(item)
    return _serialize_render_request(item)
