from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


MediaKind = Literal["video", "voice"]
RenderRequestType = Literal["video_render", "voice_synthesis", "transcription"]


class MediaCapabilitiesRead(BaseModel):
    media_kind: MediaKind
    runtime_enabled: bool
    ai_generation_enabled: bool
    production_package_generation: bool
    private_artifact_storage: bool
    render_execution_enabled: bool
    voice_synthesis_enabled: bool
    transcription_enabled: bool
    voice_cloning_enabled: bool
    real_person_impersonation_enabled: bool
    web_search_enabled: bool
    external_upload_enabled: bool
    publishing_enabled: bool
    human_approval_required_before_execution: bool
    generation_mode: str


class MediaProjectCreate(BaseModel):
    project_key: str = Field(min_length=3, max_length=140, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=3, max_length=220)
    objective: str = Field(min_length=10, max_length=12000)
    linked_project_id: str | None = None
    format: str = Field(default="auto", min_length=2, max_length=80)
    target_duration_seconds: int | None = Field(default=None, ge=1, le=21600)
    data_classification: Literal["public", "internal"] = "internal"
    settings: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class MediaProjectRead(BaseModel):
    id: str
    linked_project_id: str | None
    created_by_user_id: str | None
    project_key: str
    media_kind: MediaKind
    name: str
    objective: str
    status: str
    format: str
    target_duration_seconds: int | None
    data_classification: str
    settings: dict[str, Any]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MediaGenerateRequest(BaseModel):
    package_key: str = Field(min_length=3, max_length=140, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=3, max_length=220)
    brief: str = Field(min_length=10, max_length=12000)
    instruction: str = Field(default="", max_length=8000)
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=140)
    metadata: dict[str, Any] = Field(default_factory=dict)


class MediaGenerateRead(BaseModel):
    media_project_id: str
    production_package_id: str
    job_id: str
    status: str
    generation_mode: str
    execution_boundary: dict[str, bool]


class MediaProductionPackageRead(BaseModel):
    id: str
    media_project_id: str
    created_by_user_id: str | None
    job_run_id: str | None
    ai_execution_id: str | None
    package_key: str
    title: str
    brief: str
    status: str
    generation_mode: str
    structured_package: dict[str, Any]
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None


class MediaArtifactRead(BaseModel):
    id: str
    media_project_id: str
    production_package_id: str
    artifact_key: str
    asset_type: str
    name: str
    content_type: str
    byte_size: int
    checksum: str
    status: str
    metadata: dict[str, Any]
    created_at: datetime


class MediaRenderRequestCreate(BaseModel):
    media_project_id: str
    production_package_id: str
    request_type: RenderRequestType
    payload_summary: str = Field(min_length=10, max_length=2000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class MediaRenderRequestRead(BaseModel):
    id: str
    media_project_id: str
    production_package_id: str
    requested_by_user_id: str | None
    approval_request_id: str | None
    request_type: str
    status: str
    execution_mode: str
    payload_summary: str
    execution_enabled: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
