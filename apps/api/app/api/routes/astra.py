from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import uuid4

import httpx
import jwt
from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession, WorkspaceAccess, require_permission
from app.core.security import create_access_token, create_short_lived_token, decode_typed_token, hash_password
from app.models import AIExecution, AIWorkspaceConversation, AIWorkspaceMessage, AstraAttachment, AstraUserMemory, ExternalIdentity, User
from app.models.billing import SubscriptionPlan, TenantSubscription
from app.models.astra import AstraGuestUsage, AstraSsoTicket
from app.schemas.astra import (
    AstraAttachmentPolicyRead,
    AstraAttachmentRead,
    AstraGoogleStartRead,
    AstraGoogleDriveAttachmentCreate,
    AstraGuestChatRequest,
    AstraGuestChatResponse,
    AstraImportGuestRead,
    AstraImportGuestRequest,
    AstraMemoryRead,
    AstraPlanRead,
    AstraPublicConfigRead,
    AstraRegisterRequest,
    AstraRealtimeCallRead,
    AstraRealtimeSessionFinalize,
    AstraRealtimeTokenRead,
    AstraSsoExchangeRequest,
    AstraSsoTicketCreate,
    AstraSsoTicketRead,
    AstraUsageRead,
)
from app.schemas.auth import AuthResponse
from app.services.access import (
    get_membership_for_workspace,
    load_user_with_memberships,
    serialize_user,
    serialize_workspaces,
)
from app.services.ai_gateway import AIGatewayError, execute_safe_text_analysis
from app.services.astra_access import (
    ASTRA_PLAN_CODES,
    ensure_astra_guest_tenant,
    ensure_astra_personal_workspace,
    random_unusable_password_hash,
)
from app.services.audit import record_audit_event
from app.services.astra_attachments import (
    ALLOWED_TYPES,
    AstraAttachmentError,
    attachment_policy,
    create_attachment,
    current_plan_code,
    delete_attachment,
    normalize_attachment_media_type,
)
from app.services.astra_commercial_policy import usage_snapshot
from app.services.commercial_security import (
    CommercialSecurityError,
    google_account_allowed,
    is_disposable_email,
    record_risk_event,
    request_device_id,
    request_ip,
    velocity_check,
    verify_turnstile,
)
from app.services.astra_identity import ASTRA_IDENTITY_INSTRUCTION, normalize_astra_identity_response
from app.services.google_drive_import import GoogleDriveImportError, download_google_drive_file
from app.services.astra_realtime import AstraRealtimeError, create_realtime_call_answer, create_realtime_client_secret
from app.services.entitlements import ensure_plan_catalog
from app.services.platform_secrets import runtime_settings
from app.services.quotas import QuotaExceededError, ensure_quota_available
from app.services.brain_storage import BrainStorageError, get_brain_storage

router = APIRouter(prefix="/astra", tags=["astra-public-chat"])
settings = get_settings()


def _secure_hash(value: str) -> str:
    return hmac.new(settings.jwt_secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def _require_bff(request: Request) -> None:
    supplied = request.headers.get("x-astra-bff-secret", "")
    if not settings.astra_bff_secret or not hmac.compare_digest(supplied, settings.astra_bff_secret):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Astra public gateway authorization failed")


def _request_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",", 1)[0].strip()[:128]
    return (request.client.host if request.client else "unknown")[:128]


def _auth_response(db: DbSession, user: User) -> AuthResponse:
    refreshed = load_user_with_memberships(db, user.id)
    if refreshed is None:
        raise HTTPException(status_code=500, detail="User account could not be reloaded")
    return AuthResponse(
        access_token=create_access_token(user_id=refreshed.id, session_version=refreshed.session_version),
        user=serialize_user(refreshed),
        workspaces=serialize_workspaces(db, refreshed),
    )


def _display_monthly_price(plan: SubscriptionPlan) -> str:
    cents = int(plan.monthly_price_cents or 0)
    if cents <= 0:
        return "$0"
    dollars = cents / 100
    return f"${dollars:,.0f}/month" if dollars.is_integer() else f"${dollars:,.2f}/month"


