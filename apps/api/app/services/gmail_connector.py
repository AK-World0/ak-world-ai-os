from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import IntegrationConnection, IntegrationCredential, IntegrationProvider
from app.services.integration_security import decrypt_secret, encrypt_secret
from app.services.integrations import ingest_provider_events


class GmailConnectorError(RuntimeError):
    pass


class GmailHistoryExpired(GmailConnectorError):
    pass


@dataclass(frozen=True)
class GmailSyncResult:
    sync_run_id: str
    imported: int
    skipped: int
    failed: int
    attachments: int
    cursor: str | None
    request_count: int
    token_rotated: bool
    full_sync_fallback: bool


class GmailTransport(Protocol):
    request_count: int

    def profile(self, access_token: str) -> dict[str, Any]: ...

    def list_messages(self, access_token: str, *, query: str, max_results: int) -> list[str]: ...

    def list_history(self, access_token: str, *, start_history_id: str, max_results: int) -> tuple[list[str], str | None]: ...

    def get_message(self, access_token: str, message_id: str) -> dict[str, Any]: ...

    def refresh_token(self, *, refresh_token: str, client_id: str, client_secret: str) -> dict[str, Any]: ...


class HttpGmailTransport:
    def __init__(self, settings: Settings | None = None, client: httpx.Client | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = client or httpx.Client(timeout=self.settings.gmail_request_timeout_seconds)
        self.request_count = 0

    def _get(self, url: str, access_token: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.request_count += 1
        response = self.client.get(url, headers={"Authorization": f"Bearer {access_token}"}, params=params)
        if response.status_code == 404 and "/history" in url:
            raise GmailHistoryExpired("Stored Gmail history cursor is no longer available")
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "unknown")
            raise GmailConnectorError(f"Gmail rate limit reached; retry after {retry}")
        if response.status_code >= 400:
            raise GmailConnectorError(f"Gmail API request failed with HTTP {response.status_code}")
        data = response.json()
        if not isinstance(data, dict):
            raise GmailConnectorError("Gmail API returned an invalid response")
        return data

    def profile(self, access_token: str) -> dict[str, Any]:
        return self._get(f"{self.settings.gmail_api_base_url}/users/me/profile", access_token)

    def list_messages(self, access_token: str, *, query: str, max_results: int) -> list[str]:
        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < max_results:
            params: dict[str, Any] = {"maxResults": min(100, max_results - len(ids)), "q": query}
            if page_token:
                params["pageToken"] = page_token
            payload = self._get(f"{self.settings.gmail_api_base_url}/users/me/messages", access_token, params)
            ids.extend(str(item.get("id")) for item in payload.get("messages", []) if item.get("id"))
            page_token = payload.get("nextPageToken")
            if not page_token:
                break
        return ids[:max_results]

    def list_history(self, access_token: str, *, start_history_id: str, max_results: int) -> tuple[list[str], str | None]:
        ids: list[str] = []
        page_token: str | None = None
        latest_history_id: str | None = None
        while len(ids) < max_results:
            params: dict[str, Any] = {
                "startHistoryId": start_history_id,
                "historyTypes": "messageAdded",
                "maxResults": min(100, max_results),
            }
            if page_token:
                params["pageToken"] = page_token
            payload = self._get(f"{self.settings.gmail_api_base_url}/users/me/history", access_token, params)
            latest_history_id = str(payload.get("historyId") or latest_history_id or "") or None
            for history in payload.get("history", []):
                for added in history.get("messagesAdded", []):
                    message_id = added.get("message", {}).get("id")
                    if message_id and message_id not in ids:
                        ids.append(str(message_id))
                        if len(ids) >= max_results:
                            break
            page_token = payload.get("nextPageToken")
            if not page_token or len(ids) >= max_results:
                break
        return ids, latest_history_id

    def get_message(self, access_token: str, message_id: str) -> dict[str, Any]:
        return self._get(
            f"{self.settings.gmail_api_base_url}/users/me/messages/{message_id}",
            access_token,
            {"format": "full"},
        )

    def refresh_token(self, *, refresh_token: str, client_id: str, client_secret: str) -> dict[str, Any]:
        self.request_count += 1
        response = self.client.post(
            self.settings.gmail_oauth_token_url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code >= 400:
            raise GmailConnectorError(f"Gmail token refresh failed with HTTP {response.status_code}")
        payload = response.json()
        if not isinstance(payload, dict) or not payload.get("access_token"):
            raise GmailConnectorError("Gmail token refresh response is invalid")
        return payload


def build_gmail_authorization_url(*, state: str, code_challenge: str, redirect_uri: str, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    params = {
        "client_id": config.gmail_oauth_client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": config.gmail_readonly_scope,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{config.gmail_oauth_authorization_url}?{urlencode(params)}"


def exchange_authorization_code(
    *,
    authorization_code: str,
    code_verifier: str,
    redirect_uri: str,
    settings: Settings | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    config = settings or get_settings()
    transport_client = client or httpx.Client(timeout=config.gmail_request_timeout_seconds)
    response = transport_client.post(
        config.gmail_oauth_token_url,
        data={
            "client_id": config.gmail_oauth_client_id,
            "client_secret": config.gmail_oauth_client_secret,
            "code": authorization_code,
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if response.status_code >= 400:
        raise GmailConnectorError(f"Google OAuth token exchange failed with HTTP {response.status_code}")
    payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise GmailConnectorError("Google OAuth token exchange response is invalid")
    return payload


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _oauth_credential(db: Session, tenant_id: str, connection_id: str) -> IntegrationCredential:
    item = db.scalar(
        select(IntegrationCredential).where(
            IntegrationCredential.tenant_id == tenant_id,
            IntegrationCredential.connection_id == connection_id,
            IntegrationCredential.secret_kind == "oauth_token",
            IntegrationCredential.status == "active",
        ).order_by(IntegrationCredential.updated_at.desc())
    )
    if item is None:
        raise GmailConnectorError("Gmail OAuth token credential is not configured")
    return item


def ensure_access_token(
    db: Session,
    *,
    tenant_id: str,
    connection_id: str,
    transport: GmailTransport,
    settings: Settings | None = None,
) -> tuple[str, bool]:
    config = settings or get_settings()
    credential = _oauth_credential(db, tenant_id, connection_id)
    payload = decrypt_secret(credential.encrypted_payload)
    access_token = str(payload.get("access_token") or "")
    refresh_token = str(payload.get("refresh_token") or "")
    expires_at = _aware(credential.expires_at)
    now = datetime.now(UTC)
    needs_refresh = not access_token or expires_at is None or expires_at <= now + timedelta(seconds=config.gmail_token_refresh_skew_seconds)
    rotated = False
    if needs_refresh:
        if not refresh_token:
            raise GmailConnectorError("Gmail refresh token is missing; reconnect the mailbox")
        refreshed = transport.refresh_token(
            refresh_token=refresh_token,
            client_id=config.gmail_oauth_client_id,
            client_secret=config.gmail_oauth_client_secret,
        )
        access_token = str(refreshed["access_token"])
        expires_in = max(60, int(refreshed.get("expires_in") or 3600))
        payload["access_token"] = access_token
        payload["refresh_token"] = str(refreshed.get("refresh_token") or refresh_token)
        payload["token_type"] = str(refreshed.get("token_type") or payload.get("token_type") or "Bearer")
        payload["scope"] = str(refreshed.get("scope") or payload.get("scope") or config.gmail_readonly_scope)
        encrypted, fingerprint = encrypt_secret(payload)
        credential.encrypted_payload = encrypted
        credential.secret_fingerprint = fingerprint
        credential.expires_at = now + timedelta(seconds=expires_in)
        credential.rotated_at = now
        credential.rotation_count += 1
        credential.key_version = f"v{credential.rotation_count + 1}"
        metadata = dict(credential.credential_metadata or {})
        metadata.update({"provider": "gmail", "last_rotation_reason": "access_token_expired", "outbound_enabled": False})
        credential.credential_metadata = metadata
        rotated = True
    credential.last_used_at = now
    db.flush()
    return access_token, rotated


def _decode_body(data: str | None) -> str:
    if not data:
        return ""
    padded = data + "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode()).decode("utf-8", errors="replace")
    except (ValueError, UnicodeDecodeError):
        return ""


def _strip_html(value: str) -> str:
    value = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    value = re.sub(r"</p>", "\n", value, flags=re.I)
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", value)).strip()


def _headers(payload: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in payload.get("headers", []) or []:
        name = str(item.get("name") or "").strip().lower()
        if name:
            result[name] = str(item.get("value") or "").strip()
    return result


def _walk_parts(part: dict[str, Any]) -> list[dict[str, Any]]:
    items = [part]
    for child in part.get("parts", []) or []:
        items.extend(_walk_parts(child))
    return items


def parse_gmail_message(message: dict[str, Any]) -> dict[str, Any]:
    message_id = str(message.get("id") or "")
    thread_id = str(message.get("threadId") or message_id)
    payload = message.get("payload") or {}
    headers = _headers(payload)
    sender_name, sender_email = parseaddr(headers.get("from", ""))
    sender_email = sender_email.lower().strip()
    sender_name = sender_name.strip() or sender_email or "Unknown sender"

    plain = ""
    rich = ""
    attachments: list[dict[str, Any]] = []
    for part in _walk_parts(payload):
        mime_type = str(part.get("mimeType") or "")
        body = part.get("body") or {}
        filename = str(part.get("filename") or "")
        if mime_type == "text/plain" and not plain:
            plain = _decode_body(body.get("data"))
        elif mime_type == "text/html" and not rich:
            rich = _strip_html(_decode_body(body.get("data")))
        attachment_id = str(body.get("attachmentId") or "")
        if attachment_id or filename:
            part_headers = _headers(part)
            content_id = part_headers.get("content-id", "").strip("<>") or None
            disposition = part_headers.get("content-disposition", "")
            attachments.append(
                {
                    "attachment_id": attachment_id or str(part.get("partId") or filename),
                    "part_id": str(part.get("partId") or ""),
                    "filename": filename,
                    "mime_type": mime_type or "application/octet-stream",
                    "size_bytes": int(body.get("size") or 0),
                    "content_id": content_id,
                    "is_inline": "inline" in disposition.lower() or bool(content_id),
                }
            )

    body_text = (plain or rich or str(message.get("snippet") or "")).strip()
    internal_date = str(message.get("internalDate") or "")
    created_at: datetime
    if internal_date.isdigit():
        created_at = datetime.fromtimestamp(int(internal_date) / 1000, tz=UTC)
    else:
        try:
            created_at = parsedate_to_datetime(headers.get("date", ""))
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=UTC)
        except (TypeError, ValueError, OverflowError):
            created_at = datetime.now(UTC)

    return {
        "event_id": message_id,
        "message_id": message_id,
        "conversation_id": thread_id,
        "customer_id": sender_email or headers.get("message-id", message_id),
        "customer_name": sender_name,
        "customer_email": sender_email or None,
        "company_name": sender_email.split("@", 1)[1] if "@" in sender_email else sender_name,
        "subject": headers.get("subject") or "Gmail conversation",
        "body": body_text or "[Message body unavailable in read-only import]",
        "priority": "P2" if "IMPORTANT" in (message.get("labelIds") or []) else "P3",
        "intent": "email_inbound",
        "sentiment": "neutral",
        "created_at": created_at,
        "provider": "gmail",
        "labels": list(message.get("labelIds") or []),
        "headers": {
            "message_id": headers.get("message-id", ""),
            "reply_to": headers.get("reply-to", ""),
            "to": headers.get("to", ""),
        },
        "attachments": attachments,
    }


def sync_gmail_connection(
    db: Session,
    *,
    tenant_id: str,
    connection_id: str,
    actor_user_id: str | None = None,
    transport: GmailTransport | None = None,
    settings: Settings | None = None,
) -> GmailSyncResult:
    config = settings or get_settings()
    connection = db.scalar(
        select(IntegrationConnection).where(
            IntegrationConnection.id == connection_id,
            IntegrationConnection.tenant_id == tenant_id,
        )
    )
    if connection is None:
        raise GmailConnectorError("Integration connection not found")
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "gmail":
        raise GmailConnectorError("Connection is not a Gmail connector")
    if connection.mode != "read_only":
        raise GmailConnectorError("Gmail connector must remain read-only")
    now = datetime.now(UTC)
    reset_at = _aware(connection.rate_limit_reset_at)
    if reset_at is not None and reset_at <= now:
        connection.rate_limit_remaining = connection.rate_limit_limit
        connection.rate_limit_reset_at = now + timedelta(hours=1)
    elif reset_at is None:
        connection.rate_limit_reset_at = now + timedelta(hours=1)
    if connection.rate_limit_remaining < 3:
        raise GmailConnectorError("Local Gmail connector request budget is exhausted")
    if not config.gmail_live_readonly_enabled:
        raise GmailConnectorError("Live Gmail read-only connector is disabled by configuration")
    if config.gmail_readonly_scope not in (connection.scopes or []):
        raise GmailConnectorError("Gmail read-only scope is not approved for this connection")

    client = transport or HttpGmailTransport(config)
    access_token, rotated = ensure_access_token(
        db,
        tenant_id=tenant_id,
        connection_id=connection.id,
        transport=client,
        settings=config,
    )
    full_sync_fallback = False
    latest_cursor: str | None = connection.sync_cursor
    if connection.sync_cursor:
        try:
            message_ids, history_cursor = client.list_history(
                access_token,
                start_history_id=connection.sync_cursor,
                max_results=config.gmail_sync_max_messages,
            )
            latest_cursor = history_cursor or connection.sync_cursor
        except GmailHistoryExpired:
            full_sync_fallback = True
            message_ids = client.list_messages(
                access_token,
                query=config.gmail_initial_query,
                max_results=config.gmail_sync_max_messages,
            )
            profile = client.profile(access_token)
            latest_cursor = str(profile.get("historyId") or connection.sync_cursor)
    else:
        message_ids = client.list_messages(
            access_token,
            query=config.gmail_initial_query,
            max_results=config.gmail_sync_max_messages,
        )
        profile = client.profile(access_token)
        latest_cursor = str(profile.get("historyId") or "") or None
        connection.external_account_id = str(profile.get("emailAddress") or connection.external_account_id or "") or None

    events: list[dict[str, Any]] = []
    failed_fetches = 0
    for message_id in message_ids:
        try:
            events.append(parse_gmail_message(client.get_message(access_token, message_id)))
        except GmailConnectorError:
            failed_fetches += 1

    run = ingest_provider_events(
        db,
        tenant_id=tenant_id,
        connection=connection,
        events=events,
        actor_user_id=actor_user_id,
        trigger_type="gmail_incremental" if connection.sync_cursor else "gmail_initial",
        sandbox=False,
        cursor_after=latest_cursor,
        provider_request_count=max(1, client.request_count),
        run_evidence={
            "provider": "gmail",
            "sync_strategy": "history_id" if not full_sync_fallback else "full_sync_fallback",
            "token_rotated": rotated,
            "failed_fetches": failed_fetches,
            "attachment_policy": "metadata_only",
            "external_actions": False,
        },
    )
    if failed_fetches:
        run.items_failed += failed_fetches
        run.status = "completed_with_errors"
        run.error_summary = f"{failed_fetches} Gmail message(s) could not be fetched"
    connection.connection_metadata = {
        **dict(connection.connection_metadata or {}),
        "provider": "gmail",
        "sync_strategy": "history_id",
        "attachment_policy": "metadata_only",
        "outbound_enabled": False,
        "last_token_rotation": datetime.now(UTC).isoformat() if rotated else (connection.connection_metadata or {}).get("last_token_rotation"),
    }
    db.commit()
    return GmailSyncResult(
        sync_run_id=run.id,
        imported=run.items_imported,
        skipped=run.items_skipped,
        failed=run.items_failed,
        attachments=run.attachment_count,
        cursor=run.cursor_after,
        request_count=run.provider_request_count,
        token_rotated=rotated,
        full_sync_fallback=full_sync_fallback,
    )
