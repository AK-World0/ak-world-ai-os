from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import quote, urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import CalendarEventMirror, IntegrationConnection, IntegrationCredential, IntegrationProvider, IntegrationSyncRun
from app.services.integration_security import decrypt_secret, encrypt_secret


class CalendarConnectorError(RuntimeError):
    pass


class CalendarSyncTokenExpired(CalendarConnectorError):
    pass


@dataclass(frozen=True)
class CalendarSyncResult:
    sync_run_id: str
    imported: int
    skipped: int
    cursor: str


def build_google_calendar_authorization_url(*, state: str, code_challenge: str, redirect_uri: str, settings: Settings | None = None) -> str:
    config = settings or get_settings()
    params = {
        "client_id": config.gmail_oauth_client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": config.google_calendar_readonly_scope,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{config.gmail_oauth_authorization_url}?{urlencode(params)}"


def exchange_google_calendar_authorization_code(*, authorization_code: str, code_verifier: str, redirect_uri: str, settings: Settings | None = None, client: httpx.Client | None = None) -> dict[str, Any]:
    config = settings or get_settings()
    http = client or httpx.Client(timeout=config.gmail_request_timeout_seconds)
    response = http.post(config.gmail_oauth_token_url, data={
        "client_id": config.gmail_oauth_client_id,
        "client_secret": config.gmail_oauth_client_secret,
        "code": authorization_code,
        "code_verifier": code_verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})
    if response.status_code >= 400:
        raise CalendarConnectorError(f"Google OAuth token exchange failed with HTTP {response.status_code}")
    payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise CalendarConnectorError("Google OAuth token exchange response is invalid")
    return payload


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _credential(db: Session, tenant_id: str, connection_id: str) -> IntegrationCredential:
    item = db.scalar(select(IntegrationCredential).where(
        IntegrationCredential.tenant_id == tenant_id,
        IntegrationCredential.connection_id == connection_id,
        IntegrationCredential.secret_kind == "oauth_token",
        IntegrationCredential.status == "active",
    ).order_by(IntegrationCredential.updated_at.desc()))
    if item is None:
        raise CalendarConnectorError("Google Calendar OAuth token is not configured")
    return item


def _access_token(db: Session, *, tenant_id: str, connection_id: str, settings: Settings, http: httpx.Client) -> tuple[str, bool]:
    credential = _credential(db, tenant_id, connection_id)
    payload = decrypt_secret(credential.encrypted_payload)
    token = str(payload.get("access_token") or "")
    refresh = str(payload.get("refresh_token") or "")
    now = datetime.now(UTC)
    expires = _aware(credential.expires_at)
    rotated = False
    if not token or expires is None or expires <= now + timedelta(seconds=settings.gmail_token_refresh_skew_seconds):
        if not refresh:
            raise CalendarConnectorError("Google Calendar refresh token is missing; reconnect the calendar")
        response = http.post(settings.gmail_oauth_token_url, data={
            "client_id": settings.gmail_oauth_client_id,
            "client_secret": settings.gmail_oauth_client_secret,
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }, headers={"Content-Type": "application/x-www-form-urlencoded"})
        if response.status_code >= 400:
            raise CalendarConnectorError(f"Google Calendar token refresh failed with HTTP {response.status_code}")
        refreshed = response.json()
        token = str(refreshed.get("access_token") or "")
        if not token:
            raise CalendarConnectorError("Google Calendar token refresh response is invalid")
        payload.update({
            "access_token": token,
            "refresh_token": str(refreshed.get("refresh_token") or refresh),
            "token_type": str(refreshed.get("token_type") or payload.get("token_type") or "Bearer"),
            "scope": str(refreshed.get("scope") or payload.get("scope") or settings.google_calendar_readonly_scope),
        })
        encrypted, fingerprint = encrypt_secret(payload)
        credential.encrypted_payload = encrypted
        credential.secret_fingerprint = fingerprint
        credential.expires_at = now + timedelta(seconds=max(60, int(refreshed.get("expires_in") or 3600)))
        credential.rotated_at = now
        credential.rotation_count += 1
        credential.credential_metadata = {**dict(credential.credential_metadata or {}), "provider": "google_calendar", "read_only": True, "outbound_enabled": False}
        rotated = True
    credential.last_used_at = now
    db.flush()
    return token, rotated


def _get_events(http: httpx.Client, *, settings: Settings, token: str, calendar_id: str, sync_token: str | None, time_min: datetime | None) -> tuple[list[dict[str, Any]], str, int]:
    items: list[dict[str, Any]] = []
    page_token: str | None = None
    requests = 0
    for _ in range(settings.google_calendar_sync_max_pages):
        params: dict[str, Any] = {"singleEvents": "true", "showDeleted": "true", "maxResults": settings.google_calendar_sync_page_size}
        if sync_token:
            params["syncToken"] = sync_token
        elif time_min:
            params["timeMin"] = time_min.astimezone(UTC).isoformat().replace("+00:00", "Z")
            params["orderBy"] = "startTime"
        if page_token:
            params["pageToken"] = page_token
        requests += 1
        response = http.get(
            f"{settings.google_calendar_api_base_url}/calendars/{quote(calendar_id, safe='')}/events",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
        if response.status_code == 410:
            raise CalendarSyncTokenExpired("Stored Google Calendar sync token expired")
        if response.status_code == 429:
            raise CalendarConnectorError(f"Google Calendar rate limit reached; retry after {response.headers.get('Retry-After', 'unknown')}")
        if response.status_code >= 400:
            raise CalendarConnectorError(f"Google Calendar API request failed with HTTP {response.status_code}")
        payload = response.json()
        if not isinstance(payload, dict):
            raise CalendarConnectorError("Google Calendar API returned an invalid response")
        items.extend(item for item in (payload.get("items") or []) if isinstance(item, dict))
        page_token = str(payload.get("nextPageToken") or "") or None
        if not page_token:
            cursor = str(payload.get("nextSyncToken") or "")
            if not cursor:
                raise CalendarConnectorError("Google Calendar response did not include nextSyncToken")
            return items, cursor, requests
    raise CalendarConnectorError("Google Calendar sync exceeded the configured page limit")


def _event_time(value: dict[str, Any] | None) -> datetime | None:
    data = value or {}
    raw = str(data.get("dateTime") or "")
    if raw:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    raw = str(data.get("date") or "")
    if raw:
        try:
            return datetime.combine(date.fromisoformat(raw), time.min, tzinfo=UTC)
        except ValueError:
            return None
    return None


def _meeting_url(event: dict[str, Any]) -> str | None:
    if event.get("hangoutLink"):
        return str(event["hangoutLink"])
    for item in (event.get("conferenceData") or {}).get("entryPoints", []) or []:
        if item.get("entryPointType") == "video" and item.get("uri"):
            return str(item["uri"])
    return None


def _upsert_event(db: Session, *, tenant_id: str, connection: IntegrationConnection, calendar_id: str, event: dict[str, Any]) -> str:
    event_id = str(event.get("id") or "")
    if not event_id:
        return "failed"
    existing = db.scalar(select(CalendarEventMirror).where(
        CalendarEventMirror.connection_id == connection.id,
        CalendarEventMirror.external_event_id == event_id,
    ))
    if event.get("status") == "cancelled":
        if existing:
            db.delete(existing)
            return "imported"
        return "skipped"
    start_at, end_at = _event_time(event.get("start")), _event_time(event.get("end"))
    if start_at is None or end_at is None:
        return "failed"
    organizer = event.get("organizer") or {}
    attendees = [{
        "email": str(item.get("email") or ""),
        "display_name": str(item.get("displayName") or ""),
        "response": str(item.get("responseStatus") or "needsAction"),
        "organizer": bool(item.get("organizer")),
        "self": bool(item.get("self")),
    } for item in event.get("attendees", []) or [] if item.get("email")]
    provider_updated = None
    if event.get("updated"):
        try:
            provider_updated = datetime.fromisoformat(str(event["updated"]).replace("Z", "+00:00"))
        except ValueError:
            pass
    values = {
        "calendar_id": calendar_id,
        "title": str(event.get("summary") or "Untitled calendar event")[:320],
        "description": str(event.get("description") or ""),
        "location": str(event.get("location") or "")[:500],
        "start_at": start_at,
        "end_at": end_at,
        "organizer_email": str(organizer.get("email") or "").lower() or None,
        "attendees": attendees,
        "meeting_url": _meeting_url(event),
        "provider_status": str(event.get("status") or "confirmed")[:40],
        "visibility": str(event.get("visibility") or "default")[:40],
        "updated_at_provider": provider_updated,
        "event_metadata": {
            "read_only": True,
            "external_actions": False,
            "etag": event.get("etag"),
            "html_link": event.get("htmlLink"),
            "event_type": event.get("eventType", "default"),
            "recurring_event_id": event.get("recurringEventId"),
            "all_day": bool((event.get("start") or {}).get("date")),
        },
    }
    if existing is None:
        db.add(CalendarEventMirror(tenant_id=tenant_id, connection_id=connection.id, external_event_id=event_id, **values))
        return "imported"
    if not any(getattr(existing, key) != value for key, value in values.items()):
        return "skipped"
    for key, value in values.items():
        setattr(existing, key, value)
    return "imported"


def _sandbox_sync(db: Session, *, tenant_id: str, connection: IntegrationConnection) -> CalendarSyncResult:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    demo = [
        ("cal-demo-1", "AI CEO operating review", now + timedelta(hours=1), now + timedelta(hours=1, minutes=30), "owner@akworldservice.com"),
        ("cal-demo-2", "Qualified prospect discovery call", now + timedelta(hours=4), now + timedelta(hours=4, minutes=45), "sales@akworldservice.com"),
        ("cal-demo-3", "Client delivery checkpoint", now + timedelta(days=1), now + timedelta(days=1, minutes=30), "delivery@akworldservice.com"),
    ]
    imported = skipped = 0
    for event_id, title, start_at, end_at, organizer in demo:
        item = db.scalar(select(CalendarEventMirror).where(CalendarEventMirror.connection_id == connection.id, CalendarEventMirror.external_event_id == event_id))
        if item is None:
            db.add(CalendarEventMirror(tenant_id=tenant_id, connection_id=connection.id, external_event_id=event_id, calendar_id="primary", title=title, description="Read-only sandbox calendar event.", start_at=start_at, end_at=end_at, organizer_email=organizer, attendees=[{"email": organizer, "response": "accepted"}], provider_status="confirmed", event_metadata={"read_only": True, "external_actions": False}))
            imported += 1
        else:
            skipped += 1
    cursor = f"sandbox-sync-{int(now.timestamp())}"
    run = IntegrationSyncRun(tenant_id=tenant_id, connection_id=connection.id, trigger_type="manual", status="completed", cursor_before=connection.sync_cursor, cursor_after=cursor, items_read=len(demo), items_imported=imported, items_skipped=skipped, items_failed=0, provider_request_count=1, evidence={"provider": "google_calendar", "read_only": True, "sandbox": True, "external_actions": False}, started_at=now, completed_at=now)
    db.add(run)
    connection.sync_cursor, connection.last_sync_at, connection.status = cursor, now, "connected"
    db.flush()
    return CalendarSyncResult(run.id, imported, skipped, cursor)


def sync_google_calendar_connection(db: Session, *, tenant_id: str, connection_id: str, actor_user_id: str | None, settings: Settings | None = None, client: httpx.Client | None = None) -> CalendarSyncResult:
    config = settings or get_settings()
    connection = db.scalar(select(IntegrationConnection).where(IntegrationConnection.id == connection_id, IntegrationConnection.tenant_id == tenant_id))
    if connection is None:
        raise CalendarConnectorError("Google Calendar connection not found")
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "google_calendar":
        raise CalendarConnectorError("Connection is not a Google Calendar connector")
    if connection.mode != "read_only":
        raise CalendarConnectorError("Calendar connector must remain read-only")
    if connection.environment == "sandbox":
        return _sandbox_sync(db, tenant_id=tenant_id, connection=connection)
    if connection.environment != "staging" or not config.google_calendar_live_readonly_enabled:
        raise CalendarConnectorError("Live Google Calendar read-only connector is disabled by configuration")
    if config.google_calendar_readonly_scope not in (connection.scopes or []):
        raise CalendarConnectorError("Google Calendar read-only scope is not approved")

    now = datetime.now(UTC)
    reset = _aware(connection.rate_limit_reset_at)
    if reset is None or reset <= now:
        connection.rate_limit_remaining = connection.rate_limit_limit
        connection.rate_limit_reset_at = now + timedelta(hours=1)
    if connection.rate_limit_remaining < 1:
        raise CalendarConnectorError("Local Google Calendar request budget is exhausted")

    http = client or httpx.Client(timeout=config.gmail_request_timeout_seconds)
    token, rotated = _access_token(db, tenant_id=tenant_id, connection_id=connection.id, settings=config, http=http)
    calendar_id = str((connection.connection_metadata or {}).get("calendar_id") or "primary")
    cursor_before = connection.sync_cursor
    fallback = False
    try:
        events, cursor, requests = _get_events(http, settings=config, token=token, calendar_id=calendar_id, sync_token=cursor_before, time_min=None if cursor_before else now - timedelta(days=config.google_calendar_initial_lookback_days))
    except CalendarSyncTokenExpired:
        fallback = True
        for item in db.scalars(select(CalendarEventMirror).where(CalendarEventMirror.connection_id == connection.id)).all():
            db.delete(item)
        events, cursor, requests = _get_events(http, settings=config, token=token, calendar_id=calendar_id, sync_token=None, time_min=now - timedelta(days=config.google_calendar_initial_lookback_days))

    imported = skipped = failed = 0
    for event in events:
        result = _upsert_event(db, tenant_id=tenant_id, connection=connection, calendar_id=calendar_id, event=event)
        if result == "imported": imported += 1
        elif result == "skipped": skipped += 1
        else: failed += 1
    completed = datetime.now(UTC)
    total_requests = requests + (1 if rotated else 0)
    run = IntegrationSyncRun(tenant_id=tenant_id, connection_id=connection.id, trigger_type="calendar_incremental" if cursor_before and not fallback else "calendar_initial", status="completed" if not failed else "completed_with_errors", cursor_before=cursor_before, cursor_after=cursor, items_read=len(events), items_imported=imported, items_skipped=skipped, items_failed=failed, provider_request_count=max(1, total_requests), evidence={"provider": "google_calendar", "calendar_id": calendar_id, "read_only": True, "sync_strategy": "sync_token", "full_sync_fallback": fallback, "token_rotated": rotated, "external_actions": False, "calendar_writes": False}, started_at=now, completed_at=completed)
    db.add(run)
    connection.sync_cursor, connection.last_sync_at = cursor, completed
    connection.status = "connected" if not failed else "degraded"
    connection.last_error = "" if not failed else f"{failed} Calendar event(s) could not be mirrored"
    connection.rate_limit_remaining = max(0, connection.rate_limit_remaining - max(1, total_requests))
    connection.connection_metadata = {**dict(connection.connection_metadata or {}), "provider": "google_calendar", "calendar_id": calendar_id, "sync_strategy": "sync_token", "read_only": True, "outbound_enabled": False, "calendar_writes": False}
    db.flush()
    return CalendarSyncResult(run.id, imported, skipped, cursor)
