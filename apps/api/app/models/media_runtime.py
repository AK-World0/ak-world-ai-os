from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class MediaProject(Base):
    __tablename__ = "media_projects"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_key", name="uq_media_project_tenant_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    linked_project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    project_key: Mapped[str] = mapped_column(String(140), index=True)
    media_kind: Mapped[str] = mapped_column(String(24), index=True)
    name: Mapped[str] = mapped_column(String(220))
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    format: Mapped[str] = mapped_column(String(80), default="auto")
    target_duration_seconds: Mapped[int | None] = mapped_column(Integer)
    data_classification: Mapped[str] = mapped_column(String(24), default="internal", index=True)
    project_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    project_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MediaProductionPackage(Base):
    __tablename__ = "media_production_packages"
    __table_args__ = (
        UniqueConstraint(
            "media_project_id", "package_key", name="uq_media_package_project_key"
        ),
        UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_media_package_tenant_idempotency"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    media_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    job_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("job_runs.id", ondelete="SET NULL"), index=True
    )
    ai_execution_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("ai_executions.id", ondelete="SET NULL"), index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(180), index=True)
    package_key: Mapped[str] = mapped_column(String(140), index=True)
    title: Mapped[str] = mapped_column(String(220))
    brief: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    generation_mode: Mapped[str] = mapped_column(String(60))
    structured_package: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    package_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MediaArtifact(Base):
    __tablename__ = "media_artifacts"
    __table_args__ = (
        UniqueConstraint(
            "production_package_id", "artifact_key", name="uq_media_artifact_package_key"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    media_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), index=True
    )
    production_package_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_production_packages.id", ondelete="CASCADE"), index=True
    )
    artifact_key: Mapped[str] = mapped_column(String(120), index=True)
    asset_type: Mapped[str] = mapped_column(String(60), index=True)
    name: Mapped[str] = mapped_column(String(240))
    storage_path: Mapped[str] = mapped_column(String(1024))
    content_type: Mapped[str] = mapped_column(String(120))
    byte_size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="storing", index=True)
    artifact_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class MediaRenderRequest(Base):
    __tablename__ = "media_render_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    media_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_projects.id", ondelete="CASCADE"), index=True
    )
    production_package_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("media_production_packages.id", ondelete="CASCADE"), index=True
    )
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approval_request_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True
    )
    request_type: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting_approval", index=True)
    execution_mode: Mapped[str] = mapped_column(String(40), default="approval_only")
    payload_summary: Mapped[str] = mapped_column(Text)
    execution_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
