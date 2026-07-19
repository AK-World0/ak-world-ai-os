from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.database import SessionLocal
from app.services.job_runtime import execute_job_once, materialize_due_schedules


def test_workspace_member_management_and_starter_user_quota(client, auth_headers):
    onboard = client.post(
        "/api/v1/workspaces/onboard",
        headers=auth_headers,
        json={
            "company_name": "Starter Client",
            "slug": "starter-client",
            "owner_email": "starter-owner@example.com",
            "owner_name": "Starter Owner",
            "temporary_password": "Starter-Owner-Password-123!",
            "plan_code": "starter",
        },
    )
    assert onboard.status_code == 201, onboard.text

    first = client.post(
        "/api/v1/workspaces/starter-client/members",
        headers=auth_headers,
        json={
            "email": "member-one@example.com",
            "full_name": "Member One",
            "role_code": "member",
            "temporary_password": "Member-One-Password-123!",
        },
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/v1/workspaces/starter-client/members",
        headers=auth_headers,
        json={
            "email": "member-two@example.com",
            "full_name": "Member Two",
            "role_code": "viewer",
            "temporary_password": "Member-Two-Password-123!",
        },
    )
    assert second.status_code == 201, second.text

    over_limit = client.post(
        "/api/v1/workspaces/starter-client/members",
        headers=auth_headers,
        json={
            "email": "member-three@example.com",
            "full_name": "Member Three",
            "role_code": "member",
            "temporary_password": "Member-Three-Password-123!",
        },
    )
    assert over_limit.status_code == 429

    members = client.get("/api/v1/workspaces/starter-client/members", headers=auth_headers)
    assert members.status_code == 200
    active_plan_users = [
        item for item in members.json()
        if item["status"] == "active" and not item["is_platform_admin"]
    ]
    assert len(active_plan_users) == 3

    updated = client.patch(
        f"/api/v1/workspaces/starter-client/members/{first.json()['membership_id']}",
        headers=auth_headers,
        json={"role_code": "manager"},
    )
    assert updated.status_code == 200
    assert updated.json()["role_code"] == "manager"


def test_last_owner_cannot_be_deactivated(client, auth_headers):
    members = client.get("/api/v1/workspaces/ak-world/members", headers=auth_headers)
    assert members.status_code == 200
    owner = next(item for item in members.json() if item["role_code"] == "owner")

    response = client.patch(
        f"/api/v1/workspaces/ak-world/members/{owner['membership_id']}",
        headers=auth_headers,
        json={"status": "inactive"},
    )
    assert response.status_code == 409


def test_persistent_workflow_schedule_can_be_created_updated_and_executed(client, auth_headers):
    handlers = client.get("/api/v1/workspaces/ak-world/jobs/handlers", headers=auth_headers)
    assert handlers.status_code == 200
    keys = {item["handler_key"] for item in handlers.json()}
    assert "internal.workflow_evidence_review" in keys

    created = client.post(
        "/api/v1/workspaces/ak-world/jobs/schedules",
        headers=auth_headers,
        json={
            "schedule_key": "workflow-test-operations",
            "name": "Operations evidence workflow",
            "handler_key": "internal.workflow_evidence_review",
            "queue_name": "default",
            "interval_seconds": 3600,
            "enabled": True,
            "next_run_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
            "max_attempts": 3,
            "requires_approval": False,
            "metadata": {
                "workflow_builder": True,
                "focus": "operations",
                "external_execution": False,
            },
        },
    )
    assert created.status_code == 201, created.text
    schedule_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/workspaces/ak-world/jobs/schedules/{schedule_id}",
        headers=auth_headers,
        json={
            "name": "Updated operations evidence workflow",
            "interval_seconds": 7200,
            "metadata": {
                "workflow_builder": True,
                "focus": "executive",
                "external_execution": False,
            },
        },
    )
    assert updated.status_code == 200
    assert updated.json()["interval_seconds"] == 7200
    assert updated.json()["metadata"]["focus"] == "executive"

    with SessionLocal() as db:
        created_jobs = materialize_due_schedules(db, now=datetime.now(UTC))
        job = next(item for item in created_jobs if item.run_metadata.get("schedule_id") == schedule_id)
        completed = execute_job_once(db, job.id, "test-workflow-worker")
        assert completed.status == "completed"
        assert completed.result["focus"] == "executive"
        assert completed.result["external_execution"] is False
        assert completed.result["outbound_enabled"] is False


def test_starter_client_cannot_create_workflow_automation(client, auth_headers):
    onboard = client.post(
        "/api/v1/workspaces/onboard",
        headers=auth_headers,
        json={
            "company_name": "Workflow Restricted Client",
            "slug": "workflow-restricted",
            "owner_email": "workflow-owner@example.com",
            "owner_name": "Workflow Owner",
            "temporary_password": "Workflow-Owner-Password-123!",
            "plan_code": "starter",
        },
    )
    assert onboard.status_code == 201, onboard.text

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "workflow-owner@example.com", "password": "Workflow-Owner-Password-123!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = client.post(
        "/api/v1/workspaces/workflow-restricted/jobs/schedules",
        headers=headers,
        json={
            "schedule_key": "workflow-restricted-test",
            "name": "Restricted workflow",
            "handler_key": "internal.workflow_evidence_review",
            "queue_name": "default",
            "interval_seconds": 3600,
            "enabled": True,
            "next_run_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "max_attempts": 3,
            "requires_approval": False,
            "metadata": {"workflow_builder": True, "focus": "operations"},
        },
    )
    assert response.status_code == 403
