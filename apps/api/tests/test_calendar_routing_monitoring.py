from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from app.core.config import Settings
from app.core.database import SessionLocal
from app.models import IntegrationCredential, JobRun
from app.services.integration_security import decrypt_secret
from app.services.job_runtime import execute_job_once


def create_calendar_connection(client, headers):
    response = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=headers,
        json={
            "provider_key": "google_calendar",
            "connection_key": "calendar-sandbox",
            "display_name": "Calendar Sandbox",
            "environment": "sandbox",
            "mode": "read_only",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def live_calendar_settings() -> Settings:
    return Settings(
        app_env="test",
        google_calendar_live_readonly_enabled=True,
        gmail_oauth_client_id="calendar-client-id",
        gmail_oauth_client_secret="calendar-client-secret",
        gmail_oauth_redirect_uris=["http://localhost:3000/integrations/callback"],
        integration_secret_key="test-integration-secret-that-is-long-enough",
        jwt_secret="test-secret-that-is-long-enough-for-local-tests-only",
    )


def test_calendar_live_oauth_uses_only_calendar_readonly_scope(client, auth_headers, monkeypatch):
    settings = live_calendar_settings()
    monkeypatch.setattr("app.api.routes.integrations.get_settings", lambda: settings)
    monkeypatch.setattr(
        "app.api.routes.integrations.exchange_google_calendar_authorization_code",
        lambda **_: {
            "access_token": "calendar-access-token",
            "refresh_token": "calendar-refresh-token",
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": settings.google_calendar_readonly_scope,
        },
    )

    created = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=auth_headers,
        json={
            "provider_key": "google_calendar",
            "connection_key": "calendar-live-readonly",
            "display_name": "Calendar Live Read-only",
            "environment": "staging",
            "mode": "read_only",
            "scopes": ["https://www.googleapis.com/auth/calendar"],
        },
    )
    assert created.status_code == 201, created.text
    connection = created.json()
    assert connection["scopes"] == [settings.google_calendar_readonly_scope]

    started = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/start",
        headers=auth_headers,
        json={
            "redirect_uri": "http://localhost:3000/integrations/callback",
            "scopes": ["https://www.googleapis.com/auth/calendar"],
        },
    )
    assert started.status_code == 201, started.text
    data = started.json()
    query = parse_qs(urlparse(data["authorization_url"]).query)
    assert query["scope"] == [settings.google_calendar_readonly_scope]
    assert data["sandbox_only"] is False
    assert data["live_readonly_available"] is True

    completed = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/callback",
        headers=auth_headers,
        json={
            "state": data["state"],
            "code_verifier": data["code_verifier"],
            "authorization_code": "calendar-authorization-code",
        },
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "connected"
    assert completed.json()["metadata"]["calendar_writes"] is False

    with SessionLocal() as db:
        credential = db.scalar(select(IntegrationCredential).where(
            IntegrationCredential.connection_id == connection["id"],
            IntegrationCredential.secret_kind == "oauth_token",
        ))
        assert credential is not None
        assert credential.credential_metadata["provider"] == "google_calendar"
        assert credential.credential_metadata["calendar_writes"] is False
        payload = decrypt_secret(credential.encrypted_payload)
        assert payload["scope"] == settings.google_calendar_readonly_scope
        assert payload["refresh_token"] == "calendar-refresh-token"


def test_calendar_readonly_sync_and_monitoring(client, auth_headers):
    connection = create_calendar_connection(client, auth_headers)
    queued = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/calendar/sync",
        headers=auth_headers,
        json={"trigger_type": "manual", "idempotency_key": "calendar-test-1"},
    )
    assert queued.status_code == 201, queued.text
    with SessionLocal() as db:
        job = db.get(JobRun, queued.json()["job_id"])
        assert job is not None
        execute_job_once(db, job.id, "test-worker")
    events = client.get("/api/v1/workspaces/ak-world/integrations/calendar/events", headers=auth_headers)
    assert events.status_code == 200 and len(events.json()) == 3
    assert all(item["metadata"]["external_actions"] is False for item in events.json())
    monitoring = client.get("/api/v1/workspaces/ak-world/integrations/monitoring", headers=auth_headers)
    assert monitoring.status_code == 200
    assert monitoring.json()["calendar_events_upcoming"] == 3
    assert monitoring.json()["outbound_enabled"] is False


def test_routing_rule_is_suggestion_only(client, auth_headers):
    response = client.post(
        "/api/v1/workspaces/ak-world/integrations/routing-rules",
        headers=auth_headers,
        json={
            "rule_key": "sales-email",
            "name": "Sales email to CRM review",
            "source_type": "email",
            "destination": "crm",
            "priority": 10,
            "conditions": {"subject_keywords": ["quote", "proposal"]},
            "action_mode": "suggest_only",
            "requires_human_review": True,
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["action_mode"] == "suggest_only"
    rules = client.get("/api/v1/workspaces/ak-world/integrations/routing-rules", headers=auth_headers)
    assert len(rules.json()) == 1
