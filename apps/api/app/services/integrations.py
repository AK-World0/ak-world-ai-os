from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CommunicationChannel,
    CustomerActivity,
    CustomerConversation,
    CustomerIdentity,
    CustomerMessage,
    IntegrationAttachmentMetadata,
    IntegrationConnection,
    IntegrationProvider,
    IntegrationSyncRun,
)
from app.models.access import utc_now


PROVIDER_CATALOG = [
    {
        "provider_key": "gmail",
        "display_name": "Gmail",
        "category": "communication",
        "auth_type": "oauth2_pkce",
        "capabilities": ["read_messages", "read_threads", "read_attachment_metadata", "incremental_history"],
        "default_scopes": ["https://www.googleapis.com/auth/gmail.readonly"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {
            "sync_strategy": "history_id",
            "attachment_policy": "metadata_only",
            "outbound_enabled": False,
        },
    },
    {
        "provider_key": "whatsapp_sandbox",
        "display_name": "WhatsApp Business Sandbox",
        "category": "communication",
        "auth_type": "api_key",
        "capabilities": ["receive_messages", "verify_webhooks"],
        "default_scopes": ["messages.read"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {},
    },
    {
        "provider_key": "google_calendar",
        "display_name": "Google Calendar",
        "category": "calendar",
        "auth_type": "oauth2_pkce",
        "capabilities": ["read_events", "read_attendees", "incremental_sync"],
        "default_scopes": ["https://www.googleapis.com/auth/calendar.readonly"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {"sync_strategy": "sync_token", "outbound_enabled": False},
    },
    {
        "provider_key": "google_drive",
        "display_name": "Google Drive",
        "category": "files",
        "auth_type": "oauth2_pkce",
        "capabilities": ["read_files", "read_metadata"],
        "default_scopes": ["drive.readonly"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {},
    },
    {
        "provider_key": "github",
        "display_name": "GitHub",
        "category": "development",
        "auth_type": "oauth2_pkce",
        "capabilities": ["read_repositories", "read_pull_requests", "verify_webhooks"],
        "default_scopes": ["repo:status", "read:org"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {},
    },
    {
        "provider_key": "generic_webhook",
        "display_name": "Generic Signed Webhook",
        "category": "developer",
        "auth_type": "webhook_secret",
        "capabilities": ["receive_events", "verify_webhooks"],
        "default_scopes": ["events.read"],
        "supports_inbound": True,
        "supports_outbound": False,
        "provider_metadata": {},
    },
]


def ensure_provider_catalog(db: Session) -> None:
    for spec in PROVIDER_CATALOG:
        provider = db.scalar(select(IntegrationProvider).where(IntegrationProvider.provider_key == spec["provider_key"]))
        if provider is None:
            provider = IntegrationProvider(**spec)
            db.add(provider)
        else:
            for key, value in spec.items():
                setattr(provider, key, value)
    db.flush()


def slug(value: str, fallback: str = "item") -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return normalized or fallback


def customer_duplicate_key(name: str, email: str | None, external_id: str) -> str:
    if email:
        return f"email:{email.strip().lower()}"
    return f"integration:{external_id or slug(name)}"


def _channel_for_connection(db: Session, tenant_id: str, connection: IntegrationConnection, *, sandbox: bool) -> CommunicationChannel:
    channel = None
    if connection.channel_id:
        channel = db.scalar(
            select(CommunicationChannel).where(
                CommunicationChannel.id == connection.channel_id,
                CommunicationChannel.tenant_id == tenant_id,
            )
        )
    if channel is None:
        channel = CommunicationChannel(
            tenant_id=tenant_id,
            channel_key=f"integration-{connection.connection_key}",
            channel_type="email" if "gmail" in connection.connection_key else "integration",
            provider="gmail" if "gmail" in connection.connection_key else "integration-gateway",
            display_name=connection.display_name,
            external_identifier=connection.external_account_id,
            status="connected",
            inbound_enabled=True,
            outbound_enabled=False,
            scopes=list(connection.scopes or []),
            channel_metadata={"connection_id": connection.id, "read_only": True, "sandbox": sandbox},
        )
        db.add(channel)
        db.flush()
        connection.channel_id = channel.id
    return channel


def ingest_provider_events(
    db: Session,
    *,
    tenant_id: str,
    connection: IntegrationConnection,
    events: list[dict[str, Any]],
    actor_user_id: str | None,
    trigger_type: str,
    sandbox: bool,
    cursor_after: str | None,
    provider_request_count: int = 0,
    run_evidence: dict[str, Any] | None = None,
) -> IntegrationSyncRun:
    if connection.mode != "read_only":
        raise ValueError("Only read-only ingestion is enabled")
    if sandbox and connection.environment != "sandbox":
        raise ValueError("Sandbox ingestion requires a sandbox connection")
    if connection.rate_limit_remaining < max(1, provider_request_count):
        raise ValueError("Connection rate limit exhausted")

    run = IntegrationSyncRun(
        tenant_id=tenant_id,
        connection_id=connection.id,
        trigger_type=trigger_type,
        status="running",
        cursor_before=connection.sync_cursor,
        items_read=len(events),
        provider_request_count=provider_request_count,
    )
    db.add(run)
    db.flush()
    channel = _channel_for_connection(db, tenant_id, connection, sandbox=sandbox)

    imported = skipped = failed = attachment_count = 0
    for event in events:
        try:
            event_id = str(event.get("event_id") or "").strip()
            message_id = str(event.get("message_id") or event_id).strip()
            conversation_external_id = str(event.get("conversation_id") or event_id).strip()
            customer_external_id = str(event.get("customer_id") or "anonymous").strip()
            body = str(event.get("body") or "").strip()
            if not event_id or not message_id or not conversation_external_id or not body:
                failed += 1
                continue
            existing_message = db.scalar(
                select(CustomerMessage).where(
                    CustomerMessage.tenant_id == tenant_id,
                    CustomerMessage.channel_message_id == f"{connection.id}:{message_id}",
                )
            )
            if existing_message:
                skipped += 1
                continue

            customer_name = str(event.get("customer_name") or "Unknown Customer").strip()
            email = str(event.get("customer_email") or "").strip().lower() or None
            duplicate_key = customer_duplicate_key(customer_name, email, customer_external_id)
            customer = db.scalar(
                select(CustomerIdentity).where(
                    CustomerIdentity.tenant_id == tenant_id,
                    CustomerIdentity.duplicate_key == duplicate_key,
                )
            )
            if customer is None:
                customer_key = f"int-{slug(customer_external_id, 'customer')}"
                customer = CustomerIdentity(
                    tenant_id=tenant_id,
                    customer_key=customer_key[:140],
                    duplicate_key=duplicate_key[:420],
                    display_name=customer_name[:220],
                    company_name=str(event.get("company_name") or customer_name)[:220],
                    primary_contact_name=customer_name[:200],
                    email=email,
                    preferred_channel=channel.channel_type,
                    customer_metadata={"integration_connection_id": connection.id, "external_id": customer_external_id},
                )
                db.add(customer)
                db.flush()

            conversation_key = f"int-{connection.id[:8]}-{slug(conversation_external_id)}"[:160]
            conversation = db.scalar(
                select(CustomerConversation).where(
                    CustomerConversation.tenant_id == tenant_id,
                    CustomerConversation.conversation_key == conversation_key,
                )
            )
            if conversation is None:
                conversation = CustomerConversation(
                    tenant_id=tenant_id,
                    customer_id=customer.id,
                    channel_id=channel.id,
                    conversation_key=conversation_key,
                    subject=str(event.get("subject") or "Imported conversation")[:260],
                    status="open",
                    priority=str(event.get("priority") or "P3")[:16],
                    intent=str(event.get("intent") or "unknown")[:120],
                    sentiment=str(event.get("sentiment") or "neutral")[:40],
                    ai_handling_state="unassigned",
                    conversation_metadata={"integration_connection_id": connection.id, "external_id": conversation_external_id},
                )
                db.add(conversation)
                db.flush()

            created_at = event.get("created_at")
            if isinstance(created_at, str):
                try:
                    created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
                except ValueError:
                    created_at = utc_now()
            if not isinstance(created_at, datetime):
                created_at = utc_now()

            metadata = {
                "integration_connection_id": connection.id,
                "sandbox": sandbox,
                "event_id": event_id,
                "provider": event.get("provider") or "integration",
                "labels": list(event.get("labels") or []),
                "headers": dict(event.get("headers") or {}),
                "attachment_count": len(event.get("attachments") or []),
            }
            message = CustomerMessage(
                tenant_id=tenant_id,
                conversation_id=conversation.id,
                message_key=f"int-{connection.id[:8]}-{slug(message_id)}"[:180],
                channel_message_id=f"{connection.id}:{message_id}",
                direction="inbound",
                sender_type="customer",
                sender_id=customer_external_id[:120],
                sender_name=customer_name[:200],
                body_text=body,
                status="received",
                intent=str(event.get("intent") or "unknown")[:120],
                sentiment=str(event.get("sentiment") or "neutral")[:40],
                external_action=False,
                message_metadata=metadata,
                created_at=created_at,
            )
            db.add(message)
            db.flush()

            for attachment in list(event.get("attachments") or []):
                attachment_id = str(attachment.get("attachment_id") or attachment.get("part_id") or "").strip()
                if not attachment_id:
                    continue
                item = IntegrationAttachmentMetadata(
                    tenant_id=tenant_id,
                    connection_id=connection.id,
                    customer_message_id=message.id,
                    provider_message_id=message_id[:320],
                    provider_attachment_id=attachment_id[:500],
                    filename=str(attachment.get("filename") or "")[:500],
                    mime_type=str(attachment.get("mime_type") or "application/octet-stream")[:200],
                    size_bytes=max(0, int(attachment.get("size_bytes") or 0)),
                    content_id=(str(attachment.get("content_id"))[:500] if attachment.get("content_id") else None),
                    is_inline=bool(attachment.get("is_inline")),
                    download_status="metadata_only",
                    attachment_metadata={"provider": event.get("provider") or "integration", "downloaded": False},
                )
                db.add(item)
                attachment_count += 1

            conversation.unread_count += 1
            conversation.last_message_at = created_at
            db.add(
                CustomerActivity(
                    tenant_id=tenant_id,
                    customer_id=customer.id,
                    conversation_id=conversation.id,
                    event_type="integration.message_ingested",
                    title="Read-only provider message imported",
                    summary=body[:240],
                    actor_type="system",
                    actor_id=actor_user_id,
                    evidence={
                        "connection_id": connection.id,
                        "event_id": event_id,
                        "external_action": False,
                        "sandbox": sandbox,
                        "attachment_count": len(event.get("attachments") or []),
                    },
                )
            )
            imported += 1
        except (ValueError, TypeError):
            failed += 1

    now = datetime.now(UTC)
    if cursor_after is None:
        cursor_after = hashlib.sha256(f"{connection.id}:{now.isoformat()}:{len(events)}".encode()).hexdigest()[:24]
    consumed = max(1, provider_request_count)
    remaining = max(0, connection.rate_limit_remaining - consumed)
    run.items_imported = imported
    run.items_skipped = skipped
    run.items_failed = failed
    run.attachment_count = attachment_count
    run.status = "completed" if failed == 0 else "completed_with_errors"
    run.cursor_after = cursor_after
    run.completed_at = now
    run.rate_limit_remaining_after = remaining
    run.evidence = {
        "read_only": True,
        "sandbox": sandbox,
        "external_actions": False,
        "attachment_downloads": False,
        **(run_evidence or {}),
    }
    connection.sync_cursor = cursor_after
    connection.last_sync_at = now
    connection.status = "connected"
    connection.rate_limit_remaining = remaining
    connection.last_error = "" if failed == 0 else f"{failed} item(s) failed during import"
    channel.last_sync_at = now
    db.flush()
    return run


def ingest_sandbox_events(
    db: Session,
    *,
    tenant_id: str,
    connection: IntegrationConnection,
    events: list[dict[str, Any]],
    actor_user_id: str,
    trigger_type: str = "manual",
) -> IntegrationSyncRun:
    return ingest_provider_events(
        db,
        tenant_id=tenant_id,
        connection=connection,
        events=events,
        actor_user_id=actor_user_id,
        trigger_type=trigger_type,
        sandbox=True,
        cursor_after=None,
        provider_request_count=len(events),
        run_evidence={"source": "sandbox_fixture"},
    )
