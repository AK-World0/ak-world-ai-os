from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        UniqueConstraint("tenant_id", "campaign_key", name="uq_marketing_campaign_tenant_key"),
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
    campaign_key: Mapped[str] = mapped_column(String(140), index=True)
    name: Mapped[str] = mapped_column(String(220))
    objective: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="draft", index=True)
    audience: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    channels: Mapped[list[str]] = mapped_column(JSON, default=list)
    data_classification: Mapped[str] = mapped_column(String(24), default="internal", index=True)
    campaign_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    campaign_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class MarketingContentItem(Base):
    __tablename__ = "marketing_content_items"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "content_key", name="uq_marketing_content_campaign_key"
        ),
        UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_marketing_content_tenant_idempotency"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True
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
    content_key: Mapped[str] = mapped_column(String(140), index=True)
    content_type: Mapped[str] = mapped_column(String(60), index=True)
    title: Mapped[str] = mapped_column(String(220))
    brief: Mapped[str] = mapped_column(Text)
    primary_channel: Mapped[str] = mapped_column(String(40), default="multi_channel", index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    generation_mode: Mapped[str] = mapped_column(String(60), default="content_package_v1")
    copy_text: Mapped[str] = mapped_column(Text, default="")
    structured_content: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    content_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CreativeAsset(Base):
    __tablename__ = "creative_assets"
    __table_args__ = (
        UniqueConstraint(
            "content_item_id", "artifact_key", name="uq_creative_asset_content_key"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True
    )
    content_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketing_content_items.id", ondelete="CASCADE"), index=True
    )
    artifact_key: Mapped[str] = mapped_column(String(120), index=True)
    asset_type: Mapped[str] = mapped_column(String(60), index=True)
    name: Mapped[str] = mapped_column(String(240))
    storage_path: Mapped[str] = mapped_column(String(1024))
    content_type: Mapped[str] = mapped_column(String(120), default="application/json")
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="ready", index=True)
    asset_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class SocialPublishRequest(Base):
    __tablename__ = "social_publish_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True
    )
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketing_campaigns.id", ondelete="CASCADE"), index=True
    )
    content_item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("marketing_content_items.id", ondelete="CASCADE"), index=True
    )
    requested_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approval_request_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("approval_requests.id", ondelete="SET NULL"), index=True
    )
    channel: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(32), default="waiting_approval", index=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    publish_mode: Mapped[str] = mapped_column(String(40), default="approval_only")
    payload_summary: Mapped[str] = mapped_column(Text, default="")
    outbound_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    request_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
