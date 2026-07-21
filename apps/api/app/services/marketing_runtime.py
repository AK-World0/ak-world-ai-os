from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIExecution,
    AIModelCatalog,
    AIProvider,
    ApprovalRequest,
    CreativeAsset,
    JobRun,
    MarketingCampaign,
    MarketingContentItem,
    Project,
    SocialPublishRequest,
)
from app.models.access import utc_now
from app.services.ai_gateway import execute_safe_text_analysis
from app.services.audit import record_audit_event
from app.services.brain_storage import get_brain_storage, normalize_key


MARKETING_GENERATION_MODE = "content_package_v1"


class MarketingRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class MarketingGenerationResult:
    campaign_id: str
    content_item_id: str
    artifact_id: str
    ai_execution_id: str
    provider_key: str
    model_key: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_microusd: int
    artifact_bytes: int
    artifact_checksum: str
    content_variant_count: int


def ensure_marketing_runtime_enabled() -> None:
    if not get_settings().marketing_runtime_enabled:
        raise MarketingRuntimeError("Marketing, Social and Creative runtime is disabled by configuration")


def ensure_marketing_ai_generation_enabled() -> None:
    settings = get_settings()
    if not settings.marketing_runtime_enabled:
        raise MarketingRuntimeError("Marketing, Social and Creative runtime is disabled by configuration")
    if not settings.marketing_ai_generation_enabled:
        raise MarketingRuntimeError("Marketing AI generation is disabled by configuration")


def marketing_artifact_object_key(
    *,
    tenant_id: str,
    campaign_id: str,
    content_item_id: str,
    artifact_id: str,
    filename: str,
) -> str:
    raw_name = Path(filename.replace("\\", "/")).name
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw_name).lstrip(".-")[:180]
    safe_name = safe_name or "content-package.json"
    return normalize_key(
        "marketing-artifacts/"
        f"tenants/{tenant_id}/campaigns/{campaign_id}/"
        f"content/{content_item_id}/{artifact_id}/{safe_name}"
    )


