from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SocialChannel = Literal[
    "facebook",
    "instagram",
    "linkedin",
    "tiktok",
    "youtube",
    "whatsapp",
    "x",
    "email",
    "website",
    "google_ads",
    "multi_channel",
]

ContentType = Literal[
    "campaign_plan",
    "social_post",
    "ad_copy",
    "email_copy",
    "landing_page_copy",
    "creative_brief",
]


class MarketingRuntimeCapabilityRead(BaseModel):
    runtime_enabled: bool
    ai_generation_enabled: bool
    outbound_publish_enabled: bool
    generation_mode: str
    private_artifact_storage: bool
    image_generation_enabled: bool
    video_generation_enabled: bool
    connector_write_access: bool
    approval_required_before_publish: bool
    sensitive_inputs_allowed: bool
    max_campaigns_per_tenant: int
    max_content_items_per_campaign: int
    max_brief_characters: int
    max_artifact_bytes: int


class MarketingCampaignCreate(BaseModel):
    campaign_key: str = Field(min_length=3, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=3, max_length=220)
    objective: str = Field(min_length=20, max_length=12000)
    linked_project_id: str | None = Field(default=None, max_length=36)
    audience: dict[str, Any] = Field(default_factory=dict)
    channels: list[SocialChannel] = Field(default_factory=lambda: ["multi_channel"], min_length=1, max_length=10)
    data_classification: Literal["public", "internal"] = "internal"
    settings: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("campaign_key", "name", "objective")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class MarketingCampaignUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=220)
    objective: str | None = Field(default=None, min_length=20, max_length=12000)
    status: Literal["draft", "planning", "ready", "active", "paused", "completed", "archived", "failed"] | None = None
    linked_project_id: str | None = Field(default=None, max_length=36)
    audience: dict[str, Any] | None = None
    channels: list[SocialChannel] | None = Field(default=None, min_length=1, max_length=10)
    data_classification: Literal["public", "internal"] | None = None
    settings: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("name", "objective")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class MarketingCampaignRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    linked_project_id: str | None
    campaign_key: str
    name: str
    objective: str
    status: str
    audience: dict[str, Any]
    channels: list[str]
    data_classification: str
    settings: dict[str, Any]
    metadata: dict[str, Any]
    content_count: int
    asset_count: int
    publish_request_count: int
    created_at: datetime
    updated_at: datetime


class MarketingContentGenerationCreate(BaseModel):
    content_key: str = Field(min_length=3, max_length=140, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    content_type: ContentType = "campaign_plan"
    title: str = Field(min_length=3, max_length=220)
    brief: str = Field(min_length=20, max_length=12000)
    primary_channel: SocialChannel = "multi_channel"
    instruction: str = Field(
        default="Create one governed marketing content package.",
        min_length=10,
        max_length=4000,
    )
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("content_key", "title", "brief", "instruction", "idempotency_key")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class MarketingContentItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    job_run_id: str | None
    ai_execution_id: str | None
    content_key: str
    content_type: str
    title: str
    brief: str
    primary_channel: str
    status: str
    generation_mode: str
    copy_text: str
    structured_content: dict[str, Any]
    error_message: str | None
    metadata: dict[str, Any]
    created_at: datetime
    completed_at: datetime | None


class CreativeAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    content_item_id: str
    artifact_key: str
    asset_type: str
    name: str
    content_type: str
    byte_size: int
    checksum: str
    status: str
    metadata: dict[str, Any]
    created_at: datetime


class MarketingGenerationRead(BaseModel):
    campaign: MarketingCampaignRead
    content_item: MarketingContentItemRead
    job_id: str
    job_status: str


class SocialPublishRequestCreate(BaseModel):
    content_item_id: str = Field(min_length=36, max_length=36)
    channel: SocialChannel
    scheduled_for: datetime | None = None
    payload_summary: str = Field(default="", max_length=2000)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("payload_summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        return value.strip()


class SocialPublishRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    content_item_id: str
    approval_request_id: str | None
    approval_status: str | None
    channel: str
    status: str
    scheduled_for: datetime | None
    publish_mode: str
    payload_summary: str
    outbound_enabled: bool
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
