from __future__ import annotations

import hashlib
import json
import secrets
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    IntegrationAttachmentMetadata,
    IntegrationConnection,
    IntegrationCredential,
    IntegrationHealthCheck,
    IntegrationOAuthSession,
    IntegrationProvider,
    IntegrationSyncRun,
    IntegrationWebhookEndpoint,
    IntegrationWebhookReceipt,
    CalendarEventMirror,
    IntegrationRoutingRule,
    IntegrationRouteDecision,
    JobRun,
)
from app.schemas.integrations import (
    AttachmentMetadataRead,
    ConnectionCreate,
    ConnectionRead,
    ConnectionUpdate,
    CredentialCreate,
    CredentialRead,
    GmailConnectionStatus,
    GmailSyncJobRead,
    GmailSyncRequest,
    CalendarSyncRequest,
    CalendarEventRead,
    RoutingRuleCreate,
    RoutingRuleRead,
    RouteDecisionRead,
    ConnectorMonitoringRead,
    HealthCheckRead,
    IntegrationOverview,
    OAuthCallbackRequest,
    OAuthStartRead,
    OAuthStartRequest,
    ProviderRead,
    SandboxIngestionRequest,
    SyncRunRead,
    WebhookEndpointCreate,
    WebhookEndpointRead,
)
from app.services.audit import record_audit_event
from app.services.gmail_connector import build_gmail_authorization_url, exchange_authorization_code
from app.services.google_calendar_connector import (
    build_google_calendar_authorization_url,
    exchange_google_calendar_authorization_code,
)
from app.services.job_runtime import append_job_event
from app.services.integration_security import (
    create_pkce_pair,
    decrypt_secret,
    encrypt_secret,
    token_hash,
    verify_webhook_signature,
)
from app.services.integrations import ensure_provider_catalog, ingest_sandbox_events
from app.services.quotas import QuotaExceededError, ensure_quota_available

