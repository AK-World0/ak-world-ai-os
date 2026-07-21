from __future__ import annotations

from collections import Counter
import hashlib
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    ApprovalRequest,
    CreativeAsset,
    MarketingCampaign,
    MarketingContentItem,
    SocialPublishRequest,
)
from app.schemas.marketing_runtime import (
    CreativeAssetRead,
    MarketingCampaignCreate,
    MarketingCampaignRead,
    MarketingCampaignUpdate,
    MarketingContentGenerationCreate,
    MarketingContentItemRead,
    MarketingGenerationRead,
    MarketingRuntimeCapabilityRead,
    SocialPublishRequestCreate,
    SocialPublishRequestRead,
)
from app.services.audit import record_audit_event
from app.services.brain_storage import BrainStorageError, get_brain_storage
from app.services.entitlements import tenant_has_module
from app.services.marketing_runtime import (
    MARKETING_GENERATION_MODE,
    MarketingRuntimeError,
    create_content_generation_job,
    ensure_marketing_runtime_enabled,
    sync_publish_request_status,
    validate_linked_project,
)


marketing_router = APIRouter(prefix="/workspaces/{workspace}/marketing", tags=["marketing"])
social_router = APIRouter(prefix="/workspaces/{workspace}/social", tags=["social"])
creative_router = APIRouter(prefix="/workspaces/{workspace}/creative", tags=["creative"])


def _require_module(db: DbSession, access: WorkspaceAccess, module_key: str) -> None:
    if not tenant_has_module(
        db,
        tenant_id=access.membership.tenant_id,
        module_key=module_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This runtime module is not included in the active plan",
        )


def _require_runtime() -> None:
    try:
        ensure_marketing_runtime_enabled()
    except MarketingRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


