from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


BuilderKind = Literal["website", "software"]


class BuilderCapabilityRead(BaseModel):
    runtime_enabled: bool
    ai_generation_enabled: bool
    builder_kind: BuilderKind
    module_key: str
    allowed_generation_mode: str
    generated_source_enabled: bool
    preview_execution_enabled: bool
    repository_write_enabled: bool
    deployment_enabled: bool
    artifact_storage_backend: str
    artifact_storage_private: bool
    max_projects_per_tenant: int
    max_revisions_per_project: int
    max_brief_characters: int
    max_artifact_bytes: int
    sensitive_inputs_allowed: bool
    external_actions: bool


class BuilderProjectCreate(BaseModel):
    project_key: str = Field(min_length=3, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=220)
    brief: str = Field(min_length=20, max_length=12000)
    linked_project_id: str | None = Field(default=None, max_length=36)
    framework: str = Field(default="auto", min_length=2, max_length=80)
    target_platform: str = Field(default="web", min_length=2, max_length=80)
    data_classification: Literal["public", "internal"] = "internal"
    settings: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("project_key", "title", "brief", "framework", "target_platform")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class BuilderProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=220)
    brief: str | None = Field(default=None, min_length=20, max_length=12000)
    status: Literal["draft", "planning", "ready", "failed", "archived"] | None = None
    linked_project_id: str | None = Field(default=None, max_length=36)
    framework: str | None = Field(default=None, min_length=2, max_length=80)
    target_platform: str | None = Field(default=None, min_length=2, max_length=80)
    data_classification: Literal["public", "internal"] | None = None
    settings: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("title", "brief", "framework", "target_platform")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class BuilderGenerationCreate(BaseModel):
    instruction: str = Field(
        default="Create the next governed architecture blueprint.",
        min_length=10,
        max_length=4000,
    )
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)

    @field_validator("instruction", "idempotency_key")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class BuilderArtifactRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    builder_project_id: str
    builder_revision_id: str
    artifact_key: str
    artifact_type: str
    name: str
    content_type: str
    byte_size: int
    checksum: str
    status: str
    metadata: dict[str, Any]
    created_at: datetime


class BuilderRevisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    builder_project_id: str
    job_run_id: str | None
    ai_execution_id: str | None
    revision_number: int
    status: str
    generation_mode: str
    request_text: str
    specification: dict[str, Any]
    architecture: dict[str, Any]
    file_manifest: list[dict[str, Any]]
    artifact_count: int
    total_bytes: int
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None


class BuilderProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    linked_project_id: str | None
    project_key: str
    builder_kind: BuilderKind
    title: str
    brief: str
    status: str
    framework: str
    target_platform: str
    data_classification: str
    current_revision_number: int
    settings: dict[str, Any]
    metadata: dict[str, Any]
    revision_count: int = 0
    artifact_count: int = 0
    created_at: datetime
    updated_at: datetime


class BuilderGenerationRead(BaseModel):
    project: BuilderProjectRead
    revision: BuilderRevisionRead
    job_id: str
    job_status: str
