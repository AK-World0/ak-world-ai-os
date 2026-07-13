from __future__ import annotations


def create_gmail_sandbox(client, headers):
    response = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=headers,
        json={
            "provider_key": "gmail",
            "connection_key": "gmail-route-test",
            "display_name": "Gmail Route Test",
            "environment": "sandbox",
            "mode": "read_only",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_gmail_status_is_read_only_and_reports_missing_oauth(client, auth_headers):
    connection = create_gmail_sandbox(client, auth_headers)
    response = client.get(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/gmail/status",
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "gmail"
    assert body["connection_mode"] == "read_only"
    assert body["oauth_token_configured"] is False
    assert body["outbound_enabled"] is False


def test_live_gmail_sync_is_blocked_by_default_configuration(client, auth_headers):
    connection = create_gmail_sandbox(client, auth_headers)
    response = client.post(
        f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/gmail/sync",
        headers=auth_headers,
        json={"trigger_type": "manual", "idempotency_key": "route-safe-default"},
    )
    assert response.status_code == 409
    assert "not enabled" in response.json()["detail"].lower()


def test_staging_connection_cannot_be_created_when_live_connector_disabled(client, auth_headers):
    response = client.post(
        "/api/v1/workspaces/ak-world/integrations/connections",
        headers=auth_headers,
        json={
            "provider_key": "gmail",
            "connection_key": "gmail-staging-blocked",
            "display_name": "Blocked Staging Gmail",
            "environment": "staging",
            "mode": "read_only",
        },
    )
    assert response.status_code == 409
