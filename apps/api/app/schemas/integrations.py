from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ProviderRead(BaseModel):
    id: str
    provider_key: str
    display_name: str
    category: str
    auth_type: str
    capabilities: list[str]
    default_scopes: list[str]
    supports_inbound: bool
    supports_outbound: bool
    is_active: bool


class ConnectionCreate(BaseModel):
    provider_key: str = Field(min_length=2, max_length=100)
    connection_key: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9][a-z0-9-]*$")
    display_name: str = Field(min_length=2, max_length=180)
    environment: Literal["sandbox", "staging"] = "sandbox"
    mode: Literal["read_only"] = "read_only"
    external_account_id: str | None = Field(default=None, max_length=320)
    scopes: list[str] = Field(default_factory=list, max_length=30)
    rate_limit_limit: int = Field(default=1000, ge=1, le=100_000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConnectionUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=180)
    status: Literal["disconnected", "configured", "connected", "degraded", "disabled"] | None = None
    scopes: list[str] | None = Field(default=None, max_length=30)
    rate_limit_limit: int | None = Field(default=None, ge=1, le=100_000)
    metadata: dict[str, Any] | None = None


class ConnectionRead(BaseModel):
    id: str
    provider_id: str
    provider_key: str
    provider_name: str
    category: str
    auth_type: str
    channel_id: str | None
    connection_key: str
    display_name: str
    status: str
    environment: str
    mode: str
    external_account_id: str | None
    scopes: list[str]
    sync_cursor: str | None
    rate_limit_limit: int
    rate_limit_remaining: int
    rate_limit_reset_at: datetime | None
    last_sync_at: datetime | None
    last_health_at: datetime | None
    last_error: str
    metadata: dict[str, Any]
    credential_count: int
    webhook_count: int
    created_at: datetime
    updated_at: datetime


class CredentialCreate(BaseModel):
    credential_key: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9][a-z0-9-]*$")
    secret_kind: Literal["api_key", "oauth_token", "webhook_secret", "service_account"] = "api_key"
    secret_payload: dict[str, Any]
    expires_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("secret_payload")
    @classmethod
    def reject_empty_secret(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value or not any(str(item).strip() for item in value.values()):
            raise ValueError("secret_payload must contain at least one non-empty value")
        return value


class CredentialRead(BaseModel):
    id: str
    connection_id: str
    credential_key: str
    secret_kind: str
    secret_fingerprint: str
    key_version: str
    status: str
    expires_at: datetime | None
    last_used_at: datetime | None
    rotated_at: datetime | None
    rotation_count: int
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class OAuthStartRequest(BaseModel):
    redirect_uri: str = Field(min_length=8, max_length=500)
    scopes: list[str] = Field(default_factory=list, max_length=30)


class OAuthStartRead(BaseModel):
    session_id: str
    state: str
    code_verifier: str
    code_challenge: str
    authorization_url: str
    expires_at: datetime
    sandbox_only: bool = True
    live_readonly_available: bool = False


class OAuthCallbackRequest(BaseModel):
    state: str = Field(min_length=20, max_length=300)
    code_verifier: str = Field(min_length=20, max_length=300)
    authorization_code: str = Field(min_length=2, max_length=500)


class WebhookEndpointCreate(BaseModel):
    endpoint_key: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9][a-z0-9-]*$")
    credential_id: str
    replay_window_seconds: int = Field(default=300, ge=30, le=1800)
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebhookEndpointRead(BaseModel):
    id: str
    connection_id: str
    credential_id: str
    endpoint_key: str
    status: str
    replay_window_seconds: int
    last_event_at: datetime | None
    metadata: dict[str, Any]
    created_at: datetime


class SandboxEvent(BaseModel):
    event_id: str = Field(min_length=1, max_length=320)
    message_id: str = Field(min_length=1, max_length=320)
    conversation_id: str = Field(min_length=1, max_length=320)
    customer_id: str = Field(min_length=1, max_length=320)
    customer_name: str = Field(min_length=1, max_length=220)
    customer_email: str | None = Field(default=None, max_length=320)
    company_name: str | None = Field(default=None, max_length=220)
    subject: str = Field(default="Sandbox inbound message", max_length=260)
    body: str = Field(min_length=1, max_length=50_000)
    priority: Literal["P1", "P2", "P3", "P4"] = "P3"
    intent: str = Field(default="unknown", max_length=120)
    sentiment: str = Field(default="neutral", max_length=40)
    created_at: datetime | None = None


