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
    JobRun,
    MediaArtifact,
    MediaProductionPackage,
    MediaProject,
    MediaRenderRequest,
    Project,
)
from app.models.access import utc_now
from app.services.ai_gateway import execute_safe_text_analysis
from app.services.audit import record_audit_event
from app.services.brain_storage import get_brain_storage, normalize_key


MEDIA_GENERATION_MODE = "production_package_v1"


class MediaRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class MediaGenerationResult:
    media_project_id: str
    production_package_id: str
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
    scene_count: int


def ensure_media_runtime_enabled() -> None:
    if not get_settings().media_runtime_enabled:
        raise MediaRuntimeError("Video and Voice runtime is disabled by configuration")


def ensure_media_ai_generation_enabled() -> None:
    settings = get_settings()
    if not settings.media_runtime_enabled:
        raise MediaRuntimeError("Video and Voice runtime is disabled by configuration")
    if not settings.media_ai_generation_enabled:
        raise MediaRuntimeError("Video and Voice AI planning generation is disabled by configuration")


def media_artifact_object_key(
    *,
    tenant_id: str,
    media_project_id: str,
    production_package_id: str,
    artifact_id: str,
    filename: str,
) -> str:
    raw_name = Path(filename.replace("\\", "/")).name
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw_name).lstrip(".-")[:180]
    safe_name = safe_name or "production-package.json"
    return normalize_key(
        "media-artifacts/"
        f"tenants/{tenant_id}/projects/{media_project_id}/"
        f"packages/{production_package_id}/{artifact_id}/{safe_name}"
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


def _safe_text(value: Any, *, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _default_scenes(project: MediaProject, package: MediaProductionPackage) -> list[dict[str, Any]]:
    if project.media_kind == "voice":
        return []
    return [
        {
            "order": 1,
            "title": package.title,
            "duration_seconds": project.target_duration_seconds,
            "visual_direction": "Human-reviewed visual direction to be produced outside this foundation.",
            "voiceover": package.brief[:1500],
            "on_screen_text": "",
            "generated_media": False,
        }
    ]


def _normalized_production_package(
    project: MediaProject,
    package: MediaProductionPackage,
    provider_text: str,
) -> dict[str, Any]:
    parsed = _extract_json_object(provider_text) or {}

    concept = parsed.get("concept")
    if not isinstance(concept, dict):
        concept = {
            "title": package.title,
            "objective": project.objective,
            "format": project.format,
            "provider_summary": provider_text.strip()[:4000],
        }
    concept = {
        "title": _safe_text(concept.get("title") or package.title, limit=300),
        "summary": _safe_text(
            concept.get("summary") or concept.get("objective") or project.objective,
            limit=4000,
        ),
        "format": _safe_text(concept.get("format") or project.format, limit=120),
        "target_duration_seconds": project.target_duration_seconds,
    }

    script = parsed.get("script")
    if isinstance(script, dict):
        script_text = _safe_text(
            script.get("text") or script.get("voiceover") or script.get("body"),
            limit=12000,
        )
    else:
        script_text = _safe_text(script, limit=12000)
    if not script_text:
        script_text = package.brief[:12000]

    raw_scenes = parsed.get("scenes")
    if not isinstance(raw_scenes, list):
        raw_scenes = parsed.get("storyboard")
    if not isinstance(raw_scenes, list):
        raw_scenes = _default_scenes(project, package)

    scenes: list[dict[str, Any]] = []
    for index, value in enumerate(raw_scenes[:24], start=1):
        if not isinstance(value, dict):
            continue
        duration = value.get("duration_seconds")
        if not isinstance(duration, int) or duration < 1 or duration > 3600:
            duration = None
        scenes.append(
            {
                "order": index,
                "title": _safe_text(value.get("title") or f"Scene {index}", limit=200),
                "duration_seconds": duration,
                "visual_direction": _safe_text(
                    value.get("visual_direction") or value.get("visual") or "",
                    limit=2000,
                ),
                "voiceover": _safe_text(
                    value.get("voiceover") or value.get("narration") or "",
                    limit=3000,
                ),
                "on_screen_text": _safe_text(
                    value.get("on_screen_text") or value.get("caption") or "",
                    limit=1000,
                ),
                "generated_media": False,
            }
        )
    if project.media_kind == "video" and not scenes:
        scenes = _default_scenes(project, package)

    raw_voice = parsed.get("voice_direction")
    if not isinstance(raw_voice, dict):
        raw_voice = {}
    voice_direction = {
        "tone": _safe_text(raw_voice.get("tone") or "professional", limit=200),
        "pace": _safe_text(raw_voice.get("pace") or "natural", limit=200),
        "pronunciation_notes": _safe_text(
            raw_voice.get("pronunciation_notes") or "",
            limit=2000,
        ),
        "voice_synthesis_performed": False,
        "voice_cloning_performed": False,
        "real_person_imitation": False,
    }

    raw_audio = parsed.get("audio_direction")
    if not isinstance(raw_audio, dict):
        raw_audio = {}
    audio_direction = {
        "music_direction": _safe_text(raw_audio.get("music_direction") or "", limit=1000),
        "sound_design": _safe_text(raw_audio.get("sound_design") or "", limit=1000),
        "audio_generated": False,
        "mixing_performed": False,
    }

    raw_captions = parsed.get("captions")
    captions: list[str] = []
    if isinstance(raw_captions, list):
        captions = [_safe_text(value, limit=500) for value in raw_captions[:100] if str(value).strip()]

    raw_delivery = parsed.get("delivery_checklist")
    if not isinstance(raw_delivery, list):
        raw_delivery = [
            "Human review of script, claims, spelling and brand alignment",
            "Rights and permissions review for all future media inputs",
            "Platform-specific output settings reviewed before rendering",
            "No execution until a separately implemented and approved runtime exists",
        ]

    raw_compliance = parsed.get("compliance_checklist")
    if not isinstance(raw_compliance, list):
        raw_compliance = [
            "No secrets, personal data or sensitive customer information",
            "No real-person voice imitation, impersonation or voice cloning",
            "No unlicensed media, music, likeness or trademark use",
            "Human approval required before rendering, synthesis, transcription, upload or publishing",
        ]

    return {
        "schema_version": "media-production-package-v1",
        "generation_mode": MEDIA_GENERATION_MODE,
        "media_project": {
            "id": project.id,
            "project_key": project.project_key,
            "media_kind": project.media_kind,
            "name": project.name,
            "data_classification": project.data_classification,
        },
        "production_package": {
            "id": package.id,
            "package_key": package.package_key,
            "title": package.title,
        },
        "concept": concept,
        "script": {"text": script_text},
        "scenes": scenes,
        "voice_direction": voice_direction,
        "audio_direction": audio_direction,
        "captions": captions,
        "delivery_checklist": [_safe_text(value, limit=500) for value in raw_delivery[:30]],
        "compliance_checklist": [_safe_text(value, limit=500) for value in raw_compliance[:30]],
        "execution_boundary": {
            "video_generated": False,
            "audio_generated": False,
            "voice_synthesized": False,
            "transcription_performed": False,
            "voice_cloning_performed": False,
            "real_person_impersonation": False,
            "commands_executed": False,
            "ffmpeg_executed": False,
            "render_runtime_started": False,
            "external_upload_performed": False,
            "publishing_performed": False,
            "connector_credentials_accessed": False,
            "web_search_used": False,
            "human_approval_required_before_execution": True,
        },
    }


def create_production_generation_job(
    db: Session,
    *,
    project: MediaProject,
    actor_user_id: str,
    package_key: str,
    title: str,
    brief: str,
    instruction: str,
    idempotency_key: str | None,
    metadata: dict[str, Any] | None = None,
) -> tuple[MediaProductionPackage, JobRun]:
    ensure_media_ai_generation_enabled()
    settings = get_settings()

    if project.status == "archived":
        raise MediaRuntimeError("Archived media projects cannot create new production packages")
    if project.media_kind not in {"video", "voice"}:
        raise MediaRuntimeError("Unsupported media project kind")
    if project.data_classification not in {"public", "internal"}:
        raise MediaRuntimeError("Sensitive or confidential media project data is not allowed")
    if len(brief) > settings.media_max_brief_characters:
        raise MediaRuntimeError("Media production brief exceeds the configured limit")

    count = int(
        db.scalar(
            select(func.count())
            .select_from(MediaProductionPackage)
            .where(
                MediaProductionPackage.tenant_id == project.tenant_id,
                MediaProductionPackage.media_project_id == project.id,
            )
        )
        or 0
    )
    if count >= settings.media_max_packages_per_project:
        raise MediaRuntimeError("Media production package limit reached for this project")

    effective_idempotency = (
        f"media:{project.id}:{idempotency_key.strip()}" if idempotency_key else None
    )
    if effective_idempotency:
        existing = db.scalar(
            select(MediaProductionPackage).where(
                MediaProductionPackage.tenant_id == project.tenant_id,
                MediaProductionPackage.idempotency_key == effective_idempotency,
            )
        )
        if existing is not None and existing.job_run_id:
            job = db.get(JobRun, existing.job_run_id)
            if job is None:
                raise MediaRuntimeError("Existing media package has no job record")
            return existing, job

    duplicate_key = db.scalar(
        select(MediaProductionPackage.id).where(
            MediaProductionPackage.tenant_id == project.tenant_id,
            MediaProductionPackage.media_project_id == project.id,
            MediaProductionPackage.package_key == package_key,
        )
    )
    if duplicate_key is not None:
        raise MediaRuntimeError("Package key already exists in this media project")

    item = MediaProductionPackage(
        tenant_id=project.tenant_id,
        media_project_id=project.id,
        created_by_user_id=actor_user_id,
        idempotency_key=effective_idempotency,
        package_key=package_key,
        title=title,
        brief=brief,
        status="queued",
        generation_mode=MEDIA_GENERATION_MODE,
        package_metadata={
            **(metadata or {}),
            "instruction": instruction,
            "controlled_media_runtime": True,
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
            "web_search": False,
            "external_actions": False,
        },
    )
    db.add(item)
    db.flush()

    job = JobRun(
        tenant_id=project.tenant_id,
        job_key="media.production_package",
        handler_key="media.generate_production_package",
        name=f"Generate governed {project.media_kind} production package: {title}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="media",
        idempotency_key=effective_idempotency or f"media-package:{item.id}",
        requires_approval=False,
        max_attempts=1,
        run_metadata={
            "media_project_id": project.id,
            "media_production_package_id": item.id,
            "generation_mode": MEDIA_GENERATION_MODE,
            "content_in_job_metadata": False,
            "video_generation": False,
            "audio_generation": False,
            "voice_synthesis": False,
            "transcription": False,
            "voice_cloning": False,
            "render_execution": False,
            "ffmpeg_execution": False,
            "external_upload": False,
            "publishing": False,
            "web_search": False,
            "external_execution": True,
            "outbound_enabled": False,
        },
    )
    db.add(job)
    db.flush()
    item.job_run_id = job.id
    project.status = "planning"
    return item, job


def generate_media_production_package(
    db: Session,
    *,
    tenant_id: str,
    media_project_id: str,
    production_package_id: str,
    actor_user_id: str | None,
) -> MediaGenerationResult:
    ensure_media_ai_generation_enabled()
    settings = get_settings()

    project = db.scalar(
        select(MediaProject).where(
            MediaProject.id == media_project_id,
            MediaProject.tenant_id == tenant_id,
        )
    )
    item = db.scalar(
        select(MediaProductionPackage).where(
            MediaProductionPackage.id == production_package_id,
            MediaProductionPackage.tenant_id == tenant_id,
            MediaProductionPackage.media_project_id == media_project_id,
        )
    )
    if project is None or item is None:
        raise MediaRuntimeError("Media project or production package was not found")

    if item.status == "ready":
        artifact = db.scalar(
            select(MediaArtifact).where(
                MediaArtifact.tenant_id == tenant_id,
                MediaArtifact.production_package_id == item.id,
                MediaArtifact.artifact_key == "production-package",
            )
        )
        if artifact is None or item.ai_execution_id is None:
            raise MediaRuntimeError("Completed media production package is incomplete")
        execution = db.get(AIExecution, item.ai_execution_id)
        if execution is None:
            raise MediaRuntimeError("Completed media production package has no AI execution")
        model = db.get(AIModelCatalog, execution.model_id)
        provider = db.get(AIProvider, execution.provider_id)
        if model is None or provider is None:
            raise MediaRuntimeError("Completed media routing evidence is incomplete")
        package_data = dict(item.structured_package or {})
        return MediaGenerationResult(
            media_project_id=project.id,
            production_package_id=item.id,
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
            scene_count=len(package_data.get("scenes") or []),
        )

    item.status = "generating"
    project.status = "planning"
    db.flush()

    prompt = "\n".join(
        [
            f"MEDIA KIND: {project.media_kind}",
            f"PROJECT: {project.name}",
            f"OBJECTIVE: {project.objective}",
            f"FORMAT: {project.format}",
            f"TARGET DURATION SECONDS: {project.target_duration_seconds}",
            f"DATA CLASSIFICATION: {project.data_classification}",
            f"PACKAGE TITLE: {item.title}",
            f"PACKAGE BRIEF: {item.brief}",
            "",
            (
                "GENERATION INSTRUCTION: "
                f"{str((item.package_metadata or {}).get('instruction') or '')}"
            ),
        ]
    )
    instruction = (
        "Return one compact JSON object with keys concept, script, scenes, voice_direction, "
        "audio_direction, captions, delivery_checklist, and compliance_checklist. "
        "This is a text-only production planning package. Do not generate video or audio, synthesize "
        "or clone a voice, imitate a real person, transcribe media, run commands or FFmpeg, launch a "
        "render runtime, upload or publish externally, access connector credentials, use web search, "
        "or claim any such action occurred."
    )

    try:
        execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=actor_user_id,
            task_type="text.media_production_package",
            input_text=prompt,
            instruction=instruction,
            idempotency_key=f"media-production-package:{item.id}",
            max_output_tokens=settings.media_max_output_tokens,
            request_metadata={
                "media_project_id": project.id,
                "media_production_package_id": item.id,
                "media_kind": project.media_kind,
                "generation_mode": MEDIA_GENERATION_MODE,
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
                "web_search": False,
                "external_actions": False,
            },
            request_cost_ceiling_microusd=settings.media_max_request_cost_microusd,
        )
    except Exception as exc:
        item.status = "failed"
        item.error_message = str(exc)[:4000]
        project.status = "failed"
        db.commit()
        raise MediaRuntimeError(f"Governed media production planning failed: {exc}") from exc

    package_data = _normalized_production_package(project, item, execution.output_text or "")
    payload = json.dumps(package_data, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    if len(payload) > settings.media_max_artifact_bytes:
        item.status = "failed"
        item.error_message = "Generated media planning artifact exceeds configured size limit"
        project.status = "failed"
        db.commit()
        raise MediaRuntimeError(item.error_message)

    artifact = MediaArtifact(
        tenant_id=tenant_id,
        media_project_id=project.id,
        production_package_id=item.id,
        artifact_key="production-package",
        asset_type="media_production_package_json",
        name=f"{project.project_key}-{item.package_key}-production-package.json",
        storage_path="pending",
        content_type="application/json",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        status="storing",
        artifact_metadata={
            "private": True,
            "schema_version": "media-production-package-v1",
            "video_generated": False,
            "audio_generated": False,
            "voice_synthesized": False,
            "transcription_performed": False,
            "voice_cloning_performed": False,
            "real_person_impersonation": False,
            "render_runtime_started": False,
            "external_upload": False,
            "publishing": False,
            "external_actions": False,
        },
    )
    db.add(artifact)
    db.flush()

    storage = get_brain_storage()
    storage_key = media_artifact_object_key(
        tenant_id=tenant_id,
        media_project_id=project.id,
        production_package_id=item.id,
        artifact_id=artifact.id,
        filename=artifact.name,
    )
    stored = False
    try:
        stored_object = storage.put_bytes(storage_key, payload, content_type="application/json")
        stored = True
        artifact.storage_path = stored_object.key
        artifact.status = "ready"
        artifact.artifact_metadata = {
            **(artifact.artifact_metadata or {}),
            "storage_backend": stored_object.backend,
            "storage_etag": stored_object.etag,
            "storage_public": False,
        }

        item.ai_execution_id = execution.id
        item.status = "ready"
        item.structured_package = package_data
        item.error_message = None
        item.completed_at = utc_now()
        item.package_metadata = {
            **(item.package_metadata or {}),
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
        project.status = "ready"

        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action="media.production_package.completed",
            resource_type="media_production_package",
            resource_id=item.id,
            metadata={
                "media_project_id": project.id,
                "media_kind": project.media_kind,
                "ai_execution_id": execution.id,
                "provider_key": provider.provider_key,
                "model_key": model.model_key,
                "cost_microusd": execution.cost_microusd,
                "artifact_id": artifact.id,
                "scene_count": len(package_data.get("scenes") or []),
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
            select(MediaProductionPackage).where(
                MediaProductionPackage.id == production_package_id,
                MediaProductionPackage.tenant_id == tenant_id,
            )
        )
        failed_project = db.scalar(
            select(MediaProject).where(
                MediaProject.id == media_project_id,
                MediaProject.tenant_id == tenant_id,
            )
        )
        if failed_item is not None:
            failed_item.status = "failed"
            failed_item.error_message = str(exc)[:4000]
        if failed_project is not None:
            failed_project.status = "failed"
        db.commit()
        raise MediaRuntimeError(f"Unable to persist private media artifact: {exc}") from exc

    return MediaGenerationResult(
        media_project_id=project.id,
        production_package_id=item.id,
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
        scene_count=len(package_data.get("scenes") or []),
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
        select(Project.id).where(
            Project.id == linked_project_id,
            Project.tenant_id == tenant_id,
        )
    )
    if exists is None:
        raise MediaRuntimeError("Linked project was not found in this workspace")


def sync_render_request_status(
    db: Session,
    request: MediaRenderRequest,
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
            "execution_available": False,
            "execution_performed": False,
        }
    return approval
