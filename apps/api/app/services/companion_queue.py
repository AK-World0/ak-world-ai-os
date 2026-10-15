"""Dedicated queue for newer companion handlers; never consumed by legacy default workers."""
from datetime import UTC, datetime
from sqlalchemy import select
from app.models import JobRun

COMPANION_QUEUE = "executive-companion-v1"


def run_companion_cycle(db, worker_key):
    # No schedule materialization, Astra cleanup, global notification processing or default jobs.
    # Existing job claim/authorization/retry machinery remains the execution authority.
    from app.services.job_runtime import append_job_event, execute_job_once, upsert_worker_heartbeat
    now = datetime.now(UTC)
    due = db.scalars(select(JobRun).where(JobRun.queue_name == COMPANION_QUEUE,
        JobRun.status == "scheduled", JobRun.next_run_at <= now).limit(50).with_for_update(skip_locked=True)).all()
    for job in due:
        job.status = "queued"
        job.last_enqueued_at = None
        append_job_event(db, job, event_type="queued", message="Companion reminder/retry is due.")
    if due:
        db.commit()
    upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=COMPANION_QUEUE, status="idle",
        metadata={"companion_runtime": 1, "isolated_queue": True})
    job = db.scalar(select(JobRun).where(JobRun.queue_name == COMPANION_QUEUE,
        JobRun.status == "queued", (JobRun.next_run_at.is_(None) | (JobRun.next_run_at <= now)))
        .order_by(JobRun.created_at).limit(1))
    if job is None:
        return None
    meta = job.run_metadata or {}
    allowed = ((job.handler_key == "companion.reminder" and meta.get("source") == "executive-companion") or
        (job.handler_key == "internal.agent_operational_review" and bool(meta.get("companion_plan_id"))))
    if not allowed:
        job.status = "failed"
        job.error_message = "Reserved companion queue rejected an unrelated handler."
        job.completed_at = now
        db.commit()
        return job
    upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=COMPANION_QUEUE,
        status="running", current_job_id=job.id, metadata={"companion_runtime": 1, "isolated_queue": True})
    result = execute_job_once(db, job.id, worker_key)
    upsert_worker_heartbeat(db, worker_key=worker_key, queue_name=COMPANION_QUEUE,
        status="idle", current_job_id=None, metadata={"companion_runtime": 1, "isolated_queue": True})
    return result
