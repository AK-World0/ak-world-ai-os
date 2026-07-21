from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIExecution,
    AIModelCatalog,
    AIProvider,
    BuilderArtifact,
    BuilderProject,
    BuilderRevision,
    JobRun,
    Project,
)
from app.models.access import utc_now
from app.services.ai_gateway import AIGatewayError, execute_safe_text_analysis
from app.services.audit import record_audit_event
from app.services.brain_storage import BrainStorageError, get_brain_storage, normalize_key


BUILDER_KINDS = {"website", "software"}
BUILDER_GENERATION_MODE = "blueprint_v1"


class BuilderRuntimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class BuilderGenerationResult:
    project_id: str
    revision_id: str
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
    file_count: int


def builder_module_key(builder_kind: str) -> str:
    normalized = builder_kind.strip().lower()
    if normalized not in BUILDER_KINDS:
        raise BuilderRuntimeError("Unsupported builder kind")
    return f"{normalized}_builder"


def ensure_builder_runtime_enabled() -> None:
    if not get_settings().builder_runtime_enabled:
        raise BuilderRuntimeError("Builder runtime is disabled by configuration")


def ensure_builder_ai_generation_enabled() -> None:
    settings = get_settings()
    if not settings.builder_runtime_enabled:
        raise BuilderRuntimeError("Builder runtime is disabled by configuration")
    if not settings.builder_ai_generation_enabled:
        raise BuilderRuntimeError("Builder AI generation is disabled by configuration")


def builder_artifact_object_key(
    *,
    tenant_id: str,
    builder_kind: str,
    project_id: str,
    revision_id: str,
    artifact_id: str,
    filename: str,
) -> str:
    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "-", filename.strip())[:180] or "artifact.json"
    return normalize_key(
        "builder-artifacts/"
        f"tenants/{tenant_id}/{builder_kind}/projects/{project_id}/"
        f"revisions/{revision_id}/{artifact_id}/{safe_name}"
    )


def _default_architecture(project: BuilderProject) -> dict[str, Any]:
    if project.builder_kind == "website":
        return {
            "application_type": "governed_website_blueprint",
            "frontend": project.framework if project.framework != "auto" else "Next.js + TypeScript",
            "styling": "existing AK World design system",
            "content": "structured pages and reusable sections",
            "data": "no production data connection in blueprint mode",
            "runtime": "not executed",
        }
    return {
        "application_type": "governed_software_blueprint",
        "frontend": "Next.js + TypeScript",
        "api": "FastAPI",
        "data": "PostgreSQL",
        "jobs": "Redis + controlled workers",
        "runtime": "not executed",
    }


def _default_file_manifest(project: BuilderProject) -> list[dict[str, Any]]:
    if project.builder_kind == "website":
        entries = [
            ("README.md", "human-readable project blueprint"),
            ("builder.json", "machine-readable governed builder manifest"),
            ("app/layout.tsx", "planned application shell"),
            ("app/page.tsx", "planned homepage"),
            ("app/globals.css", "planned design tokens and global styles"),
            ("public/", "planned static assets"),
        ]
    else:
        entries = [
            ("README.md", "human-readable project blueprint"),
            ("builder.json", "machine-readable governed builder manifest"),
            ("apps/web/", "planned frontend workspace"),
            ("apps/api/", "planned API workspace"),
            ("apps/worker/", "planned controlled worker workspace"),
            ("infra/", "planned deployment descriptors"),
            ("tests/", "planned verification suite"),
        ]
    return [
        {
            "path": path,
            "purpose": purpose,
            "generated": False,
            "executable": False,
        }
        for path, purpose in entries
    ]


def _extract_json_object(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    candidates = [stripped]
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, flags=re.IGNORECASE | re.DOTALL)
    candidates.extend(fenced)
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