def _campaign_read(
    item: MarketingCampaign,
    *,
    content_count: int = 0,
    asset_count: int = 0,
    publish_request_count: int = 0,
) -> MarketingCampaignRead:
    return MarketingCampaignRead(
        id=item.id,
        linked_project_id=item.linked_project_id,
        campaign_key=item.campaign_key,
        name=item.name,
        objective=item.objective,
        status=item.status,
        audience=dict(item.audience or {}),
        channels=list(item.channels or []),
        data_classification=item.data_classification,
        settings=dict(item.campaign_settings or {}),
        metadata=dict(item.campaign_metadata or {}),
        content_count=content_count,
        asset_count=asset_count,
        publish_request_count=publish_request_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _content_read(item: MarketingContentItem) -> MarketingContentItemRead:
    return MarketingContentItemRead(
        id=item.id,
        campaign_id=item.campaign_id,
        job_run_id=item.job_run_id,
        ai_execution_id=item.ai_execution_id,
        content_key=item.content_key,
        content_type=item.content_type,
        title=item.title,
        brief=item.brief,
        primary_channel=item.primary_channel,
        status=item.status,
        generation_mode=item.generation_mode,
        copy_text=item.copy_text,
        structured_content=dict(item.structured_content or {}),
        error_message=item.error_message,
        metadata=dict(item.content_metadata or {}),
        created_at=item.created_at,
        completed_at=item.completed_at,
    )


def _asset_read(item: CreativeAsset) -> CreativeAssetRead:
    return CreativeAssetRead(
        id=item.id,
        campaign_id=item.campaign_id,
        content_item_id=item.content_item_id,
        artifact_key=item.artifact_key,
        asset_type=item.asset_type,
        name=item.name,
        content_type=item.content_type,
        byte_size=item.byte_size,
        checksum=item.checksum,
        status=item.status,
        metadata=dict(item.asset_metadata or {}),
        created_at=item.created_at,
    )


def _publish_read(
    item: SocialPublishRequest,
    approval: ApprovalRequest | None,
) -> SocialPublishRequestRead:
    return SocialPublishRequestRead(
        id=item.id,
        campaign_id=item.campaign_id,
        content_item_id=item.content_item_id,
        approval_request_id=item.approval_request_id,
        approval_status=approval.status if approval is not None else None,
        channel=item.channel,
        status=item.status,
        scheduled_for=item.scheduled_for,
        publish_mode=item.publish_mode,
        payload_summary=item.payload_summary,
        outbound_enabled=item.outbound_enabled,
        metadata=dict(item.request_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _get_campaign(db: DbSession, tenant_id: str, campaign_id: str) -> MarketingCampaign:
    item = db.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.id == campaign_id,
            MarketingCampaign.tenant_id == tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Marketing campaign not found")
    return item


@marketing_router.get("/capabilities", response_model=MarketingRuntimeCapabilityRead)
@social_router.get("/capabilities", response_model=MarketingRuntimeCapabilityRead)
@creative_router.get("/capabilities", response_model=MarketingRuntimeCapabilityRead)
def runtime_capabilities(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MarketingRuntimeCapabilityRead:
    # Any one of the three Professional-plan runtime entitlements is enough for this shared status surface.
    if not any(
        tenant_has_module(db, tenant_id=access.membership.tenant_id, module_key=key)
        for key in ("marketing_api", "social_api", "creative_api")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Runtime is not included in the active plan")
    settings = get_settings()
    return MarketingRuntimeCapabilityRead(
        runtime_enabled=settings.marketing_runtime_enabled,
        ai_generation_enabled=settings.marketing_ai_generation_enabled,
        outbound_publish_enabled=False,
        generation_mode=MARKETING_GENERATION_MODE,
        private_artifact_storage=True,
        image_generation_enabled=False,
        video_generation_enabled=False,
        connector_write_access=False,
        approval_required_before_publish=True,
        sensitive_inputs_allowed=False,
        max_campaigns_per_tenant=settings.marketing_max_campaigns_per_tenant,
        max_content_items_per_campaign=settings.marketing_max_content_items_per_campaign,
        max_brief_characters=settings.marketing_max_brief_characters,
        max_artifact_bytes=settings.marketing_max_artifact_bytes,
    )


@marketing_router.get("/campaigns", response_model=list[MarketingCampaignRead])
def list_campaigns(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
    campaign_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[MarketingCampaignRead]:
    _require_module(db, access, "marketing_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    stmt = select(MarketingCampaign).where(MarketingCampaign.tenant_id == tenant_id)
    if campaign_status:
        stmt = stmt.where(MarketingCampaign.status == campaign_status)
    campaigns = list(db.scalars(stmt.order_by(MarketingCampaign.updated_at.desc())).all())
    ids = [item.id for item in campaigns] or [""]
    content_counts = Counter(
        campaign_id for campaign_id, in db.execute(
            select(MarketingContentItem.campaign_id).where(
                MarketingContentItem.tenant_id == tenant_id,
                MarketingContentItem.campaign_id.in_(ids),
            )
        ).all()
    )
    asset_counts = Counter(
        campaign_id for campaign_id, in db.execute(
            select(CreativeAsset.campaign_id).where(
                CreativeAsset.tenant_id == tenant_id,
                CreativeAsset.campaign_id.in_(ids),
            )
        ).all()
    )
    publish_counts = Counter(
        campaign_id for campaign_id, in db.execute(
            select(SocialPublishRequest.campaign_id).where(
                SocialPublishRequest.tenant_id == tenant_id,
                SocialPublishRequest.campaign_id.in_(ids),
            )
        ).all()
    )
    return [
        _campaign_read(
            item,
            content_count=content_counts[item.id],
            asset_count=asset_counts[item.id],
            publish_request_count=publish_counts[item.id],
        )
        for item in campaigns
    ]


@marketing_router.post("/campaigns", response_model=MarketingCampaignRead, status_code=status.HTTP_201_CREATED)
def create_campaign(
    payload: MarketingCampaignCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MarketingCampaignRead:
    _require_module(db, access, "marketing_api")
    _require_runtime()
    settings = get_settings()
    tenant_id = access.membership.tenant_id
    count = int(
        db.scalar(
            select(func.count()).select_from(MarketingCampaign).where(MarketingCampaign.tenant_id == tenant_id)
        )
        or 0
    )
    if count >= settings.marketing_max_campaigns_per_tenant:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Marketing campaign limit reached")
    if len(payload.objective) > settings.marketing_max_brief_characters:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Campaign objective exceeds configured limit")
    existing = db.scalar(
        select(MarketingCampaign.id).where(
            MarketingCampaign.tenant_id == tenant_id,
            MarketingCampaign.campaign_key == payload.campaign_key,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Campaign key already exists")
    try:
        validate_linked_project(db, tenant_id=tenant_id, linked_project_id=payload.linked_project_id)
    except MarketingRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    item = MarketingCampaign(
        tenant_id=tenant_id,
        linked_project_id=payload.linked_project_id,
        created_by_user_id=access.user.id,
        campaign_key=payload.campaign_key,
        name=payload.name,
        objective=payload.objective,
        status="draft",
        audience=payload.audience,
        channels=list(payload.channels),
        data_classification=payload.data_classification,
        campaign_settings=payload.settings,
        campaign_metadata={
            **payload.metadata,
            "controlled_runtime": True,
            "image_generation": False,
            "video_generation": False,
            "external_publish": False,
            "connector_write": False,
            "ad_spend": False,
        },
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="marketing.campaign.created",
        resource_type="marketing_campaign",
        resource_id=item.id,
        metadata={"campaign_key": item.campaign_key, "external_actions": False},
    )
    db.commit()
    db.refresh(item)
    return _campaign_read(item)


@marketing_router.get("/campaigns/{campaign_id}", response_model=MarketingCampaignRead)
def get_campaign(
    campaign_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> MarketingCampaignRead:
    _require_module(db, access, "marketing_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    item = _get_campaign(db, tenant_id, campaign_id)
    content_count = int(db.scalar(select(func.count()).select_from(MarketingContentItem).where(MarketingContentItem.tenant_id == tenant_id, MarketingContentItem.campaign_id == item.id)) or 0)
    asset_count = int(db.scalar(select(func.count()).select_from(CreativeAsset).where(CreativeAsset.tenant_id == tenant_id, CreativeAsset.campaign_id == item.id)) or 0)
    publish_count = int(db.scalar(select(func.count()).select_from(SocialPublishRequest).where(SocialPublishRequest.tenant_id == tenant_id, SocialPublishRequest.campaign_id == item.id)) or 0)
    return _campaign_read(item, content_count=content_count, asset_count=asset_count, publish_request_count=publish_count)


@marketing_router.patch("/campaigns/{campaign_id}", response_model=MarketingCampaignRead)
def update_campaign(
    campaign_id: str,
    payload: MarketingCampaignUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MarketingCampaignRead:
    _require_module(db, access, "marketing_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    item = _get_campaign(db, tenant_id, campaign_id)
    changes = payload.model_dump(exclude_unset=True)
    if "linked_project_id" in changes:
        try:
            validate_linked_project(db, tenant_id=tenant_id, linked_project_id=changes["linked_project_id"])
        except MarketingRuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if "settings" in changes:
        item.campaign_settings = dict(changes.pop("settings") or {})
    if "metadata" in changes:
        item.campaign_metadata = {**(item.campaign_metadata or {}), **dict(changes.pop("metadata") or {})}
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="marketing.campaign.updated",
        resource_type="marketing_campaign",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "external_actions": False},
    )
    db.commit()
    db.refresh(item)
    return _campaign_read(item)


@marketing_router.post("/campaigns/{campaign_id}/generate", response_model=MarketingGenerationRead, status_code=status.HTTP_202_ACCEPTED)
def generate_campaign_content(
    campaign_id: str,
    payload: MarketingContentGenerationCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> MarketingGenerationRead:
    _require_module(db, access, "marketing_api")
    tenant_id = access.membership.tenant_id
    campaign = _get_campaign(db, tenant_id, campaign_id)
    try:
        item, job = create_content_generation_job(
            db,
            campaign=campaign,
            actor_user_id=access.user.id,
            content_key=payload.content_key,
            content_type=payload.content_type,
            title=payload.title,
            brief=payload.brief,
            primary_channel=payload.primary_channel,
            instruction=payload.instruction,
            idempotency_key=payload.idempotency_key,
            metadata=payload.metadata,
        )
    except MarketingRuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="marketing.content_package.queued",
        resource_type="marketing_content_item",
        resource_id=item.id,
        metadata={
            "campaign_id": campaign.id,
            "job_run_id": job.id,
            "image_generation": False,
            "video_generation": False,
            "external_publish": False,
            "connector_write": False,
            "ad_spend": False,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(campaign)
    db.refresh(item)
    db.refresh(job)
    return MarketingGenerationRead(
        campaign=_campaign_read(campaign),
        content_item=_content_read(item),
        job_id=job.id,
        job_status=job.status,
    )


@marketing_router.get("/campaigns/{campaign_id}/content", response_model=list[MarketingContentItemRead])
def list_campaign_content(
    campaign_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[MarketingContentItemRead]:
    _require_module(db, access, "marketing_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    _get_campaign(db, tenant_id, campaign_id)
    items = db.scalars(select(MarketingContentItem).where(MarketingContentItem.tenant_id == tenant_id, MarketingContentItem.campaign_id == campaign_id).order_by(MarketingContentItem.created_at.desc())).all()
    return [_content_read(item) for item in items]


@creative_router.get("/artifacts", response_model=list[CreativeAssetRead])
def list_creative_assets(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
    campaign_id: str | None = Query(default=None, max_length=36),
) -> list[CreativeAssetRead]:
    _require_module(db, access, "creative_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    stmt = select(CreativeAsset).where(CreativeAsset.tenant_id == tenant_id)
    if campaign_id:
        stmt = stmt.where(CreativeAsset.campaign_id == campaign_id)
    items = db.scalars(stmt.order_by(CreativeAsset.created_at.desc()).limit(200)).all()
    return [_asset_read(item) for item in items]


@creative_router.get("/artifacts/{artifact_id}/download")
def download_creative_asset(
    artifact_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> Response:
    _require_module(db, access, "creative_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    artifact = db.scalar(select(CreativeAsset).where(CreativeAsset.id == artifact_id, CreativeAsset.tenant_id == tenant_id, CreativeAsset.status == "ready"))
    if artifact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Creative artifact not found")
    try:
        payload = get_brain_storage().get_bytes(artifact.storage_path)
    except BrainStorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    if hashlib.sha256(payload).hexdigest() != artifact.checksum:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Creative artifact checksum verification failed")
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


@social_router.get("/publish-requests", response_model=list[SocialPublishRequestRead])
def list_publish_requests(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.view"))],
) -> list[SocialPublishRequestRead]:
    _require_module(db, access, "social_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    items = list(db.scalars(select(SocialPublishRequest).where(SocialPublishRequest.tenant_id == tenant_id).order_by(SocialPublishRequest.created_at.desc()).limit(200)).all())
    values: list[SocialPublishRequestRead] = []
    changed = False
    for item in items:
        before = item.status
        approval = sync_publish_request_status(db, item)
        changed = changed or item.status != before
        values.append(_publish_read(item, approval))
    if changed:
        db.commit()
    return values


@social_router.post("/publish-requests", response_model=SocialPublishRequestRead, status_code=status.HTTP_201_CREATED)
def create_publish_request(
    payload: SocialPublishRequestCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("projects.manage"))],
) -> SocialPublishRequestRead:
    _require_module(db, access, "social_api")
    _require_runtime()
    tenant_id = access.membership.tenant_id
    item = db.scalar(select(MarketingContentItem).where(MarketingContentItem.id == payload.content_item_id, MarketingContentItem.tenant_id == tenant_id))
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Marketing content item not found")
    if item.status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only ready content can enter the publish approval queue")
    campaign = _get_campaign(db, tenant_id, item.campaign_id)

    approval = ApprovalRequest(
        tenant_id=tenant_id,
        requested_by_user_id=access.user.id,
        requested_by_agent_id=None,
        action_type="social.publish.request",
        risk_level="P2",
        status="pending",
        title=f"Approve {payload.channel} publishing request",
        summary=(
            "Human approval is required. This foundation records publishing intent only; "
            "it cannot access social credentials or publish externally."
        ),
        evidence={
            "campaign_id": campaign.id,
            "content_item_id": item.id,
            "channel": payload.channel,
            "scheduled_for": payload.scheduled_for.isoformat() if payload.scheduled_for else None,
            "content_persisted_in_approval_evidence": False,
            "connector_credentials_accessed": False,
            "external_publish_performed": False,
            "ad_spend_committed": False,
            "outbound_enabled": False,
        },
        required_permission="approvals.manage",
    )
    db.add(approval)
    db.flush()

    request = SocialPublishRequest(
        tenant_id=tenant_id,
        campaign_id=campaign.id,
        content_item_id=item.id,
        requested_by_user_id=access.user.id,
        approval_request_id=approval.id,
        channel=payload.channel,
        status="waiting_approval",
        scheduled_for=payload.scheduled_for,
        publish_mode="approval_only",
        payload_summary=payload.payload_summary,
        outbound_enabled=False,
        request_metadata={
            **payload.metadata,
            "approval_required": True,
            "publish_execution_available": False,
            "connector_credentials_accessed": False,
            "external_publish_performed": False,
            "ad_spend_committed": False,
        },
    )
    db.add(request)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=access.user.id,
        action="social.publish_request.created",
        resource_type="social_publish_request",
        resource_id=request.id,
        metadata={
            "approval_request_id": approval.id,
            "channel": request.channel,
            "external_publish_performed": False,
            "connector_credentials_accessed": False,
            "outbound_enabled": False,
        },
    )
    db.commit()
    db.refresh(request)
    db.refresh(approval)
    return _publish_read(request, approval)
