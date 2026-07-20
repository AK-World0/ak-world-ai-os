from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import select

from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import DeveloperAPIKey, DeveloperAPIRequest
from app.models.access import utc_now
from app.schemas.developer_api import (
    DeveloperAPIKeyCreate,
    DeveloperAPIKeyCreated,
    DeveloperAPIKeyRead,
    IntelligenceCommandCreate,
    IntelligenceCommandRead,
    IntelligenceUsageRead,
)
from app.services.ai_gateway import AIGatewayError
from app.services.audit import record_audit_event
from app.services.developer_api import (
    DeveloperAPIError,
    authenticate_api_key,
    enforce_api_key_limits,
    generate_api_key_secret,
)
from app.services.entitlements import tenant_has_module
from app.services.agent_quality_engine import expected_quality_passes
from app.services.intelligence_orchestrator import execute_intelligence_command
from app.services.quotas import QuotaExceededError, ensure_quota_available


router = APIRouter(prefix="/workspaces/{workspace}/developer", tags=["developer-platform"])
public_router = APIRouter(prefix="/developer", tags=["ak-world-intelligence-api"])


def serialize_key(item: DeveloperAPIKey) -> DeveloperAPIKeyRead:
    return DeveloperAPIKeyRead(
        id=item.id,
        name=item.name,
        key_prefix=item.key_prefix,
        status=item.status,
        scopes=list(item.scopes or []),
        rate_limit_per_minute=item.rate_limit_per_minute,
        monthly_request_limit=item.monthly_request_limit,
        last_used_at=item.last_used_at,
        expires_at=item.expires_at,
        revoked_at=item.revoked_at,
        created_at=item.created_at,
    )


@router.get("/api-keys", response_model=list[DeveloperAPIKeyRead])
def list_api_keys(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))],
) -> list[DeveloperAPIKeyRead]:
    items = db.scalars(
        select(DeveloperAPIKey)
        .where(DeveloperAPIKey.tenant_id == access.membership.tenant_id)
        .order_by(DeveloperAPIKey.created_at.desc())
    ).all()
    return [serialize_key(item) for item in items]


@router.post("/api-keys", response_model=DeveloperAPIKeyCreated, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: DeveloperAPIKeyCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))],
) -> DeveloperAPIKeyCreated:
    active_count = len(db.scalars(select(DeveloperAPIKey).where(
        DeveloperAPIKey.tenant_id == access.membership.tenant_id,
        DeveloperAPIKey.status == "active",
    )).all())
    if active_count >= 20:
        raise HTTPException(status_code=409, detail="Maximum active AK World API key count reached for this workspace")

    secret_key, prefix, key_hash = generate_api_key_secret()
    item = DeveloperAPIKey(
        tenant_id=access.membership.tenant_id,
        created_by_user_id=access.user.id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        status="active",
        scopes=payload.scopes,
        rate_limit_per_minute=payload.rate_limit_per_minute,
        monthly_request_limit=payload.monthly_request_limit,
        expires_at=payload.expires_at,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="developer.api_key.created",
        resource_type="developer_api_key",
        resource_id=item.id,
        metadata={
            "key_prefix": item.key_prefix,
            "scopes": item.scopes,
            "rate_limit_per_minute": item.rate_limit_per_minute,
            "monthly_request_limit": item.monthly_request_limit,
            "plaintext_secret_persisted": False,
        },
    )
    db.commit()
    db.refresh(item)
    return DeveloperAPIKeyCreated(**serialize_key(item).model_dump(), secret_key=secret_key)


