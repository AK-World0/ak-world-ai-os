def test_login_returns_tenant_001(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    assert payload["user"]["email"] == "owner@example.com"
    assert payload["workspaces"][0]["tenant_number"] == "TNT-001"
    assert payload["workspaces"][0]["slug"] == "ak-world"
    assert payload["workspaces"][0]["role"] == "owner"
    assert "workspace.view" in payload["workspaces"][0]["permissions"]


def test_wrong_password_is_rejected(client):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "wrong"},
    )
    assert response.status_code == 401


def test_me_and_workspace_context(client, auth_headers):
    me = client.get("/api/v1/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["user"]["full_name"] == "AK World Owner"

    context = client.get("/api/v1/workspaces/ak-world/context", headers=auth_headers)
    assert context.status_code == 200
    assert context.json()["tenant_number"] == "TNT-001"
    assert context.json()["role"] == "owner"


def test_unknown_workspace_does_not_leak_existence(client, auth_headers):
    response = client.get("/api/v1/workspaces/not-a-workspace/context", headers=auth_headers)
    assert response.status_code == 404

def test_existing_other_tenant_is_hidden_without_membership(client, auth_headers):
    from app.core.database import SessionLocal
    from app.models import Tenant

    with SessionLocal() as db:
        db.add(Tenant(tenant_number="TNT-002", slug="other-company", name="Other Company", status="active"))
        db.commit()

    response = client.get("/api/v1/workspaces/other-company/context", headers=auth_headers)
    assert response.status_code == 404
