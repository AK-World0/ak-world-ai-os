from __future__ import annotations

from datetime import UTC, datetime, timedelta


def create_customer(client, headers, *, key="acme-customer", name="Acme Customer", email="support@acme.example"):
    response = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/customers",
        headers=headers,
        json={
            "customer_key": key,
            "display_name": name,
            "company_name": name,
            "primary_contact_name": "Jane Doe",
            "email": email,
            "industry": "Professional Services",
            "plan_name": "Growth",
            "health_score": 86,
            "preferred_channel": "email",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_channel(client, headers, *, key="email-test", channel_type="email"):
    response = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/channels",
        headers=headers,
        json={
            "channel_key": key,
            "channel_type": channel_type,
            "provider": "internal-test",
            "display_name": channel_type.title(),
            "status": "disconnected",
            "inbound_enabled": False,
            "outbound_enabled": False,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_conversation(client, headers, customer_id, channel_id, *, key="conv-acme"):
    response = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/conversations",
        headers=headers,
        json={
            "conversation_key": key,
            "customer_id": customer_id,
            "channel_id": channel_id,
            "subject": "Service question",
            "priority": "P2",
            "intent": "support",
            "sentiment": "neutral",
            "ai_handling_state": "classifying",
            "first_response_due_at": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
            "resolution_due_at": (datetime.now(UTC) + timedelta(hours=4)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_customer_experience_overview_starts_empty(client, auth_headers):
    response = client.get("/api/v1/workspaces/ak-world/customer-experience/overview", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["customers"] == 0
    assert body["open_conversations"] == 0
    assert body["open_cases"] == 0


def test_customer_identity_duplicate_control(client, auth_headers):
    first = create_customer(client, auth_headers)
    assert first["health_score"] == 86
    duplicate = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/customers",
        headers=auth_headers,
        json={
            "customer_key": "acme-copy",
            "display_name": "Acme Copy",
            "email": "SUPPORT@ACME.EXAMPLE",
        },
    )
    assert duplicate.status_code == 409


def test_channel_outbound_enable_is_blocked(client, auth_headers):
    channel = create_channel(client, auth_headers)
    response = client.patch(
        f"/api/v1/workspaces/ak-world/customer-experience/channels/{channel['id']}",
        headers=auth_headers,
        json={"outbound_enabled": True},
    )
    assert response.status_code == 409


def test_conversation_and_message_persistence_with_external_boundary(client, auth_headers):
    customer = create_customer(client, auth_headers)
    channel = create_channel(client, auth_headers)
    conversation = create_conversation(client, auth_headers, customer["id"], channel["id"])

    inbound = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/conversations/{conversation['id']}/messages",
        headers=auth_headers,
        json={
            "message_key": "msg-inbound-1",
            "direction": "inbound",
            "sender_type": "customer",
            "sender_name": "Jane Doe",
            "body_text": "The form failed this morning.",
            "status": "received",
            "intent": "technical_support",
            "sentiment": "concerned",
        },
    )
    assert inbound.status_code == 201, inbound.text
    assert inbound.json()["external_action"] is False

    blocked = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/conversations/{conversation['id']}/messages",
        headers=auth_headers,
        json={
            "message_key": "msg-outbound-illegal",
            "direction": "outbound",
            "sender_type": "human",
            "sender_name": "Owner",
            "body_text": "This must not send.",
            "status": "approved",
            "external_action": True,
        },
    )
    assert blocked.status_code == 422

    internal_draft = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/conversations/{conversation['id']}/messages",
        headers=auth_headers,
        json={
            "message_key": "msg-outbound-draft",
            "direction": "outbound",
            "sender_type": "human",
            "sender_name": "Owner",
            "body_text": "Safe internal draft only.",
            "status": "draft",
            "external_action": False,
        },
    )
    assert internal_draft.status_code == 201, internal_draft.text
    listed = client.get(
        f"/api/v1/workspaces/ak-world/customer-experience/conversations/{conversation['id']}/messages",
        headers=auth_headers,
    )
    assert listed.status_code == 200
    assert len(listed.json()) == 2


def test_support_case_sla_and_resolution(client, auth_headers):
    customer = create_customer(client, auth_headers)
    channel = create_channel(client, auth_headers)
    conversation = create_conversation(client, auth_headers, customer["id"], channel["id"])
    case = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/cases",
        headers=auth_headers,
        json={
            "case_key": "case-acme-1",
            "customer_id": customer["id"],
            "conversation_id": conversation["id"],
            "title": "Form failure",
            "description": "Intermittent failure",
            "priority": "P1",
            "severity": "critical",
            "sla_target_minutes": 120,
        },
    )
    assert case.status_code == 201, case.text
    assert case.json()["sla_state"] in {"healthy", "warning"}
    resolved = client.patch(
        f"/api/v1/workspaces/ak-world/customer-experience/cases/{case.json()['id']}",
        headers=auth_headers,
        json={"status": "resolved", "resolution_summary": "Validated fix in staging."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved_at"] is not None


def test_high_risk_reply_draft_requires_approval_center(client, auth_headers):
    customer = create_customer(client, auth_headers)
    channel = create_channel(client, auth_headers)
    conversation = create_conversation(client, auth_headers, customer["id"], channel["id"])
    draft = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/reply-drafts",
        headers=auth_headers,
        json={
            "conversation_id": conversation["id"],
            "draft_text": "We acknowledge the incident and are investigating.",
            "risk_level": "P1",
            "warnings": ["Production commitment prohibited"],
        },
    )
    assert draft.status_code == 201, draft.text
    body = draft.json()
    assert body["status"] == "held"
    assert body["approval_request_id"]

    premature = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/reply-drafts/{body['id']}/review",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert premature.status_code == 409

    approval = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{body['approval_request_id']}/decision",
        headers=auth_headers,
        json={"decision": "approved", "note": "Safe acknowledgement approved"},
    )
    assert approval.status_code == 200
    reviewed = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/reply-drafts/{body['id']}/review",
        headers=auth_headers,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "approved"


