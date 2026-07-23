def test_ai_employee_registry_crud_and_audit(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/agents",
        headers=auth_headers,
        json={
            "agent_key": "research-test-agent",
            "display_name": "Rayan Test",
            "role_title": "Research Agent",
            "department": "Revenue",
            "status": "working",
            "current_work": "Validating tenant-scoped registry",
            "skills": ["Research", "Evidence"],
            "success_rate": 91,
            "monthly_cost_cents": 450,
            "autonomy_level": 2,
            "permission_codes": ["workspace.view"],
            "brain_access": ["ideal-customer-profile"],
            "kpis": {"quality": 91},
        },
    )
    assert created.status_code == 201, created.text
    agent = created.json()
    assert agent["agent_key"] == "research-test-agent"
    assert agent["status"] == "working"

    duplicate = client.post(
        "/api/v1/workspaces/ak-world/agents",
        headers=auth_headers,
        json={
            "agent_key": "research-test-agent",
            "display_name": "Duplicate",
            "role_title": "Duplicate Agent",
            "department": "Revenue",
        },
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/v1/workspaces/ak-world/agents/{agent['id']}",
        headers=auth_headers,
        json={"status": "paused", "current_work": "Paused for owner review"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "paused"

    listed = client.get("/api/v1/workspaces/ak-world/agents", headers=auth_headers)
    assert listed.status_code == 200
    listed_by_key = {item["agent_key"]: item for item in listed.json()}
    assert listed_by_key["research-test-agent"]["status"] == "paused"
    assert {
        "ak-operations-manager",
        "ak-lead-research",
        "ak-sales-crm",
        "ak-email-calendar",
        "ak-daily-reporting",
    }.issubset(listed_by_key)

    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    actions = {item["action"] for item in audit.json()}
    assert "agent.created" in actions
    assert "agent.updated" in actions


def test_projects_and_tasks_are_persistent_and_scoped(client, auth_headers):
    project_response = client.post(
        "/api/v1/workspaces/ak-world/projects",
        headers=auth_headers,
        json={
            "project_key": "test-project",
            "name": "Test Project",
            "description": "Persistent project for API tests.",
            "status": "active",
            "priority": "P2",
            "progress": 25,
            "owner_type": "human",
            "owner_id": "owner-test",
            "metadata": {"department": "Delivery"},
        },
    )
    assert project_response.status_code == 201, project_response.text
    project = project_response.json()

    task_response = client.post(
        "/api/v1/workspaces/ak-world/tasks",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "title": "Implement persistent task",
            "description": "Task should be tenant scoped.",
            "status": "todo",
            "priority": "P1",
            "assignee_type": "agent",
            "assignee_id": "frontend-agent",
            "labels": ["frontend", "test"],
            "metadata": {"external_action": False},
        },
    )
    assert task_response.status_code == 201, task_response.text
    task = task_response.json()

    updated = client.patch(
        f"/api/v1/workspaces/ak-world/tasks/{task['id']}",
        headers=auth_headers,
        json={"status": "done", "progress": 83},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "done"
    assert updated.json()["progress"] == 100

    projects = client.get("/api/v1/workspaces/ak-world/projects", headers=auth_headers)
    assert projects.status_code == 200
    assert projects.json()[0]["task_count"] == 1
    assert projects.json()[0]["completed_task_count"] == 1

    tasks = client.get(
        f"/api/v1/workspaces/ak-world/tasks?project_id={project['id']}",
        headers=auth_headers,
    )
    assert tasks.status_code == 200
    assert tasks.json()[0]["title"] == "Implement persistent task"


def test_task_rejects_project_from_another_tenant(client, auth_headers):
    from app.core.database import SessionLocal
    from app.models import Project, Tenant

    with SessionLocal() as db:
        other = Tenant(tenant_number="TNT-002", slug="other-company", name="Other Company", status="active")
        db.add(other)
        db.flush()
        project = Project(
            tenant_id=other.id,
            project_key="other-project",
            name="Other Tenant Project",
            description="Must remain isolated",
            status="active",
            priority="P3",
            progress=0,
            owner_type="human",
            project_metadata={},
        )
        db.add(project)
        db.commit()
        project_id = project.id

    response = client.post(
        "/api/v1/workspaces/ak-world/tasks",
        headers=auth_headers,
        json={"project_id": project_id, "title": "Cross-tenant task"},
    )
    assert response.status_code == 404


def test_company_brain_source_lifecycle_and_audit(client, auth_headers):
    created = client.post(
        "/api/v1/workspaces/ak-world/brain/sources",
        headers=auth_headers,
        json={
            "name": "Test SOP",
            "source_type": "document",
            "domain": "SOPs & Policies",
            "status": "review_due",
            "ingestion_status": "pending",
            "access_scope": "Operations",
            "sensitivity": "restricted",
            "source_uri": "internal://test/sop",
            "external_id": "test-sop-001",
            "metadata": {"pages": 4},
        },
    )
    assert created.status_code == 201, created.text
    source = created.json()
    assert source["ingestion_status"] == "pending"

    synced = client.post(
        f"/api/v1/workspaces/ak-world/brain/sources/{source['id']}/action",
        headers=auth_headers,
        json={"action": "sync", "note": "Safe metadata sync test"},
    )
    assert synced.status_code == 200
    assert synced.json()["status"] == "healthy"
    assert synced.json()["ingestion_status"] == "ready"
    assert synced.json()["last_synced_at"] is not None

    archived = client.post(
        f"/api/v1/workspaces/ak-world/brain/sources/{source['id']}/action",
        headers=auth_headers,
        json={"action": "archive"},
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "archived"

    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    actions = {item["action"] for item in audit.json()}
    assert "brain.source_created" in actions
    assert "brain.source_sync" in actions
    assert "brain.source_archive" in actions


def test_command_center_includes_new_operational_metrics(client, auth_headers):
    client.post(
        "/api/v1/workspaces/ak-world/agents",
        headers=auth_headers,
        json={
            "agent_key": "metric-agent",
            "display_name": "Metric Agent",
            "role_title": "Metric Agent",
            "department": "Control",
            "status": "working",
        },
    )
    client.post(
        "/api/v1/workspaces/ak-world/tasks",
        headers=auth_headers,
        json={"title": "Metric open task", "status": "todo"},
    )
    client.post(
        "/api/v1/workspaces/ak-world/brain/sources",
        headers=auth_headers,
        json={"name": "Metric Source", "source_type": "document", "domain": "Test"},
    )

    response = client.get("/api/v1/workspaces/ak-world/command-center", headers=auth_headers)
    assert response.status_code == 200
    metrics = {item["key"]: item["value"] for item in response.json()["metrics"]}
    assert metrics["active_agents"] == 1
    assert metrics["open_tasks"] == 1
    assert metrics["knowledge_sources"] == 1


def test_viewer_can_read_but_not_manage_operational_domains(client):
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.core.security import hash_password
    from app.models import Membership, Role, Tenant, User

    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        viewer_role = db.scalar(select(Role).where(Role.tenant_id == tenant.id, Role.code == "viewer"))
        viewer = User(
            email="ops-viewer@example.com",
            full_name="Operations Viewer",
            password_hash=hash_password("Strong-Viewer-Password-456!"),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(tenant_id=tenant.id, user_id=viewer.id, role_id=viewer_role.id, status="active"))
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ops-viewer@example.com", "password": "Strong-Viewer-Password-456!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/api/v1/workspaces/ak-world/agents", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/projects", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/tasks", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/brain/sources", headers=headers).status_code == 200

    agent_write = client.post(
        "/api/v1/workspaces/ak-world/agents",
        headers=headers,
        json={
            "agent_key": "viewer-forbidden-agent",
            "display_name": "Forbidden",
            "role_title": "Forbidden Agent",
            "department": "Control",
        },
    )
    project_write = client.post(
        "/api/v1/workspaces/ak-world/projects",
        headers=headers,
        json={"project_key": "viewer-forbidden", "name": "Forbidden Project"},
    )
    source_write = client.post(
        "/api/v1/workspaces/ak-world/brain/sources",
        headers=headers,
        json={"name": "Forbidden Source", "source_type": "document", "domain": "Test"},
    )
    assert agent_write.status_code == 403
    assert project_write.status_code == 403
    assert source_write.status_code == 403