def _astra_plans(db: DbSession) -> list[AstraPlanRead]:
    config = runtime_settings(db)
    plans = ensure_plan_catalog(db)
    feature_map: dict[str, list[str]] = {
        "astra_free": [
            "Outstanding everyday AI chat",
            "Controlled daily Free usage",
            "One website and one small file analysis per day",
            f"Up to {config.astra_free_daily_image_generations} poster/image generations when the creative provider is connected",
        ],
        "astra_pro": [
            "Everything in Free",
            f"{plans['astra_pro'].ai_credits_monthly or 0:,} Astra Credits",
            "AI Tools",
            "Prompt templates",
            "Research-ready workflow",
        ],
        "astra_max": [
            "Everything in Pro",
            f"{plans['astra_max'].ai_credits_monthly or 0:,} Astra Credits",
            "Company Brain access",
            "Priority premium-model access",
        ],
        "astra_business_os": [
            "Full AK World AI Business OS",
            f"{plans['astra_business_os'].ai_credits_monthly or 0:,} pooled Astra Credits",
            f"{plans['astra_business_os'].user_limit or 0} users",
            f"{plans['astra_business_os'].agent_limit or 0} AI agents",
            f"{plans['astra_business_os'].integration_limit or 0} integrations",
        ],
    }
    billing_ready = bool(
        config.paypal_enabled
        and config.paypal_client_id
        and config.paypal_client_secret
        and config.paypal_webhook_id
        and config.paypal_merchant_id
    )
    result: list[AstraPlanRead] = []
    for code in ("astra_free", "astra_pro", "astra_max", "astra_business_os"):
        plan = plans[code]
        result.append(
            AstraPlanRead(
                code=code,
                name=plan.name,
                description=plan.description,
                display_price=_display_monthly_price(plan),
                credits_label=(
                    "Free daily allowance"
                    if code == "astra_free"
                    else f"{plan.ai_credits_monthly or 0:,} Astra Credits / month"
                ),
                features=feature_map[code],
                upgrade_available=bool(
                    code != "astra_free"
                    and billing_ready
                    and plan.status == "active"
                    and plan.paypal_monthly_plan_id
                ),
            )
        )
    return result


@router.get("/public/config", response_model=AstraPublicConfigRead)
def public_config(db: DbSession) -> AstraPublicConfigRead:
    config = runtime_settings(db)
    return AstraPublicConfigRead(
        guest_free_responses=config.astra_guest_free_responses,
        registered_free_credits=0,
        credits_per_standard_response=0,
        free_daily_requests=config.astra_free_daily_text_requests,
        free_full_quality_requests=config.astra_free_full_quality_requests,
        free_soft_upgrade_after=config.astra_free_soft_upgrade_after,
        free_strong_upgrade_after=config.astra_free_strong_upgrade_after,
        free_daily_website_analyses=config.astra_free_daily_website_analyses,
        free_daily_file_analyses=config.astra_free_daily_file_analyses,
        free_daily_image_generations=config.astra_free_daily_image_generations,
        google_sign_in_enabled=config.astra_google_auth_enabled,
        password_registration_enabled=config.astra_password_registration_enabled,
        google_identity_required_for_free=config.astra_require_google_identity_for_free,
        turnstile_enabled=config.astra_turnstile_enabled,
        turnstile_site_key=config.astra_turnstile_site_key if config.astra_turnstile_enabled else "",
        google_drive_enabled=config.astra_google_drive_enabled,
        google_drive_client_id=config.astra_google_drive_client_id if config.astra_google_drive_enabled else "",
        google_drive_picker_api_key=config.astra_google_drive_picker_api_key if config.astra_google_drive_enabled else "",
        google_drive_app_id=config.astra_google_drive_app_id if config.astra_google_drive_enabled else "",
        realtime_enabled=config.astra_realtime_enabled,
        realtime_model_label="Astra Live",
        realtime_voice=config.astra_realtime_voice if config.astra_realtime_enabled else "",
        business_os_base_url=config.astra_business_os_base_url.rstrip("/"),
        plans=_astra_plans(db),
    )


@router.post("/public/guest-chat", response_model=AstraGuestChatResponse)
def guest_chat(payload: AstraGuestChatRequest, request: Request, db: DbSession) -> AstraGuestChatResponse:
    _require_bff(request)
    tenant = ensure_astra_guest_tenant(db)

    guest_hash = _secure_hash(payload.guest_key.strip())
    ip_hash = _secure_hash(_request_ip(request))
    prompt = payload.prompt.strip()
    usage_day = datetime.now(UTC).date()
    reservation = AstraGuestUsage(
        guest_key_hash=guest_hash,
        ip_hash=ip_hash,
        prompt_hash=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        usage_day=usage_day,
        status="reserved",
    )
    db.add(reservation)
    try:
        # The database uniqueness constraints make the one-free-response rule atomic
        # even when the same browser or IP sends parallel requests.
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Your free guest response has been used. Sign in or create a free account to continue.",
        ) from exc

    try:
        execution, _model, _provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant.id,
            user_id=None,
            task_type="text.safe_analysis",
            input_text=prompt,
            instruction=(
                ASTRA_IDENTITY_INSTRUCTION
                + " This is the one-response guest preview. Be useful, concise, and do not claim any external action occurred."
            ),
            idempotency_key=f"astra-guest-{reservation.id}",
            max_output_tokens=settings.astra_guest_max_output_tokens,
            request_metadata={
                "surface": "astra-public-guest",
                "guest": True,
                "external_actions_requested": False,
            },
            request_cost_ceiling_microusd=settings.astra_guest_max_request_cost_microusd,
        )
    except AIGatewayError as exc:
        db.delete(reservation)
        db.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        db.delete(reservation)
        db.commit()
        raise HTTPException(status_code=503, detail="Astra AI is temporarily unavailable") from exc

    if execution.status != "completed" or not execution.output_text:
        db.delete(reservation)
        db.commit()
        raise HTTPException(status_code=503, detail="Astra AI could not complete the guest response")

    reservation.status = "completed"
    reservation.execution_id = execution.id
    db.commit()
    answer = normalize_astra_identity_response(prompt, execution.output_text)
    truncated = bool((execution.output_data or {}).get("truncated")) or answer.rstrip().endswith("[CONTINUATION_REQUIRED]")
    return AstraGuestChatResponse(
        answer=answer,
        execution_id=execution.id,
        model_label="Astra Smart",
        guest_responses_remaining=0,
        credits_used=settings.astra_credits_per_standard_response,
        truncated=truncated,
    )