@router.post("/api-keys/{key_id}/revoke", response_model=DeveloperAPIKeyRead)
def revoke_api_key(
    key_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("integrations.manage"))],
) -> DeveloperAPIKeyRead:
    item = db.scalar(select(DeveloperAPIKey).where(
        DeveloperAPIKey.id == key_id,
        DeveloperAPIKey.tenant_id == access.membership.tenant_id,
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="AK World API key not found")
    if item.status != "revoked":
        item.status = "revoked"
        item.revoked_at = utc_now()
        record_audit_event(
            db,
            tenant_id=access.membership.tenant_id,
            actor_user_id=access.user.id,
            action="developer.api_key.revoked",
            resource_type="developer_api_key",
            resource_id=item.id,
            metadata={"key_prefix": item.key_prefix},
        )
        db.commit()
        db.refresh(item)
    return serialize_key(item)


def _extract_api_key(x_ak_api_key: str | None, authorization: str | None) -> str:
    if x_ak_api_key and x_ak_api_key.strip():
        return x_ak_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    raise HTTPException(status_code=401, detail="Missing AK World API key")


@public_router.post("/command", response_model=IntelligenceCommandRead)
def intelligence_command(
    payload: IntelligenceCommandCreate,
    db: DbSession,
    x_ak_api_key: Annotated[str | None, Header(alias="X-AK-API-Key")] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> IntelligenceCommandRead:
    started = time.perf_counter()
    request_id = str(uuid.uuid4())
    record: DeveloperAPIRequest | None = None

    try:
        principal = authenticate_api_key(db, _extract_api_key(x_ak_api_key, authorization))
        enforce_api_key_limits(db, principal.api_key)
        if not tenant_has_module(db, tenant_id=principal.tenant.id, module_key="ai_api"):
            raise DeveloperAPIError("Current subscription does not include AK World Intelligence API access")

        expected_ai_calls = expected_quality_passes(payload.quality_mode)
        ensure_quota_available(
            db,
            tenant_id=principal.tenant.id,
            resource="ai_credits_monthly",
            increment=expected_ai_calls,
        )

        record = DeveloperAPIRequest(
            tenant_id=principal.tenant.id,
            api_key_id=principal.api_key.id,
            request_id=request_id,
            endpoint="/developer/command",
            capability=payload.capability,
            quality_mode=payload.quality_mode,
            status="started",
            request_metadata={
                **payload.metadata,
                "input_persisted": False,
                "provider_hidden": True,
                "external_actions": False,
            },
        )
        db.add(record)
        db.flush()

        result = execute_intelligence_command(
            db,
            tenant_id=principal.tenant.id,
            user_id=principal.user.id,
            input_text=payload.input,
            requested_capability=payload.capability,
            quality_mode=payload.quality_mode,
            idempotency_key=f"dev:{principal.api_key.id}:{payload.idempotency_key}" if payload.idempotency_key else None,
            request_metadata={
                **payload.metadata,
                "requested_via": "ak_world_developer_api",
                "developer_request_id": request_id,
                "developer_api_key_id": principal.api_key.id,
            },
        )
        execution = result.final_execution
        record.capability = result.capability
        record.status = execution.status
        record.http_status = 200 if execution.status == "completed" else 502
        record.ai_execution_id = execution.id
        record.cost_microusd = result.usage["cost_microusd"]
        record.latency_ms = round((time.perf_counter() - started) * 1000)
        record.request_metadata = {
            **dict(record.request_metadata or {}),
            "execution_scope": result.execution_scope,
            "quality_passes": result.quality_passes,
            "first_pass_execution_id": result.metadata["first_pass_execution_id"],
            "aggregate_usage": result.usage,
        }
        record_audit_event(
            db,
            tenant_id=principal.tenant.id,
            actor_user_id=principal.user.id,
            action="developer.intelligence.command.completed",
            resource_type="developer_api_request",
            resource_id=record.id,
            outcome="success" if execution.status == "completed" else "failure",
            metadata={
                "request_id": request_id,
                "capability": result.capability,
                "quality_mode": payload.quality_mode,
                "quality_passes": result.quality_passes,
                "execution_scope": result.execution_scope,
                "provider_hidden": True,
                "external_actions": False,
                "aggregate_usage": result.usage,
            },
        )
        db.commit()

        return IntelligenceCommandRead(
            request_id=request_id,
            capability=result.capability,
            quality_mode=payload.quality_mode,
            execution_scope=result.execution_scope,
            status=execution.status,
            result=execution.output_text,
            execution_id=execution.id,
            quality_passes=result.quality_passes,
            usage=IntelligenceUsageRead(
                input_tokens=result.usage["input_tokens"],
                output_tokens=result.usage["output_tokens"],
                total_tokens=result.usage["total_tokens"],
                cost_microusd=result.usage["cost_microusd"],
            ),
            metadata=result.metadata,
        )
    except QuotaExceededError as exc:
        db.rollback()
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except DeveloperAPIError as exc:
        db.rollback()
        raise HTTPException(status_code=401 if "key" in str(exc).lower() else 403, detail=str(exc)) from exc
    except AIGatewayError as exc:
        if record is not None:
            record.status = "failed"
            record.http_status = 400
            record.error_code = "ai_gateway_error"
            record.latency_ms = round((time.perf_counter() - started) * 1000)
            db.commit()
        else:
            db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
