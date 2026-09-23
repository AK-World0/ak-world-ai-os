from __future__ import annotations

import os
import socket
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models import JobRun  # noqa: E402
from app.services.job_runtime import (  # noqa: E402
    execute_job_once,
    materialize_due_schedules,
    promote_due_jobs,
    upsert_worker_heartbeat,
)
from app.services.device_push import process_pending_push_fallbacks  # noqa: E402
from app.services.queue_broker import RedisQueueBroker  # noqa: E402
from app.services.notifications import process_due_notifications  # noqa: E402
from app.services.astra_attachments import cleanup_expired_astra_attachments  # noqa: E402


def main() -> None:
    settings = get_settings()
    queue_name = os.getenv("WORKER_QUEUE", settings.default_queue)
    worker_key = os.getenv("WORKER_KEY", f"{socket.gethostname()}-{os.getpid()}")
    broker = RedisQueueBroker(settings.redis_url, settings.queue_prefix)
    print(f"Starting controlled worker {worker_key} on queue {queue_name}")
    last_heartbeat = 0.0
    last_attachment_cleanup = 0.0
    while True:
        try:
            with SessionLocal() as db:
                materialize_due_schedules(db)
                promote_due_jobs(db)
                push_changes = process_pending_push_fallbacks(db, settings=settings)
                if push_changes:
                    db.commit()
                process_due_notifications(db)
                if time.monotonic() - last_attachment_cleanup >= 60:
                    deleted = cleanup_expired_astra_attachments(db)
                    if deleted:
                        print(f"Deleted {deleted} expired Astra attachment binaries")
                    last_attachment_cleanup = time.monotonic()
                now = datetime.now(UTC)
                queued = db.scalars(
                    select(JobRun).where(
                        JobRun.status == "queued",
                        JobRun.queue_name == queue_name,
                        (JobRun.next_run_at.is_(None) | (JobRun.next_run_at <= now)),
                        JobRun.last_enqueued_at.is_(None),
                    ).limit(50)
                ).all()
                for job in queued:
                    broker.enqueue(job.id, queue_name)
                    job.last_enqueued_at = now
                if queued:
                    db.commit()
                if time.monotonic() - last_heartbeat >= settings.worker_heartbeat_seconds:
                    upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=queue_name, status="idle", metadata={"pid": os.getpid()})
                    last_heartbeat = time.monotonic()
            job_id = broker.dequeue(queue_name, timeout=max(1, int(settings.worker_poll_seconds)))
            if not job_id:
                continue
            with SessionLocal() as db:
                upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=queue_name, status="running", current_job_id=job_id, metadata={"pid": os.getpid()})
                execute_job_once(db, job_id, worker_key)
                upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=queue_name, status="idle", current_job_id=None, metadata={"pid": os.getpid()})
        except KeyboardInterrupt:
            break
        except Exception as exc:
            print(f"Worker loop error: {exc}")
            time.sleep(2)


if __name__ == "__main__":
    main()
