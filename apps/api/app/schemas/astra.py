from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, EmailStr, Field


class AstraGuestChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    guest_key: str = Field(min_length=16, max_length=160)


class AstraGuestChatResponse(BaseModel):
    answer: str
    execution_id: str
    model_label: str = "Astra Smart"
    guest_responses_remaining: int = 0
    credits_used: int = 5
    truncated: bool = False


class AstraAttachmentPolicyRead(BaseModel):
    plan_code: str
    max_files_per_message: int
    image_max_bytes: int
    document_max_bytes: int
    ttl_minutes: int
    allowed_content_types: list[str]


class AstraAttachmentRead(BaseModel):
    id: str
    original_filename: str
    content_type: str
    attachment_kind: str
    byte_size: int
    status: str
    expires_at: datetime
    created_at: datetime


class AstraGoogleDriveAttachmentCreate(BaseModel):
    file_id: str = Field(min_length=8, max_length=240, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(default="Google Drive file", min_length=1, max_length=220)
    mime_type: str = Field(default="application/octet-stream", min_length=3, max_length=255)
    resource_key: str | None = Field(default=None, min_length=4, max_length=512, pattern=r"^[A-Za-z0-9_-]+$")


class AstraRealtimeTokenRead(BaseModel):
    value: str
    expires_at: int | None = None
    execution_id: str
    model: str
    voice: str


class AstraRealtimeCallRead(BaseModel):
    sdp: str
    execution_id: str
    model: str
    voice: str


class AstraRealtimeSessionFinalize(BaseModel):
    status: str = Field(pattern=r"^(connected|failed)$")
    detail: str | None = Field(default=None, max_length=500)


class AstraMemoryRead(BaseModel):
    id: str
    category: str
    memory_text: str
    confidence: int
    created_at: datetime
    updated_at: datetime


class AstraUsageRead(BaseModel):
    plan_code: str
    window_started_at: datetime
    reset_at: datetime
    category_reset_at: dict[str, str] | None = None
    text_used: int
    text_limit: int | None
    text_remaining: int | None
    text_full_quality_limit: int | None = None
    text_full_quality_remaining: int | None = None
    lite_active: bool = False
    website_used: int
    website_limit: int | None
    website_remaining: int | None
    file_used: int
    file_limit: int | None
    file_remaining: int | None
    image_used: int
    image_limit: int | None
    image_remaining: int | None


class AstraRegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=256)
    device_id: str = Field(default="", max_length=200)
    turnstile_token: str = Field(default="", max_length=4096)


class AstraGoogleStartRead(BaseModel):
    authorization_url: str


class AstraImportGuestRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    answer: str = Field(min_length=1, max_length=12000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AstraImportGuestRead(BaseModel):
    conversation_id: str


class AstraSsoTicketCreate(BaseModel):
    target_workspace: str = Field(min_length=2, max_length=80)


class AstraSsoTicketRead(BaseModel):
    ticket: str
    expires_in_seconds: int = 120


class AstraSsoExchangeRequest(BaseModel):
    ticket: str = Field(min_length=32, max_length=4096)


class AstraPlanRead(BaseModel):
    code: str
    name: str
    description: str
    display_price: str
    credits_label: str
    features: list[str]
    upgrade_available: bool


class AstraPublicConfigRead(BaseModel):
    product_name: str = "Astra AI"
    guest_free_responses: int
    registered_free_credits: int = 0
    credits_per_standard_response: int = 0
    free_daily_requests: int = 20
    free_full_quality_requests: int = 15
    free_soft_upgrade_after: int = 12
    free_strong_upgrade_after: int = 14
    free_daily_website_analyses: int = 1
    free_daily_file_analyses: int = 1
    free_daily_image_generations: int = 1
    google_sign_in_enabled: bool
    password_registration_enabled: bool = False
    google_identity_required_for_free: bool = True
    turnstile_enabled: bool = False
    turnstile_site_key: str = ""
    google_drive_enabled: bool = False
    google_drive_client_id: str = ""
    google_drive_picker_api_key: str = ""
    google_drive_app_id: str = ""
    realtime_enabled: bool = False
    realtime_model_label: str = "Astra Live"
    realtime_voice: str = ""
    business_os_base_url: str
    plans: list[AstraPlanRead]
