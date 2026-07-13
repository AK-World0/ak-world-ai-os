from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import IntegrationCredential
from app.services.integration_security import sign_webhook


def create_connection(client, headers, *, key="gmail-sandbox", provider="gmail", limit=1000):
    response = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=headers,
        json={
            "provider_key": provider,
            "connection_key": key,
            "display_name": key.replace("-", " ").title(),
            "environment": "sandbox",
            "mode": "read_only",
            "rate_limit_limit": limit,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_provider_catalog_and_empty_overview(client, auth_headers):
    providers = client.get("/api/v1/workspaces/ak-world/integrations/providers", headers=auth_headers)
    assert providers.status_code == 200
    keys = {item["provider_key"] for item in providers.json()}
    assert {"gmail", "whatsapp_sandbox", "google_drive", "github", "generic_webhook"}.issubset(keys)
    overview = client.get("/api/v1/workspaces/ak-world/integrations/overview", headers=auth_headers)
    assert overview.status_code == 200
    assert overview.json()["connections"] == 0
    assert overview.json()["outbound_enabled"] is False
    assert overview.json()["sandbox_only"] is True


def test_connection_is_forced_read_only_sandbox(client, auth_headers):
    connection = create_connection(client, auth_headers)
    assert connection["mode"] == "read_only"
    assert connection["environment"] == "sandbox"
    duplicate = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=auth_headers,
        json={"provider_key": "gmail", "connection_key": "gmail-sandbox", "display_name": "Duplicate"},
    )
    assert duplicate.status_code == 409


def test_credentials_are_encrypted_and_never_returned(client, auth_headers):
    connection = create_connection(client, auth_headers)
    raw_secret = "sandbox-secret-value-123"
    response = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/credentials",
        headers=auth_headers,
        json={
            "credential_key": "gmail-api-key",
            "secret_kind": "api_key",
            "secret_payload": {"api_key": raw_secret},
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert "encrypted_payload" not in body
    assert "secret_payload" not in body
    assert len(body["secret_fingerprint"]) == 64
    with SessionLocal() as db:
        item = db.scalar(select(IntegrationCredential).where(IntegrationCredential.id == body["id"]))
        assert item is not None
        assert raw_secret not in item.encrypted_payload
        assert raw_secret not in json.dumps(item.credential_metadata)


def test_oauth_pkce_is_one_time_and_sandbox_only(client, auth_headers):
    connection = create_connection(client, auth_headers)
    started = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/start",
        headers=auth_headers,
        json={"redirect_uri": "http://localhost:3000/integrations/callback"},
    )
    assert started.status_code == 201, started.text
    data = started.json()
    mismatch = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/callback",
        headers=auth_headers,
        json={"state": data["state"], "code_verifier": "wrong-verifier-that-is-long-enough", "authorization_code": "sandbox-code"},
    )
    assert mismatch.status_code == 400
    completed = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/callback",
        headers=auth_headers,
        json={"state": data["state"], "code_verifier": data["code_verifier"], "authorization_code": "sandbox-code"},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "connected"
    assert completed.json()["metadata"]["token_exchange"] == "sandbox-only"
    replay = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/oauth/callback",
        headers=auth_headers,
        json={"state": data["state"], "code_verifier": data["code_verifier"], "authorization_code": "sandbox-code"},
    )
    assert replay.status_code == 409


def test_read_only_sandbox_ingestion_feeds_unified_inbox_and_deduplicates(client, auth_headers):
    connection = create_connection(client, auth_headers)
    payload = {
        "events": [
            {
                "event_id": "evt-1",
                "message_id": "msg-1",
                "conversation_id": "thread-1",
                "customer_id": "cust-1",
                "customer_name": "Acme Contact",
                "customer_email": "contact@acme.example",
                "company_name": "Acme Ltd",
                "subject": "Sandbox inquiry",
                "body": "Please share the next steps for the website project.",
                "intent": "sales",
                "sentiment": "positive",
            }
        ]
    }
    first = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/sandbox-ingest",
        headers=auth_headers,
        json=payload,
    )
    assert first.status_code == 201, first.text
    assert first.json()["items_imported"] == 1
    assert first.json()["evidence"]["external_actions"] is False
    second = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/sandbox-ingest",
        headers=auth_headers,
        json=payload,
    )
    assert second.status_code == 201, second.text
    assert second.json()["items_skipped"] == 1
    conversations = client.get("/api/v1/workspaces/ak-world/customer-experience/conversations", headers=auth_headers)
    assert conversations.status_code == 200
    assert len(conversations.json()) == 1
    messages = client.get(
        f"/api/v1/workspaces/ak-world/customer-experience/conversations/{conversations.json()[0]['id']}/messages",
        headers=auth_headers,
    )
    assert messages.status_code == 200
    assert messages.json()[0]["external_action"] is False


def test_rate_limit_blocks_ingestion(client, auth_headers):
    connection = create_connection(client, auth_headers, key="limited", limit=1)
    events = []
    for index in range(2):
        events.append({
            "event_id": f"evt-{index}", "message_id": f"msg-{index}", "conversation_id": f"thread-{index}",
            "customer_id": f"cust-{index}", "customer_name": "Test", "body": "Inbound sandbox message",
        })
    response = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/sandbox-ingest",
        headers=auth_headers,
        json={"events": events},
    )
    assert response.status_code == 409


def test_signed_webhook_verification_and_replay_deduplication(client, auth_headers):
    connection = create_connection(client, auth_headers, key="webhook-sandbox", provider="generic_webhook")
    secret = "webhook-test-secret-456"
    credential = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/credentials",
        headers=auth_headers,
        json={"credential_key": "webhook-signing", "secret_kind": "webhook_secret", "secret_payload": {"secret": secret}},
    )
    assert credential.status_code == 201
    endpoint = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/webhooks",
        headers=auth_headers,
        json={"endpoint_key": "inbound-events", "credential_id": credential.json()["id"]},
    )
    assert endpoint.status_code == 201, endpoint.text
    raw = json.dumps({"type": "message.created", "safe": True}, separators=(",", ":")).encode()
    timestamp = int(datetime.now(UTC).timestamp())
    signature = sign_webhook(secret, timestamp, raw)
    headers = {"X-AK-Event-ID": "external-event-1", "X-AK-Timestamp": str(timestamp), "X-AK-Signature": signature, "Content-Type": "application/json"}
    accepted = client.post(f"/api/v1/integrations/webhooks/{endpoint.json()['id']}", headers=headers, content=raw)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["duplicate"] is False
    duplicate = client.post(f"/api/v1/integrations/webhooks/{endpoint.json()['id']}", headers=headers, content=raw)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    bad = client.post(f"/api/v1/integrations/webhooks/{endpoint.json()['id']}", headers={**headers, "X-AK-Event-ID": "external-event-2", "X-AK-Signature": "0" * 64}, content=raw)
    assert bad.status_code == 401


def test_health_and_sync_history_are_tenant_scoped(client, auth_headers):
    connection = create_connection(client, auth_headers)
    check = client.post(f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/health-check", headers=auth_headers)
    assert check.status_code == 201
    assert check.json()["details"]["network_call"] is False
    history = client.get("/api/v1/workspaces/ak-world/integrations/health-checks", headers=auth_headers)
    assert history.status_code == 200
    assert len(history.json()) == 1
