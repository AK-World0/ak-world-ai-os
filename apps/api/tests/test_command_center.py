from app.core.database import SessionLocal
from app.services.demo_data import seed_operational_demo_data


def test_command_center_returns_live_tenant_counts(client, auth_headers):
    with SessionLocal() as db:
        # Resolve the seeded owner without relying on a hard-coded UUID.
        from sqlalchemy import select
        from app.models import User

        user = db.scalar(select(User).where(User.email == "owner@example.com"))
        tenant = user.memberships[0].tenant
        seed_operational_demo_data(db, tenant=tenant, owner=user)

    response = client.get("/api/v1/workspaces/ak-world/command-center", headers=auth_headers)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["tenant_number"] == "TNT-001"
    assert payload["pending_approvals"] == 3
    assert payload["critical_approvals"] == 1
    assert payload["running_jobs"] == 3
    assert payload["queued_jobs"] == 1
    assert payload["failed_jobs"] == 1
    assert payload["audit_events_24h"] >= 8
    assert payload["recent_activity"]
