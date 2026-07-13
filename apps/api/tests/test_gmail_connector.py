from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.config import Settings
from app.core.database import SessionLocal
from app.models import (
    CustomerMessage,
    IntegrationAttachmentMetadata,
    IntegrationConnection,
    IntegrationCredential,
    IntegrationProvider,
    IntegrationSyncRun,
    Tenant,
)
from app.services.gmail_connector import GmailHistoryExpired, parse_gmail_message, sync_gmail_connection
from app.services.integration_security import decrypt_secret, encrypt_secret
from app.services.integrations import ensure_provider_catalog


def encoded(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")


def gmail_message(message_id: str, *, thread_id: str = "thread-1", sender: str = "Lead <lead@example.com>", attachment: bool = True):
    parts = [
        {"partId": "0", "mimeType": "text/plain", "filename": "", "body": {"data": encoded("Hello AK World, please share next steps."), "size": 40}},
    ]
    if attachment:
        parts.append({
            "partId": "1",
            "mimeType": "application/pdf",
            "filename": "brief.pdf",
            "headers": [{"name": "Content-Disposition", "value": "attachment; filename=brief.pdf"}],
            "body": {"attachmentId": f"att-{message_id}", "size": 2048},
        })
    return {
        "id": message_id,
        "threadId": thread_id,
        "labelIds": ["INBOX", "UNREAD"],
        "snippet": "Hello AK World",
        "internalDate": "1783820000000",
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": sender},
                {"name": "To", "value": "owner@akworld.example"},
                {"name": "Subject", "value": "Website inquiry"},
                {"name": "Message-ID", "value": f"<{message_id}@example.com>"},
            ],
            "parts": parts,
        },
    }


class FakeGmailTransport:
    def __init__(self, *, history_expired: bool = False):
        self.request_count = 0
        self.history_expired = history_expired
        self.messages = {"m1": gmail_message("m1"), "m2": gmail_message("m2", attachment=False)}
        self.refreshed = False

    def profile(self, access_token: str):
        self.request_count += 1
        return {"emailAddress": "owner@akworld.example", "historyId": "200"}

    def list_messages(self, access_token: str, *, query: str, max_results: int):
        self.request_count += 1
        return ["m1"][:max_results]

    def list_history(self, access_token: str, *, start_history_id: str, max_results: int):
        self.request_count += 1
        if self.history_expired:
            raise GmailHistoryExpired("expired")
        return ["m2"][:max_results], "300"

    def get_message(self, access_token: str, message_id: str):
        self.request_count += 1
        return self.messages[message_id]

    def refresh_token(self, *, refresh_token: str, client_id: str, client_secret: str):
        self.request_count += 1
        self.refreshed = True
        return {"access_token": "new-access-token", "expires_in": 3600, "token_type": "Bearer", "scope": "https://www.googleapis.com/auth/gmail.readonly"}


def live_settings() -> Settings:
    return Settings(
        app_env="test",
        gmail_live_readonly_enabled=True,
        gmail_oauth_client_id="client-id",
        gmail_oauth_client_secret="client-secret",
        gmail_oauth_redirect_uris=["http://localhost:3000/integrations/callback"],
        integration_secret_key="test-integration-secret-that-is-long-enough",
        jwt_secret="test-secret-that-is-long-enough-for-local-tests-only",
        gmail_sync_max_messages=10,
    )


