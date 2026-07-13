from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.access import utc_now, uuid_str


class IntegrationProvider(Base):
    __tablename__ = "integration_providers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    provider_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(180))
    category: Mapped[str] = mapped_column(String(80), index=True)
    auth_type: Mapped[str] = mapped_column(String(40), default="api_key")
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    default_scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    supports_inbound: Mapped[bool] = mapped_column(Boolean, default=True)
    supports_outbound: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    provider_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class IntegrationConnection(Base):
    __tablename__ = "integration_connections"
    __table_args__ = (UniqueConstraint("tenant_id", "connection_key", name="uq_integration_connection_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    provider_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_providers.id", ondelete="RESTRICT"), index=True)
    channel_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cx_channels.id", ondelete="SET NULL"), index=True)
    connection_key: Mapped[str] = mapped_column(String(140))
    display_name: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(40), default="disconnected", index=True)
    environment: Mapped[str] = mapped_column(String(40), default="sandbox", index=True)
    mode: Mapped[str] = mapped_column(String(40), default="read_only", index=True)
    external_account_id: Mapped[str | None] = mapped_column(String(320), index=True)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    sync_cursor: Mapped[str | None] = mapped_column(String(500))
    rate_limit_limit: Mapped[int] = mapped_column(Integer, default=1000)
    rate_limit_remaining: Mapped[int] = mapped_column(Integer, default=1000)
    rate_limit_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_health_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str] = mapped_column(Text, default="")
    connection_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class IntegrationCredential(Base):
    __tablename__ = "integration_credentials"
    __table_args__ = (UniqueConstraint("tenant_id", "credential_key", name="uq_integration_credential_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    credential_key: Mapped[str] = mapped_column(String(160))
    secret_kind: Mapped[str] = mapped_column(String(60), default="api_key")
    encrypted_payload: Mapped[str] = mapped_column(Text)
    secret_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    key_version: Mapped[str] = mapped_column(String(32), default="v1")
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    rotation_count: Mapped[int] = mapped_column(Integer, default=0)
    credential_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class IntegrationOAuthSession(Base):
    __tablename__ = "integration_oauth_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    state_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    verifier_hash: Mapped[str] = mapped_column(String(64))
    code_challenge: Mapped[str] = mapped_column(String(128))
    redirect_uri: Mapped[str] = mapped_column(String(500))
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class IntegrationWebhookEndpoint(Base):
    __tablename__ = "integration_webhook_endpoints"
    __table_args__ = (UniqueConstraint("tenant_id", "endpoint_key", name="uq_integration_webhook_tenant_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_credentials.id", ondelete="RESTRICT"), index=True)
    endpoint_key: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    replay_window_seconds: Mapped[int] = mapped_column(Integer, default=300)
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    endpoint_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class IntegrationWebhookReceipt(Base):
    __tablename__ = "integration_webhook_receipts"
    __table_args__ = (UniqueConstraint("endpoint_id", "external_event_id", name="uq_integration_webhook_event"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    endpoint_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_webhook_endpoints.id", ondelete="CASCADE"), index=True)
    external_event_id: Mapped[str] = mapped_column(String(320))
    payload_hash: Mapped[str] = mapped_column(String(64))
    signature_valid: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    processing_status: Mapped[str] = mapped_column(String(40), default="received", index=True)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class IntegrationSyncRun(Base):
    __tablename__ = "integration_sync_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    trigger_type: Mapped[str] = mapped_column(String(40), default="manual", index=True)
    status: Mapped[str] = mapped_column(String(40), default="running", index=True)
    cursor_before: Mapped[str | None] = mapped_column(String(500))
    cursor_after: Mapped[str | None] = mapped_column(String(500))
    items_read: Mapped[int] = mapped_column(Integer, default=0)
    items_imported: Mapped[int] = mapped_column(Integer, default=0)
    items_skipped: Mapped[int] = mapped_column(Integer, default=0)
    items_failed: Mapped[int] = mapped_column(Integer, default=0)
    provider_request_count: Mapped[int] = mapped_column(Integer, default=0)
    attachment_count: Mapped[int] = mapped_column(Integer, default=0)
    rate_limit_remaining_after: Mapped[int | None] = mapped_column(Integer)
    error_summary: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class IntegrationHealthCheck(Base):
    __tablename__ = "integration_health_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="healthy", index=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class IntegrationAttachmentMetadata(Base):
    __tablename__ = "integration_attachment_metadata"
    __table_args__ = (
        UniqueConstraint("connection_id", "provider_message_id", "provider_attachment_id", name="uq_integration_attachment_provider"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    customer_message_id: Mapped[str] = mapped_column(String(36), ForeignKey("cx_messages.id", ondelete="CASCADE"), index=True)
    provider_message_id: Mapped[str] = mapped_column(String(320), index=True)
    provider_attachment_id: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(500), default="")
    mime_type: Mapped[str] = mapped_column(String(200), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    content_id: Mapped[str | None] = mapped_column(String(500))
    is_inline: Mapped[bool] = mapped_column(Boolean, default=False)
    download_status: Mapped[str] = mapped_column(String(40), default="metadata_only", index=True)
    attachment_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)


class CalendarEventMirror(Base):
    __tablename__ = "integration_calendar_events"
    __table_args__ = (UniqueConstraint("connection_id", "external_event_id", name="uq_calendar_event_provider"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    connection_id: Mapped[str] = mapped_column(String(36), ForeignKey("integration_connections.id", ondelete="CASCADE"), index=True)
    external_event_id: Mapped[str] = mapped_column(String(320), index=True)
    calendar_id: Mapped[str] = mapped_column(String(320), default="primary", index=True)
    title: Mapped[str] = mapped_column(String(320))
    description: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(500), default="")
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    organizer_email: Mapped[str | None] = mapped_column(String(320), index=True)
    attendees: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    meeting_url: Mapped[str | None] = mapped_column(String(1000))
    provider_status: Mapped[str] = mapped_column(String(40), default="confirmed", index=True)
    visibility: Mapped[str] = mapped_column(String(40), default="default")
    updated_at_provider: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    event_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class IntegrationRoutingRule(Base):
    __tablename__ = "integration_routing_rules"
    __table_args__ = (UniqueConstraint("tenant_id", "rule_key", name="uq_integration_route_rule"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    rule_key: Mapped[str] = mapped_column(String(160))
    name: Mapped[str] = mapped_column(String(220))
    source_type: Mapped[str] = mapped_column(String(40), default="email", index=True)
    destination: Mapped[str] = mapped_column(String(60), default="support", index=True)
    priority: Mapped[int] = mapped_column(Integer, default=100, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    conditions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    action_mode: Mapped[str] = mapped_column(String(40), default="suggest_only")
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class IntegrationRouteDecision(Base):
    __tablename__ = "integration_route_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uuid_str)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("integration_routing_rules.id", ondelete="SET NULL"), index=True)
    source_type: Mapped[str] = mapped_column(String(40), index=True)
    source_record_id: Mapped[str] = mapped_column(String(36), index=True)
    destination: Mapped[str] = mapped_column(String(60), index=True)
    status: Mapped[str] = mapped_column(String(40), default="suggested", index=True)
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
