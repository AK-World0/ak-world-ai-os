from __future__ import annotations

from datetime import UTC, datetime, timedelta


def create_account(client, headers, *, key="acme", name="Acme Group", domain="acme.example"):
    response = client.post(
        "/api/v1/workspaces/ak-world/revenue/accounts",
        headers=headers,
        json={
            "account_key": key,
            "name": name,
            "domain": domain,
            "website": f"https://{domain}",
            "industry": "Professional Services",
            "country": "United States",
            "city": "Austin",
            "employee_band": "11-50",
            "source": "test",
            "icp_score": 88,
            "owner_type": "human",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_lead(client, headers, *, key="lead-acme", company="Acme Group", domain="acme.example", account_id=None, status="qualified"):
    response = client.post(
        "/api/v1/workspaces/ak-world/revenue/leads",
        headers=headers,
        json={
            "lead_key": key,
            "account_id": account_id,
            "company_name": company,
            "domain": domain,
            "market": "United States",
            "source": "test",
            "status": status,
            "fit_score": 88,
            "confidence": 82,
            "buying_signals": ["Hiring", "Growth"],
            "qualification_summary": "Evidence-backed fit.",
            "qualification_evidence": [{"verified": True}],
            "owner_type": "agent",
            "owner_id": "lead-agent",
            "next_action": "Human review",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_revenue_overview_starts_empty(client, auth_headers):
    response = client.get("/api/v1/workspaces/ak-world/revenue/overview", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["accounts"] == 0
    assert body["pipeline_value_cents"] == 0


def test_account_contact_and_duplicate_control(client, auth_headers):
    account = create_account(client, auth_headers)
    duplicate = client.post(
        "/api/v1/workspaces/ak-world/revenue/accounts",
        headers=auth_headers,
        json={"account_key": "acme-two", "name": "Acme Group", "domain": "www.acme.example"},
    )
    assert duplicate.status_code == 409

    contact = client.post(
        "/api/v1/workspaces/ak-world/revenue/contacts",
        headers=auth_headers,
        json={
            "contact_key": "jane-doe",
            "account_id": account["id"],
            "full_name": "Jane Doe",
            "job_title": "CEO",
            "email": "jane@acme.example",
            "verification_status": "verified",
            "is_primary": True,
        },
    )
    assert contact.status_code == 201, contact.text
    duplicate_contact = client.post(
        "/api/v1/workspaces/ak-world/revenue/contacts",
        headers=auth_headers,
        json={
            "contact_key": "jane-doe-two",
            "account_id": account["id"],
            "full_name": "Jane D.",
            "email": "JANE@ACME.EXAMPLE",
        },
    )
    assert duplicate_contact.status_code == 409


def test_signal_to_lead_conversion(client, auth_headers):
    signal = client.post(
        "/api/v1/workspaces/ak-world/revenue/signals",
        headers=auth_headers,
        json={
            "signal_key": "signal-acme-growth",
            "signal_type": "growth_signal",
            "title": "Acme expansion detected",
            "market": "United States",
            "summary": "The company is expanding into two locations.",
            "score": 91,
            "confidence": 84,
            "source_label": "Test evidence",
            "evidence": [{"source": "test", "verified": True}],
        },
    )
    assert signal.status_code == 201, signal.text
    converted = client.post(
        f"/api/v1/workspaces/ak-world/revenue/signals/{signal.json()['id']}/convert",
        headers=auth_headers,
        json={
            "company_name": "Acme Growth Co",
            "domain": "acmegrowth.example",
            "country": "United States",
            "industry": "Technology",
            "account_key": "acme-growth",
            "lead_key": "lead-acme-growth",
            "owner_id": "lead-agent",
        },
    )
    assert converted.status_code == 201, converted.text
    assert converted.json()["fit_score"] == 91
    signals = client.get("/api/v1/workspaces/ak-world/revenue/signals", headers=auth_headers).json()
    assert signals[0]["status"] == "converted"
    assert signals[0]["lead_id"] == converted.json()["id"]


def test_lead_duplicate_and_promotion_to_opportunity(client, auth_headers):
    account = create_account(client, auth_headers)
    lead = create_lead(client, auth_headers, account_id=account["id"])
    duplicate = client.post(
        "/api/v1/workspaces/ak-world/revenue/leads",
        headers=auth_headers,
        json={
            "lead_key": "lead-acme-copy",
            "company_name": "Acme Group",
            "domain": "acme.example",
            "market": "United States",
        },
    )
    assert duplicate.status_code == 409

    promoted = client.post(
        f"/api/v1/workspaces/ak-world/revenue/leads/{lead['id']}/promote",
        headers=auth_headers,
        json={
            "opportunity_key": "opp-acme-growth",
            "opportunity_name": "Acme growth implementation",
            "value_cents": 1_500_000,
            "currency": "USD",
            "probability": 40,
            "service_scope": ["Website", "SEO"],
            "owner_type": "human",
            "next_action": "Discovery call",
        },
    )
    assert promoted.status_code == 201, promoted.text
    assert promoted.json()["stage"] == "qualified"
    leads = client.get("/api/v1/workspaces/ak-world/revenue/leads", headers=auth_headers).json()
    assert leads[0]["status"] == "converted"


def test_unqualified_lead_cannot_enter_pipeline(client, auth_headers):
    lead = create_lead(
        client,
        auth_headers,
        key="lead-early",
        company="Early Lead",
        domain="early.example",
        status="researching",
    )
    response = client.post(
        f"/api/v1/workspaces/ak-world/revenue/leads/{lead['id']}/promote",
        headers=auth_headers,
        json={"opportunity_key": "opp-early", "opportunity_name": "Early opportunity"},
    )
    assert response.status_code == 409


def test_followup_meeting_activity_and_handoff_are_persistent(client, auth_headers):
    account = create_account(client, auth_headers)
    lead = create_lead(client, auth_headers, account_id=account["id"])
    opportunity = client.post(
        f"/api/v1/workspaces/ak-world/revenue/leads/{lead['id']}/promote",
        headers=auth_headers,
        json={"opportunity_key": "opp-acme", "opportunity_name": "Acme implementation", "value_cents": 500000},
    ).json()
    scheduled = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    followup = client.post(
        "/api/v1/workspaces/ak-world/revenue/followups",
        headers=auth_headers,
        json={
            "account_id": account["id"],
            "opportunity_id": opportunity["id"],
            "channel": "email",
            "purpose": "Confirm meeting availability",
            "scheduled_at": scheduled,
        },
    )
    assert followup.status_code == 201, followup.text
    completed = client.patch(
        f"/api/v1/workspaces/ak-world/revenue/followups/{followup.json()['id']}",
        headers=auth_headers,
        json={"status": "completed", "outcome": "Meeting confirmed"},
    )
    assert completed.status_code == 200
    assert completed.json()["completed_at"] is not None

    meeting = client.post(
        "/api/v1/workspaces/ak-world/revenue/meetings",
        headers=auth_headers,
        json={
            "meeting_key": "meeting-acme",
            "account_id": account["id"],
            "opportunity_id": opportunity["id"],
            "title": "Acme discovery",
            "starts_at": scheduled,
            "agenda": "Discovery",
        },
    )
    assert meeting.status_code == 201, meeting.text

    activity = client.post(
        "/api/v1/workspaces/ak-world/revenue/activities",
        headers=auth_headers,
        json={
            "account_id": account["id"],
            "opportunity_id": opportunity["id"],
            "activity_type": "note",
            "subject": "Internal note",
            "summary": "Prepared by sales team.",
        },
    )
    assert activity.status_code == 201

    handoff = client.post(
        "/api/v1/workspaces/ak-world/revenue/handoffs",
        headers=auth_headers,
        json={
            "lead_id": lead["id"],
            "opportunity_id": opportunity["id"],
            "from_type": "agent",
            "from_id": "sales-agent",
            "to_type": "human",
            "to_id": "owner",
            "priority": "P1",
            "title": "Human pricing handoff",
            "reason": "Commercial authority required",
            "required_action": "Review pricing and lead call",
        },
    )
    assert handoff.status_code == 201, handoff.text
    listed = client.get("/api/v1/workspaces/ak-world/revenue/handoffs", headers=auth_headers).json()
    assert listed[0]["opportunity_id"] == opportunity["id"]


def test_proposal_requires_governed_approval(client, auth_headers):
    account = create_account(client, auth_headers)
    proposal = client.post(
        "/api/v1/workspaces/ak-world/revenue/proposals",
        headers=auth_headers,
        json={
            "proposal_number": "AK-TEST-001",
            "account_id": account["id"],
            "title": "Acme proposal",
            "value_cents": 900000,
            "scope": ["Website"],
        },
    )
    assert proposal.status_code == 201, proposal.text
    proposal_id = proposal.json()["id"]

    premature = client.patch(
        f"/api/v1/workspaces/ak-world/revenue/proposals/{proposal_id}",
        headers=auth_headers,
        json={"status": "approved"},
    )
    assert premature.status_code == 409

    review = client.patch(
        f"/api/v1/workspaces/ak-world/revenue/proposals/{proposal_id}",
        headers=auth_headers,
        json={"status": "review"},
    )
    assert review.status_code == 200, review.text
    approval_id = review.json()["approval_request_id"]
    assert approval_id

    decision = client.post(
        f"/api/v1/workspaces/ak-world/approvals/{approval_id}/decision",
        headers=auth_headers,
        json={"decision": "approved", "note": "Pricing and scope approved"},
    )
    assert decision.status_code == 200

    approved = client.patch(
        f"/api/v1/workspaces/ak-world/revenue/proposals/{proposal_id}",
        headers=auth_headers,
        json={"status": "approved"},
    )
    assert approved.status_code == 200
    sent = client.patch(
        f"/api/v1/workspaces/ak-world/revenue/proposals/{proposal_id}",
        headers=auth_headers,
        json={"status": "sent"},
    )
    assert sent.status_code == 200
    assert sent.json()["sent_at"] is not None


def test_revenue_audit_events_are_recorded(client, auth_headers):
    create_account(client, auth_headers)
    audit = client.get("/api/v1/workspaces/ak-world/audit", headers=auth_headers)
    assert audit.status_code == 200
    actions = {item["action"] for item in audit.json()}
    assert "revenue.account.created" in actions