@router.get("/workspaces/{workspace}/usage", response_model=AstraUsageRead)
def read_astra_usage(
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraUsageRead:
    snapshot = usage_snapshot(
        db, tenant_id=access.membership.tenant_id, user_id=access.user.id
    )
    return AstraUsageRead.model_validate(snapshot.public_dict())


def _attachment_read(item: AstraAttachment) -> AstraAttachmentRead:
    return AstraAttachmentRead(
        id=item.id,
        original_filename=item.original_filename,
        content_type=item.content_type,
        attachment_kind=item.attachment_kind,
        byte_size=item.byte_size,
        status=item.status,
        expires_at=item.expires_at,
        created_at=item.created_at,
    )


def _memory_read(item: AstraUserMemory) -> AstraMemoryRead:
    return AstraMemoryRead(
        id=item.id,
        category=item.category,
        memory_text=item.memory_text,
        confidence=item.confidence,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )




def _reserve_live_voice_execution(db: DbSession, access: WorkspaceAccess) -> tuple[str, AIExecution]:
    plan_code = current_plan_code(db, access.membership.tenant_id)
    if plan_code not in set(settings.astra_realtime_allowed_plan_codes):
        raise HTTPException(status_code=403, detail="Astra Live Voice is not included in the current plan")
    stale_before = datetime.now(UTC) - timedelta(minutes=5)
    stale_reservations = list(db.scalars(
        select(AIExecution).where(
            AIExecution.tenant_id == access.membership.tenant_id,
            AIExecution.requested_by_user_id == access.user.id,
            AIExecution.task_type == "astra.realtime.voice",
            AIExecution.status == "running",
            AIExecution.started_at < stale_before,
        )
    ).all())
    for stale in stale_reservations:
        stale.status = "failed"
        stale.error_message = "Realtime browser connection was not confirmed before the session expired"
        stale.completed_at = datetime.now(UTC)
        stale.output_data = {**dict(stale.output_data or {}), "credit_committed": False, "connection_confirmed": False}
        db.add(stale)
    if stale_reservations:
        db.commit()
    try:
        ensure_quota_available(db, tenant_id=access.membership.tenant_id, resource="ai_credits_monthly")
    except QuotaExceededError as exc:
        raise HTTPException(status_code=429, detail="Astra credits are exhausted for the current billing period") from exc

    reservation = AIExecution(
        tenant_id=access.membership.tenant_id,
        requested_by_user_id=access.user.id,
        idempotency_key=f"astra-realtime-{uuid4()}",
        task_type="astra.realtime.voice",
        status="running",
        input_hash=hashlib.sha256(f"astra-realtime:{access.user.id}:{uuid4()}".encode("utf-8")).hexdigest(),
        input_preview="Astra Live Voice WebRTC session",
        input_characters=0,
        safety_classification="realtime_audio",
        external_actions_allowed=False,
        started_at=datetime.now(UTC),
        execution_metadata={
            "surface": "astra-live-voice",
            "plan_code": plan_code,
            "model": settings.astra_realtime_model,
            "voice": settings.astra_realtime_voice,
            "raw_audio_persisted": False,
            "connection_confirmed": False,
        },
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return plan_code, reservation


def _fail_live_voice_reservation(db: DbSession, reservation: AIExecution, message: str) -> None:
    reservation.status = "failed"
    reservation.error_message = message[:500]
    reservation.completed_at = datetime.now(UTC)
    reservation.output_data = {
        **dict(reservation.output_data or {}),
        "session_created": False,
        "connection_confirmed": False,
        "credit_committed": False,
    }
    db.add(reservation)
    db.commit()


@router.post("/workspaces/{workspace}/realtime/call", response_model=AstraRealtimeCallRead)
async def create_live_voice_call(
    request: Request,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraRealtimeCallRead:
    _plan_code, reservation = _reserve_live_voice_execution(db, access)
    try:
        offer_sdp = (await request.body()).decode("utf-8")
        answer = await create_realtime_call_answer(
            offer_sdp=offer_sdp,
            user_id=access.user.id,
            settings=settings,
        )
    except (UnicodeDecodeError, AstraRealtimeError) as exc:
        message = str(exc) if isinstance(exc, AstraRealtimeError) else "Browser supplied an unreadable WebRTC offer"
        _fail_live_voice_reservation(db, reservation, message)
        raise HTTPException(status_code=503, detail=message) from exc

    reservation.output_data = {
        **dict(reservation.output_data or {}),
        "session_created": True,
        "provider_request_id": answer.request_id,
        "connection_confirmed": False,
        "credit_committed": False,
        "connection_method": "unified_webrtc",
    }
    db.add(reservation)
    db.commit()
    return AstraRealtimeCallRead(
        sdp=answer.sdp,
        execution_id=reservation.id,
        model=settings.astra_realtime_model,
        voice=settings.astra_realtime_voice,
    )


@router.post("/workspaces/{workspace}/realtime/token", response_model=AstraRealtimeTokenRead)
async def create_live_voice_token(
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraRealtimeTokenRead:
    _plan_code, reservation = _reserve_live_voice_execution(db, access)
    try:
        secret = await create_realtime_client_secret(user_id=access.user.id, settings=settings)
    except AstraRealtimeError as exc:
        _fail_live_voice_reservation(db, reservation, str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    reservation.output_data = {
        "client_secret_created": True,
        "provider_request_id": secret.request_id,
        "connection_confirmed": False,
    }
    db.add(reservation)
    db.commit()
    return AstraRealtimeTokenRead(
        value=secret.value,
        expires_at=secret.expires_at,
        execution_id=reservation.id,
        model=settings.astra_realtime_model,
        voice=settings.astra_realtime_voice,
    )


@router.post("/workspaces/{workspace}/realtime/sessions/{execution_id}")
def finalize_live_voice_session(
    execution_id: str,
    payload: AstraRealtimeSessionFinalize,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> dict[str, str]:
    reservation = db.scalar(
        select(AIExecution).where(
            AIExecution.id == execution_id,
            AIExecution.tenant_id == access.membership.tenant_id,
            AIExecution.requested_by_user_id == access.user.id,
            AIExecution.task_type == "astra.realtime.voice",
        )
    )
    if reservation is None:
        raise HTTPException(status_code=404, detail="Astra Live Voice session reservation was not found")
    if reservation.status != "running":
        return {"status": reservation.status}
    if payload.status == "connected":
        reservation.status = "completed"
        reservation.error_message = None
        reservation.output_data = {
            **dict(reservation.output_data or {}),
            "session_created": True,
            "connection_confirmed": True,
        }
        action = "astra.realtime.session.connected"
        outcome = "success"
    else:
        reservation.status = "failed"
        reservation.error_message = (payload.detail or "Browser WebRTC connection failed")[:500]
        reservation.output_data = {
            **dict(reservation.output_data or {}),
            "session_created": False,
            "connection_confirmed": False,
            "credit_committed": False,
        }
        action = "astra.realtime.session.failed"
        outcome = "failure"
    reservation.completed_at = datetime.now(UTC)
    db.add(reservation)
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action=action,
        resource_type="astra_realtime_session",
        resource_id=reservation.id,
        outcome=outcome,
        metadata={
            "model": settings.astra_realtime_model,
            "voice": settings.astra_realtime_voice,
            "raw_audio_persisted": False,
            "connection_confirmed": payload.status == "connected",
        },
    )
    db.commit()
    return {"status": reservation.status}


@router.get("/workspaces/{workspace}/attachment-policy", response_model=AstraAttachmentPolicyRead)
def get_attachment_policy(
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraAttachmentPolicyRead:
    policy = attachment_policy(db, access.membership.tenant_id)
    return AstraAttachmentPolicyRead(
        plan_code=policy.plan_code,
        max_files_per_message=policy.max_files_per_message,
        image_max_bytes=policy.image_max_bytes,
        document_max_bytes=policy.document_max_bytes,
        ttl_minutes=policy.ttl_minutes,
        allowed_content_types=sorted(ALLOWED_TYPES),
    )


@router.post("/workspaces/{workspace}/attachments", response_model=AstraAttachmentRead, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    db: DbSession,
    file: UploadFile = File(...),
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraAttachmentRead:
    content_type = normalize_attachment_media_type(
        file.filename or "attachment",
        file.content_type or "application/octet-stream",
    )
    policy = attachment_policy(db, access.membership.tenant_id)
    kind = ALLOWED_TYPES.get(content_type, ("document", ""))[0]
    max_bytes = policy.image_max_bytes if kind == "image" else policy.document_max_bytes
    content = await file.read(max_bytes + 1)
    await file.close()
    try:
        item = create_attachment(
            db,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            filename=file.filename or "attachment",
            media_type=content_type,
            data=content,
        )
    except AstraAttachmentError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="astra.attachment.uploaded",
        resource_type="astra_attachment",
        resource_id=item.id,
        metadata={
            "content_type": item.content_type,
            "byte_size": item.byte_size,
            "temporary_binary": True,
            "expires_at": item.expires_at.isoformat(),
        },
    )
    db.commit()
    db.refresh(item)
    return _attachment_read(item)


@router.post("/workspaces/{workspace}/attachments/google-drive", response_model=AstraAttachmentRead, status_code=status.HTTP_201_CREATED)
def import_google_drive_attachment(
    payload: AstraGoogleDriveAttachmentCreate,
    db: DbSession,
    google_drive_token: str = Header(alias="X-Astra-Google-Drive-Token", min_length=20, max_length=4096),
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraAttachmentRead:
    policy = attachment_policy(db, access.membership.tenant_id)
    try:
        downloaded = download_google_drive_file(
            access_token=google_drive_token,
            file_id=payload.file_id,
            requested_name=payload.name,
            requested_mime_type=payload.mime_type,
            resource_key=payload.resource_key,
            image_max_bytes=policy.image_max_bytes,
            document_max_bytes=policy.document_max_bytes,
        )
        item = create_attachment(
            db,
            tenant_id=access.membership.tenant_id,
            user_id=access.user.id,
            filename=downloaded.filename,
            media_type=downloaded.media_type,
            data=downloaded.data,
        )
    except (GoogleDriveImportError, AstraAttachmentError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    item.attachment_metadata = {
        **dict(item.attachment_metadata or {}),
        **downloaded.metadata,
        "source": "google_drive_picker",
    }
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="astra.attachment.google_drive_imported",
        resource_type="astra_attachment",
        resource_id=item.id,
        metadata={
            "content_type": item.content_type,
            "byte_size": item.byte_size,
            "temporary_binary": True,
            "expires_at": item.expires_at.isoformat(),
            "oauth_token_persisted": False,
        },
    )
    db.commit()
    db.refresh(item)
    return _attachment_read(item)


@router.get("/workspaces/{workspace}/generated-assets/{attachment_id}")
def read_generated_asset(
    attachment_id: str,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
    download: bool = False,
) -> Response:
    item = db.scalar(
        select(AstraAttachment).where(
            AstraAttachment.id == attachment_id,
            AstraAttachment.tenant_id == access.membership.tenant_id,
            AstraAttachment.user_id == access.user.id,
            AstraAttachment.status == "generated",
            AstraAttachment.deleted_at.is_(None),
        )
    )
    if item is None or item.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=404, detail="Generated poster not found or expired")
    try:
        payload = get_brain_storage().get_bytes(item.object_key)
    except BrainStorageError as exc:
        raise HTTPException(status_code=404, detail="Generated poster is no longer available") from exc

    disposition = "attachment" if download else "inline"
    safe_name = item.original_filename.replace('"', "")
    return Response(
        content=payload,
        media_type=item.content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/workspaces/{workspace}/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_attachment(
    attachment_id: str,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> None:
    item = db.scalar(
        select(AstraAttachment).where(
            AstraAttachment.id == attachment_id,
            AstraAttachment.tenant_id == access.membership.tenant_id,
            AstraAttachment.user_id == access.user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Attachment not found")
    delete_attachment(db, item)
    db.commit()


@router.get("/workspaces/{workspace}/memories", response_model=list[AstraMemoryRead])
def list_memories(
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.usage.view")),
) -> list[AstraMemoryRead]:
    items = db.scalars(
        select(AstraUserMemory)
        .where(
            AstraUserMemory.tenant_id == access.membership.tenant_id,
            AstraUserMemory.user_id == access.user.id,
            AstraUserMemory.is_active.is_(True),
        )
        .order_by(AstraUserMemory.updated_at.desc())
        .limit(200)
    ).all()
    return [_memory_read(item) for item in items]


@router.delete("/workspaces/{workspace}/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(
    memory_id: str,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.usage.view")),
) -> None:
    item = db.scalar(
        select(AstraUserMemory).where(
            AstraUserMemory.id == memory_id,
            AstraUserMemory.tenant_id == access.membership.tenant_id,
            AstraUserMemory.user_id == access.user.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    item.is_active = False
    db.commit()


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: AstraRegisterRequest, request: Request, db: DbSession) -> AuthResponse:
    _require_bff(request)
    config = runtime_settings(db)
    if not config.astra_password_registration_enabled or config.astra_require_google_identity_for_free:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Free registration requires a verified Google account.",
        )

    normalized_email = payload.email.strip().lower()
    ip = request_ip(request)
    device_id = request_device_id(request, payload.device_id)
    try:
        verify_turnstile(token=payload.turnstile_token, remote_ip=ip, settings=config)
        ip_velocity = velocity_check(
            bucket="password-signup-ip-day",
            identifier=ip,
            limit=config.astra_signup_ip_limit_per_day,
            window_seconds=86400,
            settings=config,
        )
        device_velocity = velocity_check(
            bucket="password-signup-device-day",
            identifier=device_id or "missing",
            limit=config.astra_signup_device_limit_per_day,
            window_seconds=86400,
            settings=config,
        )
    except CommercialSecurityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if is_disposable_email(normalized_email):
        record_risk_event(
            db,
            event_type="disposable_email_signup_blocked",
            risk_score=95,
            reasons=["disposable_email_domain"],
            email=normalized_email,
            ip=ip,
            device_id=device_id,
        )
        db.commit()
        raise HTTPException(status_code=422, detail="Temporary or disposable email addresses are not accepted")
    blocked = next((item for item in (ip_velocity, device_velocity) if not item.allowed), None)
    if blocked:
        record_risk_event(
            db,
            event_type="signup_velocity_blocked",
            risk_score=85,
            reasons=["signup_velocity_limit"],
            email=normalized_email,
            ip=ip,
            device_id=device_id,
            metadata={"retry_after_seconds": blocked.retry_after_seconds},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many account creation attempts. Please try again later.",
            headers={"Retry-After": str(blocked.retry_after_seconds)},
        )
    if db.scalar(select(User).where(User.email == normalized_email)) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account already exists for this email")

    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        password_hash=password_hash,
        is_active=True,
        is_platform_admin=False,
    )
    db.add(user)
    db.flush()
    membership = ensure_astra_personal_workspace(db, user)
    record_audit_event(
        db,
        tenant_id=membership.tenant_id,
        actor_user_id=user.id,
        action="astra.account.registered",
        resource_type="user",
        resource_id=user.id,
        metadata={"plan_code": "astra_free", "google_auth": False, "turnstile_verified": config.astra_turnstile_enabled},
    )
    db.commit()
    return _auth_response(db, user)


@router.post("/auth/ensure-workspace", response_model=AuthResponse)
def ensure_personal_workspace(current_user: CurrentUser, db: DbSession) -> AuthResponse:
    membership = ensure_astra_personal_workspace(db, current_user)
    record_audit_event(
        db,
        tenant_id=membership.tenant_id,
        actor_user_id=current_user.id,
        action="astra.account.workspace_ensured",
        resource_type="tenant",
        resource_id=membership.tenant_id,
        metadata={"plan_code": "astra_free"},
    )
    db.commit()
    return _auth_response(db, current_user)


@router.get("/auth/google/start", response_model=AstraGoogleStartRead)
def google_start(
    request: Request,
    db: DbSession,
    turnstile_token: str = "",
    device_id: str = "",
) -> AstraGoogleStartRead:
    _require_bff(request)
    config = runtime_settings(db)
    if not config.astra_google_auth_enabled:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured yet")
    ip = request_ip(request)
    resolved_device = request_device_id(request, device_id)
    try:
        verify_turnstile(token=turnstile_token, remote_ip=ip, settings=config)
        velocity = velocity_check(
            bucket="google-start-ip-hour",
            identifier=ip,
            limit=config.astra_google_start_ip_limit_per_hour,
            window_seconds=3600,
            settings=config,
        )
    except CommercialSecurityError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not velocity.allowed:
        record_risk_event(
            db,
            event_type="google_signin_velocity_blocked",
            risk_score=80,
            reasons=["google_start_velocity_limit"],
            ip=ip,
            device_id=resolved_device,
            metadata={"retry_after_seconds": velocity.retry_after_seconds},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait before trying again.",
            headers={"Retry-After": str(velocity.retry_after_seconds)},
        )
    state = create_short_lived_token(
        user_id="astra-oauth",
        session_version=0,
        token_type="astra_oauth_state",
        expires_seconds=600,
        extra_claims={"return_to": "/", "device_present": bool(resolved_device)},
    )
    query = urlencode(
        {
            "client_id": config.astra_google_client_id,
            "redirect_uri": config.astra_google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return AstraGoogleStartRead(authorization_url=f"{config.astra_google_authorization_url}?{query}")


@router.get("/auth/google/callback", response_model=AuthResponse)
def google_callback(code: str, state: str, request: Request, db: DbSession) -> AuthResponse:
    _require_bff(request)
    config = runtime_settings(db)
    if not config.astra_google_auth_enabled:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured yet")
    try:
        state_claims = decode_typed_token(state, expected_type="astra_oauth_state")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Google sign-in state is invalid or expired") from exc

    try:
        response = httpx.post(
            config.astra_google_token_url,
            data={
                "code": code,
                "client_id": config.astra_google_client_id,
                "client_secret": config.astra_google_client_secret,
                "redirect_uri": config.astra_google_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=20.0,
        )
        response.raise_for_status()
        token_payload = response.json()
        id_token = str(token_payload.get("id_token") or "")
        if not id_token:
            raise ValueError("Google token response did not include an ID token")
        jwks_client = jwt.PyJWKClient(config.astra_google_jwks_url)
        signing_key = jwks_client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=config.astra_google_client_id,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail="Google sign-in could not be verified") from exc

    if claims.get("iss") not in {"https://accounts.google.com", "accounts.google.com"}:
        raise HTTPException(status_code=401, detail="Google sign-in issuer is invalid")
    if claims.get("email_verified") is not True:
        raise HTTPException(status_code=401, detail="Google account email is not verified")
    subject = str(claims.get("sub") or "").strip()
    normalized_email = str(claims.get("email") or "").strip().lower()
    hosted_domain = str(claims.get("hd") or "").strip().lower() or None
    if not subject or not normalized_email:
        raise HTTPException(status_code=401, detail="Google account identity is incomplete")
    if is_disposable_email(normalized_email) or not google_account_allowed(
        email=normalized_email,
        hosted_domain=hosted_domain,
        policy=config.astra_google_account_policy,
    ):
        record_risk_event(
            db,
            event_type="google_account_policy_blocked",
            risk_score=95,
            reasons=["unsupported_or_disposable_google_domain"],
            email=normalized_email,
            ip=request_ip(request),
            metadata={"hosted_domain_present": bool(hosted_domain)},
        )
        db.commit()
        raise HTTPException(
            status_code=403,
            detail="Use a verified Gmail or approved Google Workspace business account.",
        )
    full_name = str(claims.get("name") or normalized_email.split("@", 1)[0]).strip()[:160]

    identity = db.scalar(
        select(ExternalIdentity).where(
            ExternalIdentity.provider == "google",
            ExternalIdentity.subject == subject,
        )
    )
    created = False
    if identity is not None:
        user = db.get(User, identity.user_id)
        if user is None or not user.is_active:
            raise HTTPException(status_code=403, detail="This account is inactive")
        conflict = db.scalar(
            select(User).where(User.email == normalized_email, User.id != user.id)
        )
        if conflict is not None:
            raise HTTPException(status_code=409, detail="This Google email is already linked to another account")
        user.email = normalized_email
        user.full_name = full_name or user.full_name
    else:
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            user = User(
                email=normalized_email,
                full_name=full_name or "Astra User",
                password_hash=random_unusable_password_hash(),
                is_active=True,
                is_platform_admin=False,
            )
            db.add(user)
            db.flush()
            created = True
        elif not user.is_active:
            raise HTTPException(status_code=403, detail="This account is inactive")
        existing_google = db.scalar(
            select(ExternalIdentity).where(
                ExternalIdentity.user_id == user.id,
                ExternalIdentity.provider == "google",
            )
        )
        if existing_google is not None and existing_google.subject != subject:
            record_risk_event(
                db,
                event_type="google_identity_collision",
                risk_score=100,
                reasons=["user_already_linked_to_different_google_subject"],
                user_id=user.id,
                email=normalized_email,
                ip=request_ip(request),
            )
            db.commit()
            raise HTTPException(status_code=409, detail="This account is already linked to another Google identity")
        identity = existing_google or ExternalIdentity(
            user_id=user.id,
            provider="google",
            subject=subject,
            email=normalized_email,
            email_verified=True,
            hosted_domain=hosted_domain,
            identity_metadata={"raw_id_token_persisted": False},
        )
        db.add(identity)

    identity.email = normalized_email
    identity.email_verified = True
    identity.hosted_domain = hosted_domain
    identity.last_login_at = datetime.now(UTC)
    identity.identity_metadata = {
        **dict(identity.identity_metadata or {}),
        "issuer": str(claims.get("iss") or ""),
        "google_workspace": bool(hosted_domain),
        "raw_id_token_persisted": False,
    }
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Google identity is already linked to another account") from exc

    membership = ensure_astra_personal_workspace(db, user)
    record_audit_event(
        db,
        tenant_id=membership.tenant_id,
        actor_user_id=user.id,
        action="astra.auth.google",
        resource_type="user",
        resource_id=user.id,
        metadata={
            "account_created": created,
            "scopes": ["openid", "email", "profile"],
            "google_subject_persisted": True,
            "raw_token_persisted": False,
            "hosted_domain": hosted_domain or "gmail.com",
            "oauth_state_device_present": bool(state_claims.get("device_present")),
        },
    )
    db.commit()
    return _auth_response(db, user)


@router.post("/workspaces/{workspace}/import-guest", response_model=AstraImportGuestRead)
def import_guest_conversation(
    payload: AstraImportGuestRequest,
    db: DbSession,
    access: WorkspaceAccess = Depends(require_permission("ai.execute")),
) -> AstraImportGuestRead:
    conversation = AIWorkspaceConversation(
        tenant_id=access.membership.tenant_id,
        created_by_user_id=access.user.id,
        conversation_key=f"astra-import-{uuid4()}",
        title=(payload.prompt.strip()[:72] or "Astra conversation"),
        mode="chat",
        status="active",
        conversation_metadata={
            **payload.metadata,
            "surface": "astra-public-chat",
            "imported_guest_turn": True,
            "external_actions": False,
            "persistent_history": True,
        },
    )
    db.add(conversation)
    db.flush()
    db.add_all(
        [
            AIWorkspaceMessage(
                tenant_id=access.membership.tenant_id,
                conversation_id=conversation.id,
                role="user",
                content=payload.prompt.strip(),
                message_metadata={"surface": "astra-public-chat", "imported_guest_turn": True},
            ),
            AIWorkspaceMessage(
                tenant_id=access.membership.tenant_id,
                conversation_id=conversation.id,
                role="assistant",
                content=payload.answer.strip(),
                message_metadata={"surface": "astra-public-chat", "imported_guest_turn": True, "guest_execution_replayed": False},
            ),
        ]
    )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="astra.guest_conversation.imported",
        resource_type="ai_workspace_conversation",
        resource_id=conversation.id,
        metadata={"external_actions": False},
    )
    db.commit()
    return AstraImportGuestRead(conversation_id=conversation.id)


@router.post("/sso/ticket", response_model=AstraSsoTicketRead)
def create_sso_ticket(payload: AstraSsoTicketCreate, current_user: CurrentUser, db: DbSession) -> AstraSsoTicketRead:
    membership = get_membership_for_workspace(
        db,
        user_id=current_user.id,
        workspace_slug=payload.target_workspace.strip().lower(),
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Business OS workspace not found for this account")
    subscription = db.execute(
        select(TenantSubscription, SubscriptionPlan)
        .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
        .where(TenantSubscription.tenant_id == membership.tenant_id)
    ).first()
    if subscription is None or subscription[0].status not in {"active", "trialing"}:
        raise HTTPException(status_code=403, detail="Business OS subscription is not active")
    if subscription[1].code in ASTRA_PLAN_CODES:
        raise HTTPException(status_code=400, detail="Astra personal workspaces do not use the Business OS SSO handoff")
    expires_at = datetime.now(UTC) + timedelta(seconds=120)
    row = AstraSsoTicket(
        user_id=current_user.id,
        target_workspace=membership.tenant.slug,
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    ticket = create_short_lived_token(
        user_id=current_user.id,
        session_version=current_user.session_version,
        token_type="astra_business_sso",
        expires_seconds=120,
        extra_claims={"sso_id": row.id, "workspace": membership.tenant.slug},
    )
    db.commit()
    return AstraSsoTicketRead(ticket=ticket)


@router.post("/sso/exchange", response_model=AuthResponse)
def exchange_sso_ticket(payload: AstraSsoExchangeRequest, db: DbSession) -> AuthResponse:
    try:
        claims = decode_typed_token(payload.ticket, expected_type="astra_business_sso")
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="SSO ticket is invalid or expired") from exc
    sso_id = str(claims.get("sso_id") or "")
    workspace = str(claims.get("workspace") or "")
    row = db.get(AstraSsoTicket, sso_id)
    if row is None or row.used_at is not None or row.target_workspace != workspace:
        raise HTTPException(status_code=401, detail="SSO ticket has already been used or is invalid")
    now = datetime.now(UTC)
    expires_at = row.expires_at if row.expires_at.tzinfo is not None else row.expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="SSO ticket has expired")
    user = load_user_with_memberships(db, row.user_id)
    if user is None or not user.is_active or int(claims.get("sv", -1)) != user.session_version:
        raise HTTPException(status_code=401, detail="SSO account session is no longer valid")
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=workspace)
    if membership is None:
        raise HTTPException(status_code=403, detail="Workspace access is no longer available")
    row.used_at = now
    db.commit()
    return _auth_response(db, user)