router = APIRouter(prefix="/workspaces/{workspace}/integrations", tags=["integrations"])
public_router = APIRouter(prefix="/integrations/webhooks", tags=["integration-webhooks"])


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def not_found(label: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{label} not found")


def tenant_id(access: WorkspaceAccess) -> str:
    return access.membership.tenant_id


def provider_map(db: DbSession) -> dict[str, IntegrationProvider]:
    return {item.id: item for item in db.scalars(select(IntegrationProvider)).all()}


def serialize_connection(db: DbSession, item: IntegrationConnection) -> ConnectionRead:
    provider = db.get(IntegrationProvider, item.provider_id)
    credential_count = db.scalar(select(func.count(IntegrationCredential.id)).where(IntegrationCredential.connection_id == item.id)) or 0
    webhook_count = db.scalar(select(func.count(IntegrationWebhookEndpoint.id)).where(IntegrationWebhookEndpoint.connection_id == item.id)) or 0
    assert provider is not None
    return ConnectionRead(
        id=item.id,
        provider_id=item.provider_id,
        provider_key=provider.provider_key,
        provider_name=provider.display_name,
        category=provider.category,
        auth_type=provider.auth_type,
        channel_id=item.channel_id,
        connection_key=item.connection_key,
        display_name=item.display_name,
        status=item.status,
        environment=item.environment,
        mode=item.mode,
        external_account_id=item.external_account_id,
        scopes=list(item.scopes or []),
        sync_cursor=item.sync_cursor,
        rate_limit_limit=item.rate_limit_limit,
        rate_limit_remaining=item.rate_limit_remaining,
        rate_limit_reset_at=item.rate_limit_reset_at,
        last_sync_at=item.last_sync_at,
        last_health_at=item.last_health_at,
        last_error=item.last_error,
        metadata=dict(item.connection_metadata or {}),
        credential_count=int(credential_count),
        webhook_count=int(webhook_count),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_credential(item: IntegrationCredential) -> CredentialRead:
    return CredentialRead(
        id=item.id,
        connection_id=item.connection_id,
        credential_key=item.credential_key,
        secret_kind=item.secret_kind,
        secret_fingerprint=item.secret_fingerprint,
        key_version=item.key_version,
        status=item.status,
        expires_at=item.expires_at,
        last_used_at=item.last_used_at,
        rotated_at=item.rotated_at,
        rotation_count=item.rotation_count,
        metadata=dict(item.credential_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )



def aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)

def get_connection(db: DbSession, tenant: str, item_id: str) -> IntegrationConnection:
    item = db.scalar(select(IntegrationConnection).where(IntegrationConnection.id == item_id, IntegrationConnection.tenant_id == tenant))
    if item is None:
        raise not_found("Integration connection")
    return item


@router.get("/overview", response_model=IntegrationOverview)
def overview(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> IntegrationOverview:
    ensure_provider_catalog(db)
    tenant = tenant_id(access)
    connections = db.scalars(select(IntegrationConnection).where(IntegrationConnection.tenant_id == tenant)).all()
    now = datetime.now(UTC)
    runs = db.scalars(select(IntegrationSyncRun).where(IntegrationSyncRun.tenant_id == tenant, IntegrationSyncRun.started_at >= now - timedelta(hours=24))).all()
    return IntegrationOverview(
        providers=db.scalar(select(func.count(IntegrationProvider.id)).where(IntegrationProvider.is_active.is_(True))) or 0,
        connections=len(connections),
        connected=sum(1 for item in connections if item.status == "connected"),
        degraded=sum(1 for item in connections if item.status == "degraded"),
        credentials=db.scalar(select(func.count(IntegrationCredential.id)).where(IntegrationCredential.tenant_id == tenant)) or 0,
        webhooks=db.scalar(select(func.count(IntegrationWebhookEndpoint.id)).where(IntegrationWebhookEndpoint.tenant_id == tenant)) or 0,
        sync_runs_24h=len(runs),
        imported_24h=sum(item.items_imported for item in runs),
        failed_24h=sum(item.items_failed for item in runs),
        sandbox_only=not get_settings().gmail_live_readonly_enabled,
        live_readonly_available=get_settings().gmail_live_readonly_enabled,
        provider_status_counts=dict(Counter(item.status for item in connections)),
    )


@router.get("/live-readonly-status", response_model=dict[str, bool])
def live_readonly_status(access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> dict[str, bool]:
    del access
    config = get_settings()
    return {
        "gmail": config.gmail_live_readonly_enabled,
        "google_calendar": config.google_calendar_live_readonly_enabled,
    }


@router.get("/providers", response_model=list[ProviderRead])
def list_providers(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[ProviderRead]:
    ensure_provider_catalog(db)
    db.commit()
    items = db.scalars(select(IntegrationProvider).where(IntegrationProvider.is_active.is_(True)).order_by(IntegrationProvider.display_name)).all()
    return [ProviderRead(
        id=item.id, provider_key=item.provider_key, display_name=item.display_name, category=item.category,
        auth_type=item.auth_type, capabilities=list(item.capabilities or []), default_scopes=list(item.default_scopes or []),
        supports_inbound=item.supports_inbound, supports_outbound=item.supports_outbound, is_active=item.is_active,
    ) for item in items]


@router.get("/connections", response_model=list[ConnectionRead])
def list_connections(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[ConnectionRead]:
    items = db.scalars(select(IntegrationConnection).where(IntegrationConnection.tenant_id == tenant_id(access)).order_by(IntegrationConnection.created_at.desc())).all()
    return [serialize_connection(db, item) for item in items]


@router.post("/connections", response_model=ConnectionRead, status_code=status.HTTP_201_CREATED)
def create_connection(payload: ConnectionCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> ConnectionRead:
    ensure_provider_catalog(db)
    tenant = tenant_id(access)
    try:
        ensure_quota_available(db, tenant_id=tenant, resource="integrations")
    except QuotaExceededError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    provider = db.scalar(select(IntegrationProvider).where(IntegrationProvider.provider_key == payload.provider_key, IntegrationProvider.is_active.is_(True)))
    if provider is None:
        raise not_found("Provider")
    config = get_settings()
    environment = payload.environment
    live_provider_enabled = (
        provider.provider_key == "gmail" and config.gmail_live_readonly_enabled
    ) or (
        provider.provider_key == "google_calendar" and config.google_calendar_live_readonly_enabled
    )
    if environment == "staging" and not live_provider_enabled:
        raise conflict("Staging live read-only connections are not enabled for this provider")
    scopes = payload.scopes or list(provider.default_scopes or [])
    if provider.provider_key == "gmail":
        scopes = [config.gmail_readonly_scope]
    elif provider.provider_key == "google_calendar":
        scopes = [config.google_calendar_readonly_scope]
    item = IntegrationConnection(
        tenant_id=tenant, provider_id=provider.id, connection_key=payload.connection_key,
        display_name=payload.display_name, environment=environment, mode="read_only",
        external_account_id=payload.external_account_id, scopes=scopes,
        rate_limit_limit=payload.rate_limit_limit, rate_limit_remaining=payload.rate_limit_limit,
        connection_metadata={**payload.metadata, "outbound_enabled": False, "foundation_sprint": 12, "live_readonly": environment == "staging"},
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("A connection with this key already exists") from exc
    record_audit_event(db, action="integration.connection.created", resource_type="integration_connection", tenant_id=tenant, actor_user_id=access.user.id, resource_id=item.id, metadata={"provider": provider.provider_key, "mode": "read_only", "environment": environment})
    db.commit()
    return serialize_connection(db, item)


@router.patch("/connections/{connection_id}", response_model=ConnectionRead)
def update_connection(connection_id: str, payload: ConnectionUpdate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> ConnectionRead:
    item = get_connection(db, tenant_id(access), connection_id)
    updates = payload.model_dump(exclude_unset=True)
    if "metadata" in updates:
        item.connection_metadata = updates.pop("metadata")
    for key, value in updates.items():
        setattr(item, key, value)
    item.mode = "read_only"
    record_audit_event(db, action="integration.connection.updated", resource_type="integration_connection", tenant_id=item.tenant_id, actor_user_id=access.user.id, resource_id=item.id, metadata={"fields": sorted(updates), "outbound_enabled": False})
    db.commit()
    return serialize_connection(db, item)


@router.post("/connections/{connection_id}/credentials", response_model=CredentialRead, status_code=status.HTTP_201_CREATED)
def create_credential(connection_id: str, payload: CredentialCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> CredentialRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    encrypted, fingerprint = encrypt_secret(payload.secret_payload)
    item = IntegrationCredential(tenant_id=tenant, connection_id=connection.id, credential_key=payload.credential_key, secret_kind=payload.secret_kind, encrypted_payload=encrypted, secret_fingerprint=fingerprint, expires_at=payload.expires_at, credential_metadata=payload.metadata)
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("A credential with this key already exists") from exc
    connection.status = "configured"
    record_audit_event(db, action="integration.credential.created", resource_type="integration_credential", tenant_id=tenant, actor_user_id=access.user.id, resource_id=item.id, metadata={"connection_id": connection.id, "secret_kind": item.secret_kind, "fingerprint": fingerprint[:12], "secret_exposed": False})
    db.commit()
    return serialize_credential(item)


@router.get("/connections/{connection_id}/credentials", response_model=list[CredentialRead])
def list_credentials(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> list[CredentialRead]:
    tenant = tenant_id(access)
    get_connection(db, tenant, connection_id)
    items = db.scalars(select(IntegrationCredential).where(IntegrationCredential.tenant_id == tenant, IntegrationCredential.connection_id == connection_id).order_by(IntegrationCredential.created_at.desc())).all()
    return [serialize_credential(item) for item in items]


@router.post("/connections/{connection_id}/oauth/start", response_model=OAuthStartRead, status_code=status.HTTP_201_CREATED)
def oauth_start(connection_id: str, payload: OAuthStartRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> OAuthStartRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.auth_type != "oauth2_pkce":
        raise conflict("This provider does not use OAuth PKCE")

    config = get_settings()
    provider_key = provider.provider_key
    live = connection.environment == "staging" and (
        (provider_key == "gmail" and config.gmail_live_readonly_enabled)
        or (provider_key == "google_calendar" and config.google_calendar_live_readonly_enabled)
    )
    if connection.environment == "staging" and not live:
        raise conflict("Live read-only OAuth is not enabled for this provider")
    if live and payload.redirect_uri not in config.gmail_oauth_redirect_uris:
        raise HTTPException(status_code=400, detail="OAuth redirect URI is not allowed")

    if provider_key == "gmail":
        scopes = [config.gmail_readonly_scope]
    elif provider_key == "google_calendar":
        scopes = [config.google_calendar_readonly_scope]
    else:
        scopes = payload.scopes or list(provider.default_scopes or [])

    state_value = secrets.token_urlsafe(32)
    verifier, challenge = create_pkce_pair()
    expires = datetime.now(UTC) + timedelta(minutes=10)
    item = IntegrationOAuthSession(
        tenant_id=tenant,
        connection_id=connection.id,
        state_hash=token_hash(state_value),
        verifier_hash=token_hash(verifier),
        code_challenge=challenge,
        redirect_uri=payload.redirect_uri,
        scopes=scopes,
        expires_at=expires,
    )
    db.add(item)
    db.flush()

    if live and provider_key == "gmail":
        url = build_gmail_authorization_url(
            state=state_value,
            code_challenge=challenge,
            redirect_uri=payload.redirect_uri,
            settings=config,
        )
    elif live and provider_key == "google_calendar":
        url = build_google_calendar_authorization_url(
            state=state_value,
            code_challenge=challenge,
            redirect_uri=payload.redirect_uri,
            settings=config,
        )
    else:
        url = f"https://sandbox.invalid/oauth/authorize?state={state_value}&code_challenge={challenge}&code_challenge_method=S256"

    record_audit_event(
        db,
        action="integration.oauth.started",
        resource_type="integration_oauth_session",
        tenant_id=tenant,
        actor_user_id=access.user.id,
        resource_id=item.id,
        metadata={
            "connection_id": connection.id,
            "provider": provider_key,
            "pkce": True,
            "sandbox": not live,
            "read_only": True,
            "scopes": scopes,
        },
    )
    db.commit()
    return OAuthStartRead(
        session_id=item.id,
        state=state_value,
        code_verifier=verifier,
        code_challenge=challenge,
        authorization_url=url,
        expires_at=expires,
        sandbox_only=not live,
        live_readonly_available=live,
    )


@router.post("/connections/{connection_id}/oauth/callback", response_model=ConnectionRead)
def oauth_callback(connection_id: str, payload: OAuthCallbackRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> ConnectionRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    session = db.scalar(select(IntegrationOAuthSession).where(
        IntegrationOAuthSession.connection_id == connection.id,
        IntegrationOAuthSession.tenant_id == tenant,
        IntegrationOAuthSession.state_hash == token_hash(payload.state),
    ))
    if session is None or session.used_at is not None or aware(session.expires_at) < datetime.now(UTC):
        raise conflict("OAuth session is invalid, expired or already used")
    if session.verifier_hash != token_hash(payload.code_verifier):
        raise HTTPException(status_code=400, detail="PKCE verifier mismatch")

    provider = db.get(IntegrationProvider, connection.provider_id)
    config = get_settings()
    provider_key = provider.provider_key if provider is not None else ""
    live = connection.environment == "staging" and (
        (provider_key == "gmail" and config.gmail_live_readonly_enabled)
        or (provider_key == "google_calendar" and config.google_calendar_live_readonly_enabled)
    )
    if connection.environment == "staging" and not live:
        raise conflict("Live read-only OAuth is not enabled for this provider")

    if provider_key == "gmail":
        expected_scope = config.gmail_readonly_scope
    elif provider_key == "google_calendar":
        expected_scope = config.google_calendar_readonly_scope
    else:
        expected_scope = ""

    if live and expected_scope not in (session.scopes or []):
        raise HTTPException(status_code=400, detail="OAuth session does not contain the approved read-only scope")

    session.used_at = datetime.now(UTC)
    if live:
        try:
            if provider_key == "gmail":
                token_payload = exchange_authorization_code(
                    authorization_code=payload.authorization_code,
                    code_verifier=payload.code_verifier,
                    redirect_uri=session.redirect_uri,
                    settings=config,
                )
            else:
                token_payload = exchange_google_calendar_authorization_code(
                    authorization_code=payload.authorization_code,
                    code_verifier=payload.code_verifier,
                    redirect_uri=session.redirect_uri,
                    settings=config,
                )
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Google OAuth token exchange failed: {exc}") from exc

        if not token_payload.get("refresh_token"):
            raise HTTPException(status_code=400, detail="Google did not return a refresh token; reconnect with consent prompt")

        granted_scope_value = str(token_payload.get("scope") or expected_scope)
        granted_scopes = set(granted_scope_value.split())
        if expected_scope not in granted_scopes:
            raise HTTPException(status_code=400, detail="Google did not grant the approved read-only scope")

        expires_at = datetime.now(UTC) + timedelta(seconds=max(60, int(token_payload.get("expires_in") or 3600)))
        secret_payload = {
            "access_token": token_payload.get("access_token"),
            "refresh_token": token_payload.get("refresh_token"),
            "token_type": token_payload.get("token_type", "Bearer"),
            "scope": granted_scope_value,
        }
        encrypted, fingerprint = encrypt_secret(secret_payload)
        credential = db.scalar(select(IntegrationCredential).where(
            IntegrationCredential.tenant_id == tenant,
            IntegrationCredential.connection_id == connection.id,
            IntegrationCredential.secret_kind == "oauth_token",
        ))
        credential_metadata = {
            "provider": provider_key,
            "read_only": True,
            "outbound_enabled": False,
            "calendar_writes": False if provider_key == "google_calendar" else None,
        }
        credential_metadata = {key: value for key, value in credential_metadata.items() if value is not None}
        if credential is None:
            credential = IntegrationCredential(
                tenant_id=tenant,
                connection_id=connection.id,
                credential_key=f"{provider_key.replace('_', '-')}-oauth-{connection.id[:8]}",
                secret_kind="oauth_token",
                encrypted_payload=encrypted,
                secret_fingerprint=fingerprint,
                expires_at=expires_at,
                credential_metadata=credential_metadata,
            )
            db.add(credential)
        else:
            credential.encrypted_payload = encrypted
            credential.secret_fingerprint = fingerprint
            credential.expires_at = expires_at
            credential.rotated_at = datetime.now(UTC)
            credential.rotation_count += 1
            credential.credential_metadata = credential_metadata

        connection.connection_metadata = {
            **dict(connection.connection_metadata or {}),
            "provider": provider_key,
            "oauth_pkce_verified": True,
            "token_exchange": "google-live-readonly",
            "outbound_enabled": False,
            "calendar_writes": False if provider_key == "google_calendar" else None,
        }
        connection.connection_metadata = {key: value for key, value in connection.connection_metadata.items() if value is not None}
        external_token_stored = True
    else:
        connection.external_account_id = f"sandbox-oauth:{hashlib.sha256(payload.authorization_code.encode()).hexdigest()[:16]}"
        connection.connection_metadata = {
            **dict(connection.connection_metadata or {}),
            "oauth_pkce_verified": True,
            "token_exchange": "sandbox-only",
            "outbound_enabled": False,
        }
        external_token_stored = False

    connection.status = "connected"
    record_audit_event(
        db,
        action="integration.oauth.completed",
        resource_type="integration_connection",
        tenant_id=tenant,
        actor_user_id=access.user.id,
        resource_id=connection.id,
        metadata={
            "provider": provider_key,
            "pkce_verified": True,
            "external_token_stored": external_token_stored,
            "read_only": True,
            "outbound_enabled": False,
        },
    )
    db.commit()
    return serialize_connection(db, connection)


@router.post("/connections/{connection_id}/webhooks", response_model=WebhookEndpointRead, status_code=status.HTTP_201_CREATED)
def create_webhook(connection_id: str, payload: WebhookEndpointCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> WebhookEndpointRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    credential = db.scalar(select(IntegrationCredential).where(IntegrationCredential.id == payload.credential_id, IntegrationCredential.tenant_id == tenant, IntegrationCredential.connection_id == connection.id, IntegrationCredential.secret_kind == "webhook_secret"))
    if credential is None:
        raise not_found("Webhook credential")
    item = IntegrationWebhookEndpoint(tenant_id=tenant, connection_id=connection.id, credential_id=credential.id, endpoint_key=payload.endpoint_key, replay_window_seconds=payload.replay_window_seconds, endpoint_metadata=payload.metadata)
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("A webhook endpoint with this key already exists") from exc
    record_audit_event(db, action="integration.webhook.created", resource_type="integration_webhook", tenant_id=tenant, actor_user_id=access.user.id, resource_id=item.id, metadata={"connection_id": connection.id, "signature_required": True})
    db.commit()
    return WebhookEndpointRead(id=item.id, connection_id=item.connection_id, credential_id=item.credential_id, endpoint_key=item.endpoint_key, status=item.status, replay_window_seconds=item.replay_window_seconds, last_event_at=item.last_event_at, metadata=dict(item.endpoint_metadata or {}), created_at=item.created_at)


@router.get("/connections/{connection_id}/webhooks", response_model=list[WebhookEndpointRead])
def list_webhooks(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[WebhookEndpointRead]:
    tenant = tenant_id(access)
    get_connection(db, tenant, connection_id)
    items = db.scalars(select(IntegrationWebhookEndpoint).where(IntegrationWebhookEndpoint.tenant_id == tenant, IntegrationWebhookEndpoint.connection_id == connection_id).order_by(IntegrationWebhookEndpoint.created_at.desc())).all()
    return [WebhookEndpointRead(id=item.id, connection_id=item.connection_id, credential_id=item.credential_id, endpoint_key=item.endpoint_key, status=item.status, replay_window_seconds=item.replay_window_seconds, last_event_at=item.last_event_at, metadata=dict(item.endpoint_metadata or {}), created_at=item.created_at) for item in items]


@router.post("/connections/{connection_id}/sandbox-ingest", response_model=SyncRunRead, status_code=status.HTTP_201_CREATED)
def sandbox_ingest(connection_id: str, payload: SandboxIngestionRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> SyncRunRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    try:
        run = ingest_sandbox_events(db, tenant_id=tenant, connection=connection, events=[item.model_dump(mode="json") for item in payload.events], actor_user_id=access.user.id)
    except ValueError as exc:
        raise conflict(str(exc)) from exc
    record_audit_event(db, action="integration.sync.completed", resource_type="integration_sync_run", tenant_id=tenant, actor_user_id=access.user.id, resource_id=run.id, metadata={"connection_id": connection.id, "items_imported": run.items_imported, "read_only": True, "external_actions": False})
    db.commit()
    return SyncRunRead(id=run.id, connection_id=run.connection_id, connection_name=connection.display_name, trigger_type=run.trigger_type, status=run.status, cursor_before=run.cursor_before, cursor_after=run.cursor_after, items_read=run.items_read, items_imported=run.items_imported, items_skipped=run.items_skipped, items_failed=run.items_failed, provider_request_count=run.provider_request_count, attachment_count=run.attachment_count, rate_limit_remaining_after=run.rate_limit_remaining_after, error_summary=run.error_summary, evidence=dict(run.evidence or {}), started_at=run.started_at, completed_at=run.completed_at)


@router.get("/sync-runs", response_model=list[SyncRunRead])
def list_sync_runs(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[SyncRunRead]:
    tenant = tenant_id(access)
    connections = {item.id: item.display_name for item in db.scalars(select(IntegrationConnection).where(IntegrationConnection.tenant_id == tenant)).all()}
    items = db.scalars(select(IntegrationSyncRun).where(IntegrationSyncRun.tenant_id == tenant).order_by(IntegrationSyncRun.started_at.desc()).limit(100)).all()
    return [SyncRunRead(id=item.id, connection_id=item.connection_id, connection_name=connections.get(item.connection_id, "Unknown"), trigger_type=item.trigger_type, status=item.status, cursor_before=item.cursor_before, cursor_after=item.cursor_after, items_read=item.items_read, items_imported=item.items_imported, items_skipped=item.items_skipped, items_failed=item.items_failed, provider_request_count=item.provider_request_count, attachment_count=item.attachment_count, rate_limit_remaining_after=item.rate_limit_remaining_after, error_summary=item.error_summary, evidence=dict(item.evidence or {}), started_at=item.started_at, completed_at=item.completed_at) for item in items]


@router.get("/connections/{connection_id}/gmail/status", response_model=GmailConnectionStatus)
def gmail_status(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> GmailConnectionStatus:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "gmail":
        raise conflict("Connection is not a Gmail connector")
    credential = db.scalar(select(IntegrationCredential).where(IntegrationCredential.tenant_id == tenant, IntegrationCredential.connection_id == connection.id, IntegrationCredential.secret_kind == "oauth_token", IntegrationCredential.status == "active").order_by(IntegrationCredential.updated_at.desc()))
    attachment_count = db.scalar(select(func.count(IntegrationAttachmentMetadata.id)).where(IntegrationAttachmentMetadata.tenant_id == tenant, IntegrationAttachmentMetadata.connection_id == connection.id)) or 0
    config = get_settings()
    return GmailConnectionStatus(connection_id=connection.id, live_readonly_enabled=config.gmail_live_readonly_enabled, connection_environment=connection.environment, connection_mode=connection.mode, approved_scope=config.gmail_readonly_scope in (connection.scopes or []), oauth_token_configured=credential is not None, token_expires_at=credential.expires_at if credential else None, token_rotation_count=credential.rotation_count if credential else 0, sync_cursor=connection.sync_cursor, last_sync_at=connection.last_sync_at, attachment_metadata_count=int(attachment_count))


@router.get("/connections/{connection_id}/calendar/status")
def calendar_status(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> dict[str, Any]:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "google_calendar":
        raise conflict("Connection is not a Google Calendar connector")
    credential = db.scalar(select(IntegrationCredential).where(
        IntegrationCredential.tenant_id == tenant,
        IntegrationCredential.connection_id == connection.id,
        IntegrationCredential.secret_kind == "oauth_token",
        IntegrationCredential.status == "active",
    ).order_by(IntegrationCredential.updated_at.desc()))
    config = get_settings()
    return {
        "connection_id": connection.id,
        "live_readonly_enabled": config.google_calendar_live_readonly_enabled,
        "connection_environment": connection.environment,
        "connection_mode": connection.mode,
        "approved_scope": config.google_calendar_readonly_scope in (connection.scopes or []),
        "oauth_token_configured": credential is not None,
        "token_expires_at": credential.expires_at if credential else None,
        "token_rotation_count": credential.rotation_count if credential else 0,
        "sync_cursor": connection.sync_cursor,
        "last_sync_at": connection.last_sync_at,
        "calendar_writes": False,
        "outbound_enabled": False,
    }


@router.post("/connections/{connection_id}/gmail/sync", response_model=GmailSyncJobRead, status_code=status.HTTP_202_ACCEPTED)
def queue_gmail_sync(connection_id: str, payload: GmailSyncRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> GmailSyncJobRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    provider = db.get(IntegrationProvider, connection.provider_id)
    config = get_settings()
    if provider is None or provider.provider_key != "gmail":
        raise conflict("Connection is not a Gmail connector")
    if not config.gmail_live_readonly_enabled or connection.environment != "staging":
        raise conflict("Live Gmail read-only sync is not enabled for this connection")
    credential = db.scalar(select(IntegrationCredential).where(IntegrationCredential.tenant_id == tenant, IntegrationCredential.connection_id == connection.id, IntegrationCredential.secret_kind == "oauth_token", IntegrationCredential.status == "active"))
    if credential is None:
        raise conflict("Gmail OAuth token is not configured")
    idem = payload.idempotency_key or f"gmail-sync:{connection.id}:{int(datetime.now(UTC).timestamp())}"
    existing = db.scalar(select(JobRun).where(JobRun.tenant_id == tenant, JobRun.idempotency_key == idem))
    if existing is not None:
        return GmailSyncJobRead(job_id=existing.id, status=existing.status, handler_key=existing.handler_key, connection_id=connection.id)
    job = JobRun(tenant_id=tenant, job_key=f"gmail-sync-{connection.id[:8]}", handler_key="integration.gmail_sync", name=f"Read-only Gmail sync · {connection.display_name}", status="queued", queue_name=config.default_queue, idempotency_key=idem, requires_approval=False, max_attempts=3, owner_type="user", owner_id=access.user.id, run_metadata={"connection_id": connection.id, "trigger_type": payload.trigger_type, "read_only": True, "outbound_enabled": False})
    db.add(job)
    db.flush()
    append_job_event(db, job, event_type="queued", message="Read-only Gmail incremental sync queued.", evidence={"connection_id": connection.id, "outbound_enabled": False})
    record_audit_event(db, action="integration.gmail.sync_queued", resource_type="job_run", tenant_id=tenant, actor_user_id=access.user.id, resource_id=job.id, metadata={"connection_id": connection.id, "read_only": True, "outbound_enabled": False})
    db.commit()
    return GmailSyncJobRead(job_id=job.id, status=job.status, handler_key=job.handler_key, connection_id=connection.id)


@router.get("/connections/{connection_id}/attachments", response_model=list[AttachmentMetadataRead])
def list_attachment_metadata(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[AttachmentMetadataRead]:
    tenant = tenant_id(access)
    get_connection(db, tenant, connection_id)
    items = db.scalars(select(IntegrationAttachmentMetadata).where(IntegrationAttachmentMetadata.tenant_id == tenant, IntegrationAttachmentMetadata.connection_id == connection_id).order_by(IntegrationAttachmentMetadata.created_at.desc()).limit(200)).all()
    return [AttachmentMetadataRead(id=item.id, connection_id=item.connection_id, customer_message_id=item.customer_message_id, provider_message_id=item.provider_message_id, filename=item.filename, mime_type=item.mime_type, size_bytes=item.size_bytes, content_id=item.content_id, is_inline=item.is_inline, download_status=item.download_status, metadata=dict(item.attachment_metadata or {}), created_at=item.created_at) for item in items]


@router.post("/connections/{connection_id}/health-check", response_model=HealthCheckRead, status_code=status.HTTP_201_CREATED)
def run_health_check(connection_id: str, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> HealthCheckRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    started = time.perf_counter()
    status_value = "healthy" if connection.status in {"configured", "connected"} else "attention"
    latency = max(1, int((time.perf_counter() - started) * 1000))
    now = datetime.now(UTC)
    item = IntegrationHealthCheck(tenant_id=tenant, connection_id=connection.id, status=status_value, latency_ms=latency, details={"sandbox": True, "read_only": True, "network_call": False, "credential_references": db.scalar(select(func.count(IntegrationCredential.id)).where(IntegrationCredential.connection_id == connection.id)) or 0})
    db.add(item)
    connection.last_health_at = now
    if status_value == "healthy":
        connection.last_error = ""
    record_audit_event(db, action="integration.health.checked", resource_type="integration_connection", tenant_id=tenant, actor_user_id=access.user.id, resource_id=connection.id, metadata={"status": status_value, "network_call": False})
    db.commit()
    return HealthCheckRead(id=item.id, connection_id=connection.id, connection_name=connection.display_name, status=item.status, latency_ms=item.latency_ms, details=dict(item.details or {}), checked_at=item.checked_at)


@router.get("/health-checks", response_model=list[HealthCheckRead])
def list_health_checks(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[HealthCheckRead]:
    tenant = tenant_id(access)
    connections = {item.id: item.display_name for item in db.scalars(select(IntegrationConnection).where(IntegrationConnection.tenant_id == tenant)).all()}
    items = db.scalars(select(IntegrationHealthCheck).where(IntegrationHealthCheck.tenant_id == tenant).order_by(IntegrationHealthCheck.checked_at.desc()).limit(100)).all()
    return [HealthCheckRead(id=item.id, connection_id=item.connection_id, connection_name=connections.get(item.connection_id, "Unknown"), status=item.status, latency_ms=item.latency_ms, details=dict(item.details or {}), checked_at=item.checked_at) for item in items]


@public_router.post("/{endpoint_id}")
async def receive_signed_webhook(endpoint_id: str, request: Request, db: DbSession, x_ak_event_id: Annotated[str, Header(min_length=1, max_length=320)], x_ak_timestamp: Annotated[int, Header()], x_ak_signature: Annotated[str, Header(min_length=32, max_length=256)]) -> dict[str, object]:
    endpoint = db.get(IntegrationWebhookEndpoint, endpoint_id)
    if endpoint is None or endpoint.status != "active":
        raise not_found("Webhook endpoint")
    credential = db.get(IntegrationCredential, endpoint.credential_id)
    if credential is None or credential.status != "active":
        raise HTTPException(status_code=401, detail="Webhook credential unavailable")
    body = await request.body()
    secret_payload = decrypt_secret(credential.encrypted_payload)
    secret = str(secret_payload.get("secret") or "")
    if not secret or not verify_webhook_signature(secret=secret, timestamp=x_ak_timestamp, raw_body=body, provided=x_ak_signature, replay_window=endpoint.replay_window_seconds):
        raise HTTPException(status_code=401, detail="Invalid webhook signature or timestamp")
    existing = db.scalar(select(IntegrationWebhookReceipt).where(IntegrationWebhookReceipt.endpoint_id == endpoint.id, IntegrationWebhookReceipt.external_event_id == x_ak_event_id))
    if existing:
        return {"accepted": True, "duplicate": True, "receipt_id": existing.id}
    payload_hash = hashlib.sha256(body).hexdigest()
    receipt = IntegrationWebhookReceipt(tenant_id=endpoint.tenant_id, endpoint_id=endpoint.id, external_event_id=x_ak_event_id, payload_hash=payload_hash, signature_valid=True, processing_status="verified", evidence={"body_bytes": len(body), "external_action": False})
    db.add(receipt)
    endpoint.last_event_at = datetime.now(UTC)
    credential.last_used_at = datetime.now(UTC)
    record_audit_event(db, action="integration.webhook.verified", resource_type="integration_webhook_receipt", tenant_id=endpoint.tenant_id, resource_id=receipt.id, metadata={"endpoint_id": endpoint.id, "event_id": x_ak_event_id, "signature_valid": True, "external_action": False})
    db.commit()
    return {"accepted": True, "duplicate": False, "receipt_id": receipt.id, "payload_hash": payload_hash}


@router.get("/calendar/events", response_model=list[CalendarEventRead])
def list_calendar_events(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[CalendarEventRead]:
    items = db.scalars(select(CalendarEventMirror).where(CalendarEventMirror.tenant_id == tenant_id(access)).order_by(CalendarEventMirror.start_at)).all()
    return [CalendarEventRead(id=i.id, connection_id=i.connection_id, external_event_id=i.external_event_id, calendar_id=i.calendar_id, title=i.title, description=i.description, location=i.location, start_at=i.start_at, end_at=i.end_at, organizer_email=i.organizer_email, attendees=list(i.attendees or []), meeting_url=i.meeting_url, provider_status=i.provider_status, visibility=i.visibility, metadata=dict(i.event_metadata or {})) for i in items]

@router.post("/connections/{connection_id}/calendar/sync", response_model=GmailSyncJobRead, status_code=status.HTTP_201_CREATED)
def queue_calendar_sync(connection_id: str, payload: CalendarSyncRequest, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> GmailSyncJobRead:
    tenant = tenant_id(access)
    connection = get_connection(db, tenant, connection_id)
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "google_calendar":
        raise conflict("Connection is not Google Calendar")
    if connection.environment == "staging":
        config = get_settings()
        if not config.google_calendar_live_readonly_enabled:
            raise conflict("Live Google Calendar read-only sync is not enabled")
        if config.google_calendar_readonly_scope not in (connection.scopes or []):
            raise conflict("Google Calendar read-only scope is not approved")
        credential = db.scalar(select(IntegrationCredential).where(
            IntegrationCredential.tenant_id == tenant,
            IntegrationCredential.connection_id == connection.id,
            IntegrationCredential.secret_kind == "oauth_token",
            IntegrationCredential.status == "active",
        ))
        if credential is None:
            raise conflict("Google Calendar OAuth token is not configured")
    elif connection.environment != "sandbox":
        raise conflict("Unsupported Google Calendar connection environment")
    idem = payload.idempotency_key or f"calendar:{connection.id}:{int(datetime.now(UTC).timestamp())}"
    job = JobRun(tenant_id=tenant_id(access), job_key=f"calendar-sync-{connection.id[:8]}-{int(datetime.now(UTC).timestamp())}", handler_key="integration.google_calendar_sync", name=f"Read-only Calendar sync: {connection.display_name}", status="queued", queue_name="default", idempotency_key=idem, requires_approval=False, max_attempts=3, run_metadata={"connection_id": connection.id, "read_only": True, "outbound_enabled": False})
    db.add(job); db.flush(); append_job_event(db, job, event_type="queued", message="Google Calendar read-only sync queued.", evidence={"connection_id": connection.id, "outbound_enabled": False}); db.commit()
    return GmailSyncJobRead(job_id=job.id, status=job.status, handler_key=job.handler_key, connection_id=connection.id)

@router.get("/routing-rules", response_model=list[RoutingRuleRead])
def list_routing_rules(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[RoutingRuleRead]:
    items=db.scalars(select(IntegrationRoutingRule).where(IntegrationRoutingRule.tenant_id==tenant_id(access)).order_by(IntegrationRoutingRule.priority)).all()
    return [RoutingRuleRead(id=i.id, rule_key=i.rule_key, name=i.name, source_type=i.source_type, destination=i.destination, priority=i.priority, enabled=i.enabled, conditions=dict(i.conditions or {}), action_mode=i.action_mode, requires_human_review=i.requires_human_review, created_at=i.created_at) for i in items]

@router.post("/routing-rules", response_model=RoutingRuleRead, status_code=status.HTTP_201_CREATED)
def create_routing_rule(payload: RoutingRuleCreate, db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))]) -> RoutingRuleRead:
    item=IntegrationRoutingRule(tenant_id=tenant_id(access), rule_key=payload.rule_key, name=payload.name, source_type=payload.source_type, destination=payload.destination, priority=payload.priority, conditions=payload.conditions, action_mode=payload.action_mode, requires_human_review=payload.requires_human_review)
    db.add(item)
    try: db.flush()
    except IntegrityError as exc: db.rollback(); raise conflict("Routing rule key already exists") from exc
    record_audit_event(db, action="integration.routing_rule.created", resource_type="integration_routing_rule", tenant_id=tenant_id(access), actor_user_id=access.user.id, resource_id=item.id, metadata={"destination": item.destination, "suggest_only": item.action_mode == "suggest_only"}); db.commit()
    return RoutingRuleRead(id=item.id, rule_key=item.rule_key, name=item.name, source_type=item.source_type, destination=item.destination, priority=item.priority, enabled=item.enabled, conditions=dict(item.conditions or {}), action_mode=item.action_mode, requires_human_review=item.requires_human_review, created_at=item.created_at)

@router.get("/routing-decisions", response_model=list[RouteDecisionRead])
def list_route_decisions(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> list[RouteDecisionRead]:
    items=db.scalars(select(IntegrationRouteDecision).where(IntegrationRouteDecision.tenant_id==tenant_id(access)).order_by(IntegrationRouteDecision.created_at.desc()).limit(100)).all()
    return [RouteDecisionRead(id=i.id, rule_id=i.rule_id, source_type=i.source_type, source_record_id=i.source_record_id, destination=i.destination, status=i.status, confidence=i.confidence, evidence=dict(i.evidence or {}), created_at=i.created_at) for i in items]

@router.get("/monitoring", response_model=ConnectorMonitoringRead)
def connector_monitoring(db: DbSession, access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.view"))]) -> ConnectorMonitoringRead:
    tenant=tenant_id(access); now=datetime.now(UTC); day=now-timedelta(hours=24)
    connections=db.scalars(select(IntegrationConnection).where(IntegrationConnection.tenant_id==tenant)).all(); runs=db.scalars(select(IntegrationSyncRun).where(IntegrationSyncRun.tenant_id==tenant, IntegrationSyncRun.started_at>=day)).all()
    upcoming=db.scalar(select(func.count(CalendarEventMirror.id)).where(CalendarEventMirror.tenant_id==tenant, CalendarEventMirror.start_at>=now)) or 0
    decisions=db.scalar(select(func.count(IntegrationRouteDecision.id)).where(IntegrationRouteDecision.tenant_id==tenant, IntegrationRouteDecision.created_at>=day)) or 0
    stale=sum(1 for c in connections if not c.last_health_at or (aware(c.last_health_at) and aware(c.last_health_at)<now-timedelta(hours=24)))
    return ConnectorMonitoringRead(total_connections=len(connections), healthy_connections=sum(1 for c in connections if c.status=="connected"), degraded_connections=sum(1 for c in connections if c.status=="degraded"), stale_connections=stale, sync_runs_24h=len(runs), failed_sync_runs_24h=sum(1 for r in runs if r.status in {"failed","completed_with_errors"}), imported_items_24h=sum(r.items_imported for r in runs), calendar_events_upcoming=int(upcoming), routing_decisions_24h=int(decisions))