def test_escalation_lifecycle_and_history(client, auth_headers):
    customer = create_customer(client, auth_headers)
    channel = create_channel(client, auth_headers)
    conversation = create_conversation(client, auth_headers, customer["id"], channel["id"])
    escalation = client.post(
        "/api/v1/workspaces/ak-world/customer-experience/escalations",
        headers=auth_headers,
        json={
            "customer_id": customer["id"],
            "conversation_id": conversation["id"],
            "priority": "P1",
            "reason": "Human technical ownership required",
            "required_action": "Inspect logs and report verified outcome",
            "escalation_channel": "call",
        },
    )
    assert escalation.status_code == 201, escalation.text
    assert escalation.json()["external_triggered"] is False
    acknowledged = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/escalations/{escalation.json()['id']}/transition",
        headers=auth_headers,
        json={"action": "acknowledge", "note": "Owner accepted"},
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    resolved = client.post(
        f"/api/v1/workspaces/ak-world/customer-experience/escalations/{escalation.json()['id']}/transition",
        headers=auth_headers,
        json={"action": "resolve", "note": "Verified response prepared"},
    )
    assert resolved.status_code == 200
    history = client.get(
        f"/api/v1/workspaces/ak-world/customer-experience/customers/{customer['id']}/history",
        headers=auth_headers,
    )
    assert history.status_code == 200
    event_types = {item["event_type"] for item in history.json()}
    assert "escalation.created" in event_types
    assert "escalation.transition" in event_types


def test_customer_experience_audit_events_are_recorded(client, auth_headers):
    create_customer(client, auth_headers)
    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    assert audit.status_code == 200
    actions = {item["action"] for item in audit.json()}
    assert "cx.customer.created" in actions