class SandboxIngestionRequest(BaseModel):
    events: list[SandboxEvent] = Field(min_length=1, max_length=100)
    cursor: str | None = Field(default=None, max_length=500)


class SyncRunRead(BaseModel):
    id: str
    connection_id: str
    connection_name: str
    trigger_type: str
    status: str
    cursor_before: str | None
    cursor_after: str | None
    items_read: int
    items_imported: int
    items_skipped: int
    items_failed: int
    provider_request_count: int
    attachment_count: int
    rate_limit_remaining_after: int | None
    error_summary: str
    evidence: dict[str, Any]
    started_at: datetime
    completed_at: datetime | None


class HealthCheckRead(BaseModel):
    id: str
    connection_id: str
    connection_name: str
    status: str
    latency_ms: int
    details: dict[str, Any]
    checked_at: datetime


class IntegrationOverview(BaseModel):
    providers: int
    connections: int
    connected: int
    degraded: int
    credentials: int
    webhooks: int
    sync_runs_24h: int
    imported_24h: int
    failed_24h: int
    outbound_enabled: bool = False
    sandbox_only: bool = True
    live_readonly_available: bool = False
    secret_vault: str = "encrypted-reference"
    provider_status_counts: dict[str, int]


class GmailSyncRequest(BaseModel):
    trigger_type: Literal["manual", "scheduled"] = "manual"
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=240)


class GmailSyncJobRead(BaseModel):
    job_id: str
    status: str
    handler_key: str
    connection_id: str
    read_only: bool = True
    outbound_enabled: bool = False


class GmailConnectionStatus(BaseModel):
    connection_id: str
    provider: str = "gmail"
    live_readonly_enabled: bool
    connection_environment: str
    connection_mode: str
    approved_scope: bool
    oauth_token_configured: bool
    token_expires_at: datetime | None
    token_rotation_count: int
    sync_cursor: str | None
    last_sync_at: datetime | None
    attachment_metadata_count: int
    outbound_enabled: bool = False


class AttachmentMetadataRead(BaseModel):
    id: str
    connection_id: str
    customer_message_id: str
    provider_message_id: str
    filename: str
    mime_type: str
    size_bytes: int
    content_id: str | None
    is_inline: bool
    download_status: str
    metadata: dict[str, Any]
    created_at: datetime


class CalendarSyncRequest(BaseModel):
    trigger_type: Literal["manual", "scheduled"] = "manual"
    idempotency_key: str | None = Field(default=None, min_length=3, max_length=240)

class CalendarEventRead(BaseModel):
    id: str
    connection_id: str
    external_event_id: str
    calendar_id: str
    title: str
    description: str
    location: str
    start_at: datetime
    end_at: datetime
    organizer_email: str | None
    attendees: list[dict[str, Any]]
    meeting_url: str | None
    provider_status: str
    visibility: str
    metadata: dict[str, Any]

class RoutingRuleCreate(BaseModel):
    rule_key: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str = Field(min_length=2, max_length=220)
    source_type: Literal["email", "calendar"] = "email"
    destination: Literal["crm", "support", "task", "meeting"] = "support"
    priority: int = Field(default=100, ge=1, le=1000)
    conditions: dict[str, Any] = Field(default_factory=dict)
    action_mode: Literal["suggest_only", "create_internal_record"] = "suggest_only"
    requires_human_review: bool = True

class RoutingRuleRead(BaseModel):
    id: str
    rule_key: str
    name: str
    source_type: str
    destination: str
    priority: int
    enabled: bool
    conditions: dict[str, Any]
    action_mode: str
    requires_human_review: bool
    created_at: datetime

class RouteDecisionRead(BaseModel):
    id: str
    rule_id: str | None
    source_type: str
    source_record_id: str
    destination: str
    status: str
    confidence: int
    evidence: dict[str, Any]
    created_at: datetime

class ConnectorMonitoringRead(BaseModel):
    total_connections: int
    healthy_connections: int
    degraded_connections: int
    stale_connections: int
    sync_runs_24h: int
    failed_sync_runs_24h: int
    imported_items_24h: int
    calendar_events_upcoming: int
    routing_decisions_24h: int
    outbound_enabled: bool = False
