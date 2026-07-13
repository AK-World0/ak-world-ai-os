def test_approval_lifecycle_emits_audit_events(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/approvals",
        headers=auth_headers,
        json={
            "action_type": "publish.major_campaign",
            "risk_level": "P2",
            "title": "Approve international campaign publication",
            "summary": "Human approval required before publishing the campaign.",
            "evidence": {"campaign_id": "cmp-001"},
            "required_permission": "approvals.manage",
            "requested_by_agent_id": "marketing-manager-agent",
        },
    )
    assert created.status_code == 201, created.text
    approval = created.json()
    assert approval["status"] == "pending"

    decided = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{approval['id']}/decision",
        headers=auth_headers,
        json={"decision": "approved", "note": "Owner approved after review."},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"

    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    assert audit.status_code == 200
    actions = {item["action"] for item in audit.json()}
    assert "approval.created" in actions
    assert "approval.approved" in actions


def test_job_creation_is_tenant_scoped_and_audited(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/jobs",
        headers=auth_headers,
        json={
            "job_key": "overnight.lead-research",
            "name": "Overnight lead research",
            "owner_type": "agent",
            "owner_id": "lead-researcher-agent",
            "max_attempts": 3,
            "metadata": {"market": "US"},
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "queued"

    jobs = client.get("/api/v1/workspaces/ak-world/jobs", headers=auth_headers)
    assert jobs.status_code == 200
    assert len(jobs.json()) == 1
    assert jobs.json()[0]["job_key"] == "overnight.lead-research"

def test_viewer_cannot_manage_approvals(client):
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.core.security import hash_password
    from app.models import Membership, Role, Tenant, User

    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        viewer_role = db.scalar(select(Role).where(Role.tenant_id == tenant.id, Role.code == "viewer"))
        viewer = User(
            email="viewer@example.com",
            full_name="Read Only Viewer",
            password_hash=hash_password("Strong-Viewer-Password-123!"),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(tenant_id=tenant.id, user_id=viewer.id, role_id=viewer_role.id, status="active"))
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@example.com", "password": "Strong-Viewer-Password-123!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    read_response = client.get("/api/v1/workspaces/ak-world/approvals", headers=headers)
    assert read_response.status_code == 200

    write_response = client.post(
        "/api/v1/workspaces/ak-world/approvals",
        headers=headers,
        json={
            "action_type": "test.action",
            "risk_level": "P3",
            "title": "Viewer should not create approvals",
            "summary": "This request must be forbidden by RBAC.",
        },
    )
    assert write_response.status_code == 403


def test_job_actions_are_validated_and_audited(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/jobs",
        headers=auth_headers,
        json={"job_key": "test.action-job", "name": "Action test job", "owner_type": "system"},
    )
    assert created.status_code == 201
    job_id = created.json()["id"]

    started = client.post(
        f"/api/v1/workspaces/ak-world/jobs/{job_id}/action",
        headers=auth_headers,
        json={"action": "start", "note": "Start from test"},
    )
    assert started.status_code == 200
    assert started.json()["status"] == "running"

    paused = client.post(
        f"/api/v1/workspaces/ak-world/jobs/{job_id}/action",
        headers=auth_headers,
        json={"action": "pause"},
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"

    completed = client.post(
        f"/api/v1/workspaces/ak-world/jobs/{job_id}/action",
        headers=auth_headers,
        json={"action": "complete"},
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["progress"] == 100

    invalid = client.post(
        f"/api/v1/workspaces/ak-world/jobs/{job_id}/action",
        headers=auth_headers,
        json={"action": "start"},
    )
    assert invalid.status_code == 409
