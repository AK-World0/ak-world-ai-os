from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
import fakeredis

from app.core.database import SessionLocal
from app.models import JobRun, JobSchedule, Tenant
from app.services.queue_broker import RedisQueueBroker
from app.services.job_runtime import (
    execute_job_once,
    materialize_due_schedules,
    promote_due_jobs,
    upsert_worker_heartbeat,
)


def test_job_idempotency_is_tenant_scoped(client, auth_headers):
    payload = {
        "job_key": "test.idempotent",
        "handler_key": "internal.system_snapshot",
        "name": "Idempotent snapshot",
        "idempotency_key": "idem-001",
    }
    first = client.post("/api/v1/workspaces/ak-world/jobs", headers=auth_headers, json=payload)
    assert first.status_code == 201

    duplicate = client.post("/api/v1/workspaces/ak-world/jobs", headers=auth_headers, json=payload)
    assert duplicate.status_code == 409


def test_approval_gated_job_releases_only_after_human_decision(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/jobs",
        headers=auth_headers,
        json={
            "job_key": "test.approval-gate",
            "handler_key": "internal.system_snapshot",
            "name": "Approval-gated snapshot",
            "requires_approval": True,
        },
    )
    assert created.status_code == 201
    job = created.json()
    assert job["status"] == "waiting_approval"
    assert job["approval_request_id"]

    decision = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{job['approval_request_id']}/decision",
        headers=auth_headers,
        json={"decision": "approved", "note": "Safe internal validation approved."},
    )
    assert decision.status_code == 200

    jobs = client.get("/api/v1/workspaces/ak-world/jobs", headers=auth_headers).json()
    released = next(item for item in jobs if item["id"] == job["id"])
    assert released["status"] == "queued"


def test_safe_worker_handler_completes_with_evidence(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/jobs",
        headers=auth_headers,
        json={
            "job_key": "test.worker-snapshot",
            "handler_key": "internal.system_snapshot",
            "name": "Worker snapshot",
        },
    )
    job_id = created.json()["id"]

    with SessionLocal() as db:
        completed = execute_job_once(db, job_id, "test-worker")
        assert completed.status == "completed"
        assert completed.progress == 100
        assert completed.result["snapshot"]["departments"] >= 0

    events = client.get(
        f"/api/v1/workspaces/ak-world/jobs/{job_id}/events", headers=auth_headers
    )
    assert events.status_code == 200
    assert [item["event_type"] for item in events.json()][-1] == "completed"
    assert events.json()[-1]["evidence"]["external_execution"] is False


def test_controlled_failure_retries_then_completes(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/jobs",
        headers=auth_headers,
        json={
            "job_key": "test.retry",
            "handler_key": "internal.safe_fail_once",
            "name": "Controlled retry validation",
            "max_attempts": 2,
            "metadata": {"fail_until_attempt": 1},
        },
    )
    job_id = created.json()["id"]

    with SessionLocal() as db:
        first = execute_job_once(db, job_id, "test-worker")
        assert first.status == "scheduled"
        assert first.attempt == 2
        first.next_run_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
        assert promote_due_jobs(db) == 1
        second = execute_job_once(db, job_id, "test-worker")
        assert second.status == "completed"
        assert second.result["retry_verified"] is True


def test_interval_schedule_materializes_each_occurrence_once():
    now = datetime.now(UTC)
    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        schedule = JobSchedule(
            tenant_id=tenant.id,
            schedule_key="test-interval",
            name="Interval snapshot",
            handler_key="internal.system_snapshot",
            queue_name="default",
            interval_seconds=900,
            enabled=True,
            next_run_at=now - timedelta(seconds=1),
            max_attempts=3,
            requires_approval=False,
            job_payload={"external_execution": False},
        )
        db.add(schedule)
        db.commit()
        created = materialize_due_schedules(db, now=now)
        assert len(created) == 1
        first_id = created[0].id
        assert schedule.next_run_at > now
        again = materialize_due_schedules(db, now=now)
        assert again == []
        assert db.scalar(select(JobRun).where(JobRun.id == first_id)) is not None


def test_worker_heartbeat_is_visible_in_runtime_api(client, auth_headers):
    with SessionLocal() as db:
        upsert_worker_heartbeat(
            db,
            worker_key="test-worker-heartbeat",
            queue_name="default",
            status="idle",
            metadata={"test": True},
        )

    runtime = client.get("/api/v1/workspaces/ak-world/jobs/runtime", headers=auth_headers)
    assert runtime.status_code == 200
    worker = next(item for item in runtime.json()["workers"] if item["worker_key"] == "test-worker-heartbeat")
    assert worker["status"] == "idle"
    assert worker["is_stale"] is False


def test_redis_queue_broker_round_trip_without_external_side_effects():
    broker = RedisQueueBroker("redis://localhost:6379/15", "test-akos")
    broker.client = fakeredis.FakeRedis(decode_responses=True)
    assert broker.ping() is True
    broker.enqueue("job-123", "default")
    assert broker.dequeue("default", timeout=1) == "job-123"
