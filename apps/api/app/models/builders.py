from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class BuilderProject(Base):
    __tablename__ = "builder_projects"
    __table_args__ = (
        UniqueConstraint("tenant_id", "project_key", name="uq_builder_project_tenant_key"),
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
    builder_kind: Mapped[str] = mapped_column(String(24), index=True)
    title: Mapped[str] = mapped_column(String(220))
    brief: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    framework: Mapped[str] = mapped_column(String(80), default="auto")
    target_platform: Mapped[str] = mapped_column(String(80), default="web")
    data_classification: Mapped[str] = mapped_column(String(24), default="internal", index=True)
    current_revision_number: Mapped[int] = mapped_column(Integer, default=0)
    builder_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    project_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class BuilderRevision(Base):
    __tablename__ = "builder_revisions"
    __table_args__ = (
        UniqueConstraint(
            "builder_project_id",
            "revision_number",
            name="uq_builder_revision_project_number",
        ),
        UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_builder_revision_tenant_idempotency",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    builder_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("builder_projects.id", ondelete="CASCADE"), index=True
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
    revision_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    generation_mode: Mapped[str] = mapped_column(String(40), default="blueprint")
    request_text: Mapped[str] = mapped_column(Text, default="")
    specification: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    architecture: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    file_manifest: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    artifact_count: Mapped[int] = mapped_column(Integer, default=0)
    total_bytes: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    revision_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BuilderArtifact(Base):
    __tablename__ = "builder_artifacts"
    __table_args__ = (
        UniqueConstraint(
            "builder_revision_id",
            "artifact_key",
            name="uq_builder_artifact_revision_key",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    builder_project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("builder_projects.id", ondelete="CASCADE"), index=True
    )
    builder_revision_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("builder_revisions.id", ondelete="CASCADE"), index=True
    )
    artifact_key: Mapped[str] = mapped_column(String(120), index=True)
    artifact_type: Mapped[str] = mapped_column(String(60), index=True)
    name: Mapped[str] = mapped_column(String(240))
    storage_path: Mapped[str] = mapped_column(String(1024))
    content_type: Mapped[str] = mapped_column(String(120), default="application/json")
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ready", index=True)
    artifact_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
