from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import CalendarEventMirror, IntegrationConnection, IntegrationProvider, IntegrationSyncRun

@dataclass(frozen=True)
class CalendarSyncResult:
    sync_run_id: str
    imported: int
    skipped: int
    cursor: str

def sync_google_calendar_connection(db: Session, *, tenant_id: str, connection_id: str, actor_user_id: str | None) -> CalendarSyncResult:
    connection = db.scalar(select(IntegrationConnection).where(IntegrationConnection.id == connection_id, IntegrationConnection.tenant_id == tenant_id))
    if connection is None:
        raise ValueError("Google Calendar connection not found")
    provider = db.get(IntegrationProvider, connection.provider_id)
    if provider is None or provider.provider_key != "google_calendar":
        raise ValueError("Connection is not a Google Calendar connector")
    if connection.mode != "read_only":
        raise ValueError("Calendar connector must remain read-only")
    if connection.environment != "sandbox":
        raise ValueError("Live Google Calendar sync is configuration-gated and not enabled in this sprint")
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
            item = CalendarEventMirror(tenant_id=tenant_id, connection_id=connection.id, external_event_id=event_id, calendar_id="primary", title=title, description="Read-only sandbox calendar event.", start_at=start_at, end_at=end_at, organizer_email=organizer, attendees=[{"email": organizer, "response": "accepted"}], provider_status="confirmed", event_metadata={"read_only": True, "external_actions": False})
            db.add(item); imported += 1
        else:
            skipped += 1
    cursor = f"sandbox-sync-{int(now.timestamp())}"
    run = IntegrationSyncRun(tenant_id=tenant_id, connection_id=connection.id, trigger_type="manual", status="completed", cursor_before=connection.sync_cursor, cursor_after=cursor, items_read=len(demo), items_imported=imported, items_skipped=skipped, items_failed=0, provider_request_count=1, evidence={"provider": "google_calendar", "read_only": True, "sandbox": True, "external_actions": False}, started_at=now, completed_at=now)
    db.add(run)
    connection.sync_cursor = cursor; connection.last_sync_at = now; connection.status = "connected"
    db.flush()
    return CalendarSyncResult(sync_run_id=run.id, imported=imported, skipped=skipped, cursor=cursor)
