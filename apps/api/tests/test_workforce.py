from __future__ import annotations


def create_department(client, auth_headers, key="test-revenue", name="Test Sales & Revenue"):
    response = client.post(
        "/api/v1/workspaces/ak-world/workforce/departments",
        headers=auth_headers,
        json={
            "department_key": key,
            "name": name,
            "goal": "Operate governed revenue work",
            "focus": "Qualified opportunity handoff",
            "performance": 91,
            "monthly_budget_cents": 85000,
            "max_autonomy_level": 3,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_human(client, auth_headers, department_id, key="sales-executive"):
    response = client.post(
        "/api/v1/workspaces/ak-world/workforce/humans",
        headers=auth_headers,
        json={
            "employee_key": key,
            "display_name": "Sales Executive",
            "role_title": "Human Sales & Appointment Setter",
            "department_id": department_id,
            "status": "on_shift",
            "workload_percent": 68,
            "current_work": "International prospect follow-ups",
            "skills": ["Calling", "Negotiation", "CRM"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_agent(client, auth_headers, department_id):
    response = client.post(
        "/api/v1/workspaces/ak-world/agents",
        headers=auth_headers,
        json={
            "agent_key": "lead-researcher",
            "display_name": "Rayyan",
            "role_title": "Lead Researcher",
            "department": "Revenue",
            "department_id": department_id,
            "status": "working",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_department_human_and_organization_persistence(client, auth_headers):
    department = create_department(client, auth_headers)
    human = create_human(client, auth_headers, department["id"])
    agent = create_agent(client, auth_headers, department["id"])

    departments = client.get(
        "/api/v1/workspaces/ak-world/workforce/departments", headers=auth_headers
    )
    assert departments.status_code == 200
    item = next(entry for entry in departments.json() if entry["id"] == department["id"])
    assert item["human_count"] == 1
    assert item["ai_count"] == 1
    assert item["performance"] == 91

    organization = client.get(
        "/api/v1/workspaces/ak-world/workforce/organization", headers=auth_headers
    )
    assert organization.status_code == 200
    node_ids = {node["id"] for node in organization.json()["nodes"]}
    assert {department["id"], human["id"], agent["id"]}.issubset(node_ids)
    relations = organization.json()["relations"]
    assert any(item["parent_id"] == department["id"] and item["child_id"] == human["id"] for item in relations)
    assert any(item["parent_id"] == department["id"] and item["child_id"] == agent["id"] for item in relations)


def test_handoff_lifecycle_and_audit(client, auth_headers):
    department = create_department(client, auth_headers)
    human = create_human(client, auth_headers, department["id"])
    agent = create_agent(client, auth_headers, department["id"])
    task = client.post(
        "/api/v1/workspaces/ak-world/tasks",
        headers=auth_headers,
        json={"title": "Validate high-value opportunity", "status": "review"},
    ).json()

    created = client.post(
        "/api/v1/workspaces/ak-world/workforce/handoffs",
        headers=auth_headers,
        json={
            "department_id": department["id"],
            "task_id": task["id"],
            "from_type": "agent",
            "from_id": agent["id"],
            "to_type": "human",
            "to_id": human["id"],
            "priority": "P1",
            "title": "Join discovery call",
            "reason": "Human negotiation authority required",
            "summary": "Qualified prospect is ready for human discussion.",
            "required_action": "Review the brief and join the call.",
        },
    )
    assert created.status_code == 201, created.text
    handoff = created.json()
    assert handoff["status"] == "pending"
    assert handoff["from_name"] == "Rayyan"
    assert handoff["to_name"] == "Sales Executive"

    for action, expected in [("accept", "accepted"), ("start", "in_progress"), ("complete", "completed")]:
        response = client.post(
            f"/api/v1/workspaces/ak-world/workforce/handoffs/{handoff['id']}/action",
            headers=auth_headers,
            json={"action": action, "note": f"test {action}"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == expected

    invalid = client.post(
        f"/api/v1/workspaces/ak-world/workforce/handoffs/{handoff['id']}/action",
        headers=auth_headers,
        json={"action": "accept"},
    )
    assert invalid.status_code == 409

    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    actions = {item["action"] for item in audit.json()}
    assert {"handoff.created", "handoff.accept", "handoff.start", "handoff.complete"}.issubset(actions)


def test_human_department_change_updates_automatic_relation(client, auth_headers):
    revenue = create_department(client, auth_headers, "test-revenue", "Test Sales & Revenue")
    delivery = create_department(client, auth_headers, "test-delivery", "Test Web & Software Delivery")
    human = create_human(client, auth_headers, revenue["id"], "web-operations")

    moved = client.patch(
        f"/api/v1/workspaces/ak-world/workforce/humans/{human['id']}",
        headers=auth_headers,
        json={"department_id": delivery["id"], "status": "busy"},
    )
    assert moved.status_code == 200
    assert moved.json()["department_name"] == "Test Web & Software Delivery"

    organization = client.get(
        "/api/v1/workspaces/ak-world/workforce/organization", headers=auth_headers
    ).json()
    automatic = [
        relation
        for relation in organization["relations"]
        if relation["child_type"] == "human" and relation["child_id"] == human["id"]
    ]
    assert len(automatic) == 1
    assert automatic[0]["parent_id"] == delivery["id"]


def test_cross_tenant_workforce_references_are_rejected(client, auth_headers):
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.models import Department, Tenant

    with SessionLocal() as db:
        other = Tenant(tenant_number="TNT-999", slug="other", name="Other Tenant", status="active")
        db.add(other)
        db.flush()
        department = Department(
            tenant_id=other.id,
            department_key="other-dept",
            name="Other Department",
            description="",
            status="healthy",
            goal="",
            focus="",
            manager_type="unassigned",
            performance=0,
            monthly_budget_cents=0,
            max_autonomy_level=1,
            department_metadata={},
            is_active=True,
        )
        db.add(department)
        db.commit()
        foreign_id = department.id

    response = client.post(
        "/api/v1/workspaces/ak-world/workforce/humans",
        headers=auth_headers,
        json={
            "employee_key": "cross-tenant",
            "display_name": "Cross Tenant",
            "role_title": "Invalid",
            "department_id": foreign_id,
        },
    )
    assert response.status_code == 404


def test_viewer_can_read_but_not_manage_workforce(client):
    from sqlalchemy import select

    from app.core.database import SessionLocal
    from app.core.security import hash_password
    from app.models import Membership, Role, Tenant, User

    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        viewer_role = db.scalar(select(Role).where(Role.tenant_id == tenant.id, Role.code == "viewer"))
        viewer = User(
            email="workforce-viewer@example.com",
            full_name="Workforce Viewer",
            password_hash=hash_password("Strong-Viewer-Password-789!"),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(tenant_id=tenant.id, user_id=viewer.id, role_id=viewer_role.id, status="active"))
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "workforce-viewer@example.com", "password": "Strong-Viewer-Password-789!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get("/api/v1/workspaces/ak-world/workforce/departments", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/workforce/humans", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/workforce/handoffs", headers=headers).status_code == 200
    assert client.get("/api/v1/workspaces/ak-world/workforce/organization", headers=headers).status_code == 200

    denied = client.post(
        "/api/v1/workspaces/ak-world/workforce/departments",
        headers=headers,
        json={"department_key": "forbidden", "name": "Forbidden"},
    )
    assert denied.status_code == 403