def _normalized_blueprint(project: BuilderProject, provider_text: str) -> dict[str, Any]:
    parsed = _extract_json_object(provider_text) or {}
    specification = parsed.get("specification")
    if not isinstance(specification, dict):
        specification = {
            "title": project.title,
            "brief": project.brief,
            "builder_kind": project.builder_kind,
            "target_platform": project.target_platform,
            "framework": project.framework,
            "data_classification": project.data_classification,
            "provider_summary": provider_text.strip()[:4000],
        }

    architecture = parsed.get("architecture")
    if not isinstance(architecture, dict):
        architecture = _default_architecture(project)

    file_manifest = parsed.get("file_manifest")
    if not isinstance(file_manifest, list):
        file_manifest = _default_file_manifest(project)

    safe_manifest: list[dict[str, Any]] = []
    for item in file_manifest[:100]:
        if isinstance(item, str):
            path = item
            purpose = ""
        elif isinstance(item, dict):
            path = str(item.get("path") or "").strip()
            purpose = str(item.get("purpose") or item.get("description") or "").strip()
        else:
            continue
        if not path or path.startswith("/") or ".." in path.split("/"):
            continue
        safe_manifest.append(
            {
                "path": path[:300],
                "purpose": purpose[:500],
                "generated": False,
                "executable": False,
            }
        )

    if not safe_manifest:
        safe_manifest = _default_file_manifest(project)

    qa_checklist = parsed.get("qa_checklist")
    if not isinstance(qa_checklist, list):
        qa_checklist = [
            "Human review of requirements",
            "Tenant and permission boundary review",
            "Accessibility and responsive-design review",
            "Security review before any executable generation",
            "Explicit approval before repository or deployment actions",
        ]

    return {
        "schema_version": "builder-blueprint-v1",
        "builder_kind": project.builder_kind,
        "project": {
            "id": project.id,
            "project_key": project.project_key,
            "title": project.title,
            "target_platform": project.target_platform,
            "framework": project.framework,
            "data_classification": project.data_classification,
        },
        "specification": specification,
        "architecture": architecture,
        "file_manifest": safe_manifest,
        "qa_checklist": [str(item)[:500] for item in qa_checklist[:30]],
        "capability_boundary": {
            "source_code_generated": False,
            "repository_write": False,
            "commands_executed": False,
            "preview_runtime_started": False,
            "deployment_performed": False,
            "external_actions": False,
        },
    }


def create_generation_job(
    db: Session,
    *,
    project: BuilderProject,
    actor_user_id: str,
    instruction: str,
    idempotency_key: str | None,
) -> tuple[BuilderRevision, JobRun]:
    ensure_builder_ai_generation_enabled()
    settings = get_settings()
    if project.status == "archived":
        raise BuilderRuntimeError("Archived builder projects cannot generate new revisions")

    revision_count = int(
        db.scalar(
            select(func.count())
            .select_from(BuilderRevision)
            .where(
                BuilderRevision.tenant_id == project.tenant_id,
                BuilderRevision.builder_project_id == project.id,
            )
        )
        or 0
    )
    if revision_count >= settings.builder_max_revisions_per_project:
        raise BuilderRuntimeError("Builder revision limit reached for this project")

    effective_idempotency = (
        f"builder:{project.id}:{idempotency_key.strip()}"
        if idempotency_key
        else None
    )
    if effective_idempotency:
        existing = db.scalar(
            select(BuilderRevision).where(
                BuilderRevision.tenant_id == project.tenant_id,
                BuilderRevision.idempotency_key == effective_idempotency,
            )
        )
        if existing is not None and existing.job_run_id:
            job = db.get(JobRun, existing.job_run_id)
            if job is None:
                raise BuilderRuntimeError("Existing builder revision has no job record")
            return existing, job

    next_revision = int(
        db.scalar(
            select(func.max(BuilderRevision.revision_number)).where(
                BuilderRevision.tenant_id == project.tenant_id,
                BuilderRevision.builder_project_id == project.id,
            )
        )
        or 0
    ) + 1

    revision = BuilderRevision(
        tenant_id=project.tenant_id,
        builder_project_id=project.id,
        created_by_user_id=actor_user_id,
        idempotency_key=effective_idempotency,
        revision_number=next_revision,
        status="queued",
        generation_mode=BUILDER_GENERATION_MODE,
        request_text=instruction,
        revision_metadata={
            "controlled_builder_runtime": True,
            "source_code_generation": False,
            "repository_write": False,
            "preview_execution": False,
            "deployment": False,
            "external_actions": False,
        },
    )
    db.add(revision)
    db.flush()

    job = JobRun(
        tenant_id=project.tenant_id,
        job_key=f"builder.{project.builder_kind}.blueprint",
        handler_key="builder.generate_blueprint",
        name=f"Generate {project.builder_kind} blueprint: {project.title}",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=actor_user_id,
        queue_name="builder",
        idempotency_key=effective_idempotency or f"builder-revision:{revision.id}",
        requires_approval=False,
        max_attempts=1,
        run_metadata={
            "builder_project_id": project.id,
            "builder_revision_id": revision.id,
            "builder_kind": project.builder_kind,
            "generation_mode": BUILDER_GENERATION_MODE,
            "content_in_job_metadata": False,
            "source_code_generation": False,
            "repository_write": False,
            "preview_execution": False,
            "deployment": False,
            "external_execution": True,
            "outbound_enabled": False,
        },
    )
    db.add(job)
    db.flush()
    revision.job_run_id = job.id
    project.status = "planning"
    project.current_revision_number = next_revision
    return revision, job


