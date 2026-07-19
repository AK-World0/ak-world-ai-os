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



def test_password_change_revokes_existing_sessions(client):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": "Strong-Test-Password-123!",
            "new_password": "Even-Stronger-Test-Password-456!",
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["reauthentication_required"] is True

    old_session = client.get("/api/v1/auth/me", headers=headers)
    assert old_session.status_code == 401

    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Even-Stronger-Test-Password-456!"},
    )
    assert new_login.status_code == 200


def test_revoke_all_sessions_invalidates_current_token(client):
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    revoked = client.post(
        "/api/v1/auth/revoke-sessions",
        headers=headers,
        json={"current_password": "Strong-Test-Password-123!"},
    )
    assert revoked.status_code == 200, revoked.text
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401

    fresh_login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    assert fresh_login.status_code == 200


def test_security_summary_does_not_expose_session_version(client, auth_headers):
    response = client.get("/api/v1/auth/security", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["access_token_minutes"] > 0
    assert body["all_sessions_revocable"] is True
    assert "session_version" not in body
