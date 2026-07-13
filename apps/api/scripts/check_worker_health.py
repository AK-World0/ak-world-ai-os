from __future__ import annotations

import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import WorkerHeartbeat


settings = get_settings()
worker_key = __import__("os").getenv("WORKER_KEY", "").strip()
with SessionLocal() as db:
    query = select(WorkerHeartbeat).order_by(WorkerHeartbeat.last_seen_at.desc())
    if worker_key:
        query = query.where(WorkerHeartbeat.worker_key == worker_key)
    heartbeat = db.scalar(query.limit(1))
    if heartbeat is None:
        sys.exit(1)
    seen = heartbeat.last_seen_at
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=UTC)
    age = (datetime.now(UTC) - seen).total_seconds()
    if age > settings.worker_stale_seconds:
        sys.exit(1)