def generate_builder_blueprint(
    db: Session,
    *,
    tenant_id: str,
    project_id: str,
    revision_id: str,
    actor_user_id: str | None,
) -> BuilderGenerationResult:
    ensure_builder_ai_generation_enabled()
    settings = get_settings()

    project = db.scalar(
        select(BuilderProject).where(
            BuilderProject.id == project_id,
            BuilderProject.tenant_id == tenant_id,
        )
    )
    revision = db.scalar(
        select(BuilderRevision).where(
            BuilderRevision.id == revision_id,
            BuilderRevision.tenant_id == tenant_id,
            BuilderRevision.builder_project_id == project_id,
        )
    )
    if project is None or revision is None:
        raise BuilderRuntimeError("Builder project or revision was not found")

    if revision.status == "ready":
        artifact = db.scalar(
            select(BuilderArtifact).where(
                BuilderArtifact.tenant_id == tenant_id,
                BuilderArtifact.builder_revision_id == revision.id,
                BuilderArtifact.artifact_key == "blueprint",
            )
        )
        if artifact is None or revision.ai_execution_id is None:
            raise BuilderRuntimeError("Completed builder revision is incomplete")
        execution = db.get(AIExecution, revision.ai_execution_id)
        if execution is None:
            raise BuilderRuntimeError("Completed builder revision has no AI execution")
        model = db.get(AIModelCatalog, execution.model_id)
        provider = db.get(AIProvider, execution.provider_id)
        if model is None or provider is None:
            raise BuilderRuntimeError("Completed builder revision routing evidence is incomplete")
        return BuilderGenerationResult(
            project_id=project.id,
            revision_id=revision.id,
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
            file_count=len(revision.file_manifest or []),
        )

    revision.status = "generating"
    project.status = "planning"
    db.flush()

    prompt = (
        f"BUILDER KIND: {project.builder_kind}\n"
        f"PROJECT TITLE: {project.title}\n"
        f"TARGET PLATFORM: {project.target_platform}\n"
        f"FRAMEWORK PREFERENCE: {project.framework}\n"
        f"DATA CLASSIFICATION: {project.data_classification}\n"
        f"PROJECT BRIEF:\n{project.brief}\n\n"
        f"REVISION INSTRUCTION:\n{revision.request_text}"
    )
    instruction = (
        "Return one compact JSON object with keys specification, architecture, file_manifest, and qa_checklist. "
        "This is a planning blueprint only. Do not claim source code was generated, do not include secrets, "
        "do not execute tools, do not modify repositories, and do not deploy anything. "
        "Every file_manifest entry must contain path and purpose."
    )

    try:
        execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=actor_user_id,
            task_type="text.builder_blueprint",
            input_text=prompt,
            instruction=instruction,
            idempotency_key=f"builder-blueprint:{revision.id}",
            max_output_tokens=settings.builder_max_output_tokens,
            request_metadata={
                "builder_project_id": project.id,
                "builder_revision_id": revision.id,
                "builder_kind": project.builder_kind,
                "generation_mode": BUILDER_GENERATION_MODE,
                "source_code_generation": False,
                "repository_write": False,
                "preview_execution": False,
                "deployment": False,
                "external_actions": False,
            },
            request_cost_ceiling_microusd=settings.builder_max_request_cost_microusd,
        )
    except Exception as exc:
        revision.status = "failed"
        revision.error_message = str(exc)[:4000]
        project.status = "failed"
        db.commit()
        raise BuilderRuntimeError(f"Governed builder blueprint generation failed: {exc}") from exc

    blueprint = _normalized_blueprint(project, execution.output_text or "")
    payload = json.dumps(blueprint, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8")
    if len(payload) > settings.builder_max_artifact_bytes:
        revision.status = "failed"
        revision.error_message = "Generated blueprint artifact exceeds configured size limit"
        project.status = "failed"
        db.commit()
        raise BuilderRuntimeError(revision.error_message)

    artifact = BuilderArtifact(
        tenant_id=tenant_id,
        builder_project_id=project.id,
        builder_revision_id=revision.id,
        artifact_key="blueprint",
        artifact_type="builder_blueprint_json",
        name=f"{project.project_key}-revision-{revision.revision_number}-blueprint.json",
        storage_path="pending",
        content_type="application/json",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        status="storing",
        artifact_metadata={
            "private": True,
            "schema_version": "builder-blueprint-v1",
            "source_code_generated": False,
            "repository_write": False,
            "preview_execution": False,
            "deployment": False,
            "external_actions": False,
        },
    )
    db.add(artifact)
    db.flush()

    storage = get_brain_storage()
    storage_key = builder_artifact_object_key(
        tenant_id=tenant_id,
        builder_kind=project.builder_kind,
        project_id=project.id,
        revision_id=revision.id,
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

        revision.ai_execution_id = execution.id
        revision.status = "ready"
        revision.specification = dict(blueprint["specification"])
        revision.architecture = dict(blueprint["architecture"])
        revision.file_manifest = list(blueprint["file_manifest"])
        revision.artifact_count = 1
        revision.total_bytes = len(payload)
        revision.error_message = None
        revision.completed_at = utc_now()
        revision.revision_metadata = {
            **(revision.revision_metadata or {}),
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
        project.current_revision_number = revision.revision_number

        record_audit_event(
            db,
            tenant_id=tenant_id,
            actor_user_id=actor_user_id,
            action="builder.blueprint.completed",
            resource_type="builder_revision",
            resource_id=revision.id,
            metadata={
                "builder_project_id": project.id,
                "builder_kind": project.builder_kind,
                "revision_number": revision.revision_number,
                "ai_execution_id": execution.id,
                "provider_key": provider.provider_key,
                "model_key": model.model_key,
                "cost_microusd": execution.cost_microusd,
                "artifact_id": artifact.id,
                "source_code_generated": False,
                "repository_write": False,
                "preview_execution": False,
                "deployment": False,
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
        failed_revision = db.scalar(
            select(BuilderRevision).where(
                BuilderRevision.id == revision.id,
                BuilderRevision.tenant_id == tenant_id,
            )
        )
        failed_project = db.scalar(
            select(BuilderProject).where(
                BuilderProject.id == project.id,
                BuilderProject.tenant_id == tenant_id,
            )
        )
        if failed_revision is not None:
            failed_revision.status = "failed"
            failed_revision.error_message = str(exc)[:4000]
        if failed_project is not None:
            failed_project.status = "failed"
        db.commit()
        raise BuilderRuntimeError(f"Unable to persist private builder blueprint artifact: {exc}") from exc

    return BuilderGenerationResult(
        project_id=project.id,
        revision_id=revision.id,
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
        file_count=len(revision.file_manifest or []),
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
        raise BuilderRuntimeError("Linked project was not found in this workspace")
