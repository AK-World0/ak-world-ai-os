from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


ALLOWED_DEVELOPER_SCOPES = {
    "intelligence.command",
    "intelligence.brain",
    "builders.plan",
}


class DeveloperAPIKeyCreate(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    scopes: list[str] = Field(default_factory=lambda: ["intelligence.command"], min_length=1, max_length=10)
    rate_limit_per_minute: int = Field(default=60, ge=1, le=600)
    monthly_request_limit: int | None = Field(default=None, ge=1, le=10_000_000)
    expires_at: datetime | None = None

    @field_validator("scopes")
    @classmethod
    def validate_scopes(cls, value: list[str]) -> list[str]:
        normalized = sorted({item.strip() for item in value if item.strip()})
        unknown = [item for item in normalized if item not in ALLOWED_DEVELOPER_SCOPES]
        if unknown:
            raise ValueError(f"Unsupported developer API scopes: {', '.join(unknown)}")
        if not normalized:
            raise ValueError("At least one developer API scope is required")
        return normalized


class DeveloperAPIKeyRead(BaseModel):
    id: str
    name: str
    key_prefix: str
    status: str
    scopes: list[str]
    rate_limit_per_minute: int
    monthly_request_limit: int | None
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class DeveloperAPIKeyCreated(DeveloperAPIKeyRead):
    secret_key: str
    warning: str = "This secret is shown once. Store it securely; AK World does not persist the plaintext key."


class IntelligenceCommandCreate(BaseModel):
    input: str = Field(min_length=1, max_length=12_000)
    capability: Literal[
        "auto",
        "chat",
        "research",
        "company_ops",
        "website_builder",
        "software_builder",
        "image",
        "video",
        "voice",
    ] = "auto"
    quality_mode: Literal["fast", "balanced", "max"] = "balanced"
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=140)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IntelligenceUsageRead(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_microusd: int = 0


class IntelligenceCommandRead(BaseModel):
    request_id: str
    engine: str = "ak-world-intelligence-v1"
    capability: str
    quality_mode: str
    execution_scope: str
    status: str
    result: str | None
    execution_id: str | None
    quality_passes: int
    provider_hidden: bool = True
    usage: IntelligenceUsageRead
    metadata: dict[str, Any] = Field(default_factory=dict)