def _extract_json_object(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    candidates = [stripped]
    candidates.extend(
        re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.IGNORECASE | re.DOTALL)
    )
    first = stripped.find("{")
    last = stripped.rfind("}")
    if first >= 0 and last > first:
        candidates.append(stripped[first : last + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(value, dict):
            return value
    return None


def _default_content_variants(campaign: MarketingCampaign, item: MarketingContentItem) -> list[dict[str, Any]]:
    channels = list(campaign.channels or []) or [item.primary_channel]
    if item.primary_channel != "multi_channel":
        channels = [item.primary_channel]
    variants: list[dict[str, Any]] = []
    for channel in channels[:10]:
        variants.append(
            {
                "channel": str(channel)[:40],
                "headline": item.title,
                "copy": item.brief[:1200],
                "call_to_action": "Human review required before publishing",
                "generated_media": False,
                "publish_ready": False,
            }
        )
    return variants


def _normalized_content_package(
    campaign: MarketingCampaign,
    item: MarketingContentItem,
    provider_text: str,
) -> dict[str, Any]:
    parsed = _extract_json_object(provider_text) or {}

    strategy = parsed.get("strategy")
    if not isinstance(strategy, dict):
        strategy = {
            "objective": campaign.objective,
            "audience": dict(campaign.audience or {}),
            "channels": list(campaign.channels or []),
            "provider_summary": provider_text.strip()[:4000],
        }

    content_variants = parsed.get("content_variants")
    if not isinstance(content_variants, list):
        content_variants = _default_content_variants(campaign, item)

    safe_variants: list[dict[str, Any]] = []
    for value in content_variants[:20]:
        if not isinstance(value, dict):
            continue
        channel = str(value.get("channel") or item.primary_channel).strip()[:40]
        headline = str(value.get("headline") or item.title).strip()[:300]
        copy = str(value.get("copy") or value.get("caption") or "").strip()[:5000]
        call_to_action = str(value.get("call_to_action") or "Human review required before publishing").strip()[:500]
        if not headline and not copy:
            continue
        safe_variants.append(
            {
                "channel": channel or "multi_channel",
                "headline": headline,
                "copy": copy,
                "call_to_action": call_to_action,
                "generated_media": False,
                "publish_ready": False,
            }
        )
    if not safe_variants:
        safe_variants = _default_content_variants(campaign, item)

    creative_direction = parsed.get("creative_direction")
    if not isinstance(creative_direction, dict):
        creative_direction = {
            "format": "human-reviewed design brief",
            "brand_alignment": "Use approved AK World brand assets and design system",
            "image_generation": "not executed",
            "video_generation": "not executed",
        }

    compliance_checklist = parsed.get("compliance_checklist")
    if not isinstance(compliance_checklist, list):
        compliance_checklist = [
            "Human review of claims, spelling and brand alignment",
            "Permission and tenant boundary review",
            "No secrets, personal data or sensitive customer information",
            "Approval before publishing, sending or committing ad spend",
            "Platform-specific policy review before external use",
        ]

    return {
        "schema_version": "marketing-content-package-v1",
        "generation_mode": MARKETING_GENERATION_MODE,
        "campaign": {
            "id": campaign.id,
            "campaign_key": campaign.campaign_key,
            "name": campaign.name,
            "data_classification": campaign.data_classification,
        },
        "content_item": {
            "id": item.id,
            "content_key": item.content_key,
            "content_type": item.content_type,
            "title": item.title,
            "primary_channel": item.primary_channel,
        },
        "strategy": strategy,
        "content_variants": safe_variants,
        "creative_direction": creative_direction,
        "compliance_checklist": [str(value)[:500] for value in compliance_checklist[:30]],
        "publishing_boundary": {
            "external_publish_performed": False,
            "social_account_write": False,
            "connector_credentials_accessed": False,
            "email_sent": False,
            "ad_spend_committed": False,
            "image_generated": False,
            "video_generated": False,
            "web_search_used": False,
            "human_approval_required_before_publish": True,
        },
    }


def create_content_generation_job(
    db: Session,
    *,
    campaign: MarketingCampaign,
    actor_user_id: str,
    content_key: str,
    content_type: str,
    title: str,
    brief: str,
    primary_channel: str,
    instruction: str,
    idempotency_key: str | None,
    metadata: dict[str, Any] | None = None,
) -> tuple[MarketingContentItem, JobRun]:
    ensure_marketing_ai_generation_enabled()
    settings = get_settings()
    if campaign.status == "archived":
        raise MarketingRuntimeError("Archived campaigns cannot create new content")
    if campaign.data_classification not in {"public", "internal"}:
        raise MarketingRuntimeError("Sensitive or confidential campaign data is not allowed")
    if len(brief) > settings.marketing_max_brief_characters:
        raise MarketingRuntimeError("Marketing content brief exceeds the configured limit")

    count = int(
        db.scalar(
            select(func.count())
            .select_from(MarketingContentItem)
            .where(
                MarketingContentItem.tenant_id == campaign.tenant_id,
                MarketingContentItem.campaign_id == campaign.id,
            )
        )
        or 0
    )
    if count >= settings.marketing_max_content_items_per_campaign:
        raise MarketingRuntimeError("Marketing content item limit reached for this campaign")

    effective_idempotency = (
        f"marketing:{campaign.id}:{idempotency_key.strip()}" if idempotency_key else None
    )
    if effective_idempotency:
        existing = db.scalar(
            select(MarketingContentItem).where(
                MarketingContentItem.tenant_id == campaign.tenant_id,
                MarketingContentItem.idempotency_key == effective_idempotency,
            )
        )
        if existing is not None and existing.job_run_id:
            job = db.get(JobRun, existing.job_run_id)
            if job is None:
                raise MarketingRuntimeError("Existing content item has no job record")
            return existing, job

    duplicate_key = db.scalar(
        select(MarketingContentItem.id).where(
            MarketingContentItem.tenant_id == campaign.tenant_id,
            MarketingContentItem.campaign_id == campaign.id,
            MarketingContentItem.content_key == content_key,
        )
    )
    if duplicate_key is not None:
        raise MarketingRuntimeError("Content key already exists in this campaign")

    item = MarketingContentItem(
        tenant_id=campaign.tenant_id,
        campaign_id=campaign.id,
        created_by_user_id=actor_user_id,
        idempotency_key=effective_idempotency,
        content_key=content_key,
        content_type=content_type,
        title=title,
        brief=brief,
        primary_channel=primary_channel,
        status="queued",
        generation_mode=MARKETING_GENERATION_MODE,
        content_metadata={
            **(metadata or {}),
            "instruction": instruction,
            "controlled_marketing_runtime": True,
            "image_generation": False,
            "video_generation": False,
            "external_publish": False,
            "connector_write": False,
            "ad_spend": False,
            "external_actions": False,
        },
    )
    db.add(item)
    db.flush()

    job = JobRun(
        tenant_id=campaign.tenant_id,
        job_key="marketing.content_package",
        handler_key="marketing.generate_content_package",
        name=f"Generate governed marketing content: {title}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="marketing",
        idempotency_key=effective_idempotency or f"marketing-content:{item.id}",
        requires_approval=False,
        max_attempts=1,
        run_metadata={
            "marketing_campaign_id": campaign.id,
            "marketing_content_item_id": item.id,
            "generation_mode": MARKETING_GENERATION_MODE,
            "content_in_job_metadata": False,
            "image_generation": False,
            "video_generation": False,
            "external_publish": False,
            "connector_write": False,
            "ad_spend": False,
            "external_execution": True,
            "outbound_enabled": False,
        },
    )
    db.add(job)
    db.flush()
    item.job_run_id = job.id
    campaign.status = "planning"
    return item, job


def generate_marketing_content_package(
    db: Session,
    *,
    tenant_id: str,
    campaign_id: str,
    content_item_id: str,
    actor_user_id: str | None,
) -> MarketingGenerationResult:
    ensure_marketing_ai_generation_enabled()
    settings = get_settings()

    campaign = db.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.id == campaign_id,
            MarketingCampaign.tenant_id == tenant_id,
        )
    )
    item = db.scalar(
        select(MarketingContentItem).where(
            MarketingContentItem.id == content_item_id,
            MarketingContentItem.tenant_id == tenant_id,
            MarketingContentItem.campaign_id == campaign_id,
        )
    )
    if campaign is None or item is None:
        raise MarketingRuntimeError("Marketing campaign or content item was not found")

    if item.status == "ready":
        artifact = db.scalar(
            select(CreativeAsset).where(
                CreativeAsset.tenant_id == tenant_id,
                CreativeAsset.content_item_id == item.id,
                CreativeAsset.artifact_key == "content-package",
            )
        )
        if artifact is None or item.ai_execution_id is None:
            raise MarketingRuntimeError("Completed marketing content item is incomplete")
        execution = db.get(AIExecution, item.ai_execution_id)
        if execution is None:
            raise MarketingRuntimeError("Completed marketing content item has no AI execution")
        model = db.get(AIModelCatalog, execution.model_id)
        provider = db.get(AIProvider, execution.provider_id)
        if model is None or provider is None:
            raise MarketingRuntimeError("Completed marketing routing evidence is incomplete")
        package = dict(item.structured_content or {})
        return MarketingGenerationResult(
            campaign_id=campaign.id,
            content_item_id=item.id,
            artifact_id=artifact.id,
            ai_execution_id=execution.id,
            provider_key=provider.provider_key,
            model_key=model.model_key,
            input_tokens=execution.input_tokens,
            output_tokens=execution.output_tokens,
            total_tokens=execution.total_tokens,
            cost_microusd=execution.cost_microusd,
            artifact_bytes=artifact.byte_size,
            artifact_checksum=artifact.checksum,
            content_variant_count=len(package.get("content_variants") or []),
        )

    item.status = "generating"
    campaign.status = "planning"
    db.flush()

    prompt = "\n".join(
        [
            f"CAMPAIGN: {campaign.name}",
            f"OBJECTIVE: {campaign.objective}",
            f"AUDIENCE: {json.dumps(campaign.audience or {}, ensure_ascii=False)}",
            f"CHANNELS: {json.dumps(campaign.channels or [], ensure_ascii=False)}",
            f"DATA CLASSIFICATION: {campaign.data_classification}",
            f"CONTENT TYPE: {item.content_type}",
            f"PRIMARY CHANNEL: {item.primary_channel}",
            f"CONTENT TITLE: {item.title}",
            f"CONTENT BRIEF: {item.brief}",
            "",
            (
                "GENERATION INSTRUCTION: "
                f"{str((item.content_metadata or {}).get('instruction') or '')}"
            ),
        ]
    )
    instruction = (
        "Return one compact JSON object with keys strategy, content_variants, creative_direction, and compliance_checklist. "
        "This is a text planning package only. Do not publish, send email, access social accounts, use web search, "
        "commit ad spend, generate images or video, or claim any external action occurred. "
        "Each content_variants entry should include channel, headline, copy, and call_to_action."
    )

    try:
        execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=actor_user_id,
            task_type="text.marketing_content_package",
            input_text=prompt,
            instruction=instruction,
            idempotency_key=f"marketing-content-package:{item.id}",
            max_output_tokens=settings.marketing_max_output_tokens,
            request_metadata={
                "marketing_campaign_id": campaign.id,
                "marketing_content_item_id": item.id,
                "generation_mode": MARKETING_GENERATION_MODE,
                "image_generation": False,
                "video_generation": False,
                "external_publish": False,
                "connector_write": False,
                "ad_spend": False,
                "web_search": False,
                "external_actions": False,
            },
            request_cost_ceiling_microusd=settings.marketing_max_request_cost_microusd,
        )
    except Exception as exc:
        item.status = "failed"
        item.error_message = str(exc)[:4000]
        campaign.status = "failed"
        db.commit()
        raise MarketingRuntimeError(f"Governed marketing content generation failed: {exc}") from exc

    package = _normalized_content_package(campaign, item, execution.output_text or "")
    payload = json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    if len(payload) > settings.marketing_max_artifact_bytes:
        item.status = "failed"
        item.error_message = "Generated marketing artifact exceeds configured size limit"
        campaign.status = "failed"
        db.commit()
        raise MarketingRuntimeError(item.error_message)

    artifact = CreativeAsset(
        tenant_id=tenant_id,
        campaign_id=campaign.id,
        content_item_id=item.id,
        artifact_key="content-package",
        asset_type="marketing_content_package_json",
        name=f"{campaign.campaign_key}-{item.content_key}-content-package.json",
        storage_path="pending",
        content_type="application/json",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        status="storing",
        asset_metadata={
            "private": True,
            "schema_version": "marketing-content-package-v1",
            "image_generated": False,
            "video_generated": False,
            "external_publish": False,
            "connector_write": False,
            "ad_spend": False,
            "external_actions": False,
        },
    )
    db.add(artifact)
    db.flush()

    storage = get_brain_storage()
    storage_key = marketing_artifact_object_key(
        tenant_id=tenant_id,
        campaign_id=campaign.id,
        content_item_id=item.id,
        artifact_id=artifact.id,
        filename=artifact.name,
    )
    stored = False
    try:
        stored_object = storage.put_bytes(storage_key, payload, content_type="application/json")
        stored = True
        artifact.storage_path = stored_object.key
        artifact.status = "ready"
        artifact.asset_metadata = {
            **(artifact.asset_metadata or {}),
            "storage_backend": stored_object.backend,
            "storage_etag": stored_object.etag,
            "storage_public": False,
        }

        variants = list(package.get("content_variants") or [])
        item.ai_execution_id = execution.id
        item.status = "ready"
        item.copy_text = "\n\n".join(
            str(value.get("copy") or "").strip() for value in variants if isinstance(value, dict)
        )[:20000]
        item.structured_content = package
        item.error_message = None
        item.completed_at = utc_now()
        item.content_metadata = {
            **(item.content_metadata or {}),
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "input_tokens": execution.input_tokens,
            "output_tokens": execution.output_tokens,
            "total_tokens": execution.total_tokens,
            "cost_microusd": execution.cost_microusd,
            "artifact_checksum": artifact.checksum,
            "artifact_storage_private": True,
            "external_actions": False,
        }
        campaign.status = "ready"

        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action="marketing.content_package.completed",
            resource_type="marketing_content_item",
            resource_id=item.id,
            metadata={
                "campaign_id": campaign.id,
                "ai_execution_id": execution.id,
                "provider_key": provider.provider_key,
                "model_key": model.model_key,
                "cost_microusd": execution.cost_microusd,
                "artifact_id": artifact.id,
                "content_variant_count": len(variants),
                "image_generation": False,
                "video_generation": False,
                "external_publish": False,
                "connector_write": False,
                "ad_spend": False,
                "external_actions": False,
            },
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        if stored:
            try:
                storage.delete(storage_key)
            except Exception:
                pass
        failed_item = db.scalar(
            select(MarketingContentItem).where(
                MarketingContentItem.id == content_item_id,
                MarketingContentItem.tenant_id == tenant_id,
            )
        )
        failed_campaign = db.scalar(
            select(MarketingCampaign).where(
                MarketingCampaign.id == campaign_id,
                MarketingCampaign.tenant_id == tenant_id,
            )
        )
        if failed_item is not None:
            failed_item.status = "failed"
            failed_item.error_message = str(exc)[:4000]
        if failed_campaign is not None:
            failed_campaign.status = "failed"
        db.commit()
        raise MarketingRuntimeError(f"Unable to persist private marketing artifact: {exc}") from exc

    return MarketingGenerationResult(
        campaign_id=campaign.id,
        content_item_id=item.id,
        artifact_id=artifact.id,
        ai_execution_id=execution.id,
        provider_key=provider.provider_key,
        model_key=model.model_key,
        input_tokens=execution.input_tokens,
        output_tokens=execution.output_tokens,
        total_tokens=execution.total_tokens,
        cost_microusd=execution.cost_microusd,
        artifact_bytes=artifact.byte_size,
        artifact_checksum=artifact.checksum,
        content_variant_count=len(package.get("content_variants") or []),
    )


def validate_linked_project(
    db: Session,
    *,
    tenant_id: str,
    linked_project_id: str | None,
) -> None:
    if not linked_project_id:
        return
    exists = db.scalar(
        select(Project.id).where(Project.id == linked_project_id, Project.tenant_id == tenant_id)
    )
    if exists is None:
        raise MarketingRuntimeError("Linked project was not found in this workspace")


def sync_publish_request_status(
    db: Session,
    request: SocialPublishRequest,
) -> ApprovalRequest | None:
    if not request.approval_request_id:
        return None
    approval = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.id == request.approval_request_id,
            ApprovalRequest.tenant_id == request.tenant_id,
        )
    )
    if approval is None:
        return None
    if approval.status in {"approved", "rejected"} and request.status == "waiting_approval":
        request.status = approval.status
        request.request_metadata = {
            **(request.request_metadata or {}),
            "approval_status": approval.status,
            "publish_execution_available": False,
            "external_publish_performed": False,
        }
    return approval