def create_live_connection(*, expired: bool = False) -> str:
    with SessionLocal() as db:
        ensure_provider_catalog(db)
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        provider = db.scalar(select(IntegrationProvider).where(IntegrationProvider.provider_key == "gmail"))
        assert tenant and provider
        connection = IntegrationConnection(
            tenant_id=tenant.id,
            provider_id=provider.id,
            connection_key="gmail-live-readonly",
            display_name="AK World Gmail Read-only",
            status="connected",
            environment="staging",
            mode="read_only",
            scopes=["https://www.googleapis.com/auth/gmail.readonly"],
            rate_limit_limit=1000,
            rate_limit_remaining=1000,
            connection_metadata={"outbound_enabled": False},
        )
        db.add(connection)
        db.flush()
        encrypted, fingerprint = encrypt_secret({
            "access_token": "expired-token" if expired else "valid-token",
            "refresh_token": "refresh-token",
            "token_type": "Bearer",
            "scope": "https://www.googleapis.com/auth/gmail.readonly",
        })
        credential = IntegrationCredential(
            tenant_id=tenant.id,
            connection_id=connection.id,
            credential_key="gmail-live-oauth",
            secret_kind="oauth_token",
            encrypted_payload=encrypted,
            secret_fingerprint=fingerprint,
            expires_at=datetime.now(UTC) - timedelta(minutes=1) if expired else datetime.now(UTC) + timedelta(hours=1),
            credential_metadata={"provider": "gmail", "read_only": True},
        )
        db.add(credential)
        db.commit()
        return connection.id


def test_gmail_message_parser_extracts_body_sender_and_attachment_metadata():
    event = parse_gmail_message(gmail_message("m1"))
    assert event["customer_email"] == "lead@example.com"
    assert event["conversation_id"] == "thread-1"
    assert "next steps" in event["body"]
    assert event["attachments"][0]["filename"] == "brief.pdf"
    assert event["attachments"][0]["size_bytes"] == 2048


def test_initial_gmail_sync_imports_message_and_attachment_metadata():
    connection_id = create_live_connection()
    transport = FakeGmailTransport()
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection
        result = sync_gmail_connection(db, tenant_id=connection.tenant_id, connection_id=connection_id, transport=transport, settings=live_settings())
        assert result.imported == 1
        assert result.attachments == 1
        assert result.cursor == "200"
        assert result.token_rotated is False
        assert db.scalar(select(func.count(CustomerMessage.id))) == 1
        attachment = db.scalar(select(IntegrationAttachmentMetadata))
        assert attachment and attachment.filename == "brief.pdf"
        assert attachment.download_status == "metadata_only"
        run = db.get(IntegrationSyncRun, result.sync_run_id)
        assert run and run.evidence["external_actions"] is False
        assert run.evidence["attachment_downloads"] is False


def test_incremental_history_sync_and_duplicate_control():
    connection_id = create_live_connection()
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection
        first = sync_gmail_connection(db, tenant_id=connection.tenant_id, connection_id=connection_id, transport=FakeGmailTransport(), settings=live_settings())
        assert first.imported == 1
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection and connection.sync_cursor == "200"
        second = sync_gmail_connection(db, tenant_id=connection.tenant_id, connection_id=connection_id, transport=FakeGmailTransport(), settings=live_settings())
        assert second.imported == 1
        assert second.cursor == "300"
        assert db.scalar(select(func.count(CustomerMessage.id))) == 2


def test_expired_access_token_is_rotated_and_encrypted_credential_updated():
    connection_id = create_live_connection(expired=True)
    transport = FakeGmailTransport()
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection
        result = sync_gmail_connection(db, tenant_id=connection.tenant_id, connection_id=connection_id, transport=transport, settings=live_settings())
        assert result.token_rotated is True
        assert transport.refreshed is True
        credential = db.scalar(select(IntegrationCredential).where(IntegrationCredential.connection_id == connection_id))
        assert credential and credential.rotation_count == 1
        assert credential.rotated_at is not None
        payload = decrypt_secret(credential.encrypted_payload)
        assert payload["access_token"] == "new-access-token"
        assert payload["refresh_token"] == "refresh-token"


def test_expired_history_cursor_falls_back_to_bounded_full_sync():
    connection_id = create_live_connection()
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection
        connection.sync_cursor = "old-history-id"
        db.commit()
    transport = FakeGmailTransport(history_expired=True)
    with SessionLocal() as db:
        connection = db.get(IntegrationConnection, connection_id)
        assert connection
        result = sync_gmail_connection(db, tenant_id=connection.tenant_id, connection_id=connection_id, transport=transport, settings=live_settings())
        assert result.full_sync_fallback is True
        assert result.cursor == "200"
        run = db.get(IntegrationSyncRun, result.sync_run_id)
        assert run and run.evidence["sync_strategy"] == "full_sync_fallback"
