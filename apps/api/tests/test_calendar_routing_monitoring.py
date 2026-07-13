from app.core.database import SessionLocal
from app.models import JobRun
from app.services.job_runtime import execute_job_once

def create_calendar_connection(client, headers):
    response=client.post("/api/v1/workspaces/ak-world/integrations/connections", headers=headers, json={"provider_key":"google_calendar","connection_key":"calendar-sandbox","display_name":"Calendar Sandbox","environment":"sandbox","mode":"read_only"})
    assert response.status_code==201, response.text
    return response.json()

def test_calendar_readonly_sync_and_monitoring(client, auth_headers):
    connection=create_calendar_connection(client, auth_headers)
    queued=client.post(f"/api/v1/workspaces/ak-world/integrations/connections/{connection['id']}/calendar/sync", headers=auth_headers, json={"trigger_type":"manual","idempotency_key":"calendar-test-1"})
    assert queued.status_code==201, queued.text
    with SessionLocal() as db:
        job=db.get(JobRun, queued.json()["job_id"]); assert job is not None
        execute_job_once(db, job.id, "test-worker")
    events=client.get("/api/v1/workspaces/ak-world/integrations/calendar/events", headers=auth_headers)
    assert events.status_code==200 and len(events.json())==3
    assert all(item["metadata"]["external_actions"] is False for item in events.json())
    monitoring=client.get("/api/v1/workspaces/ak-world/integrations/monitoring", headers=auth_headers)
    assert monitoring.status_code==200
    assert monitoring.json()["calendar_events_upcoming"]==3
    assert monitoring.json()["outbound_enabled"] is False

def test_routing_rule_is_suggestion_only(client, auth_headers):
    response=client.post("/api/v1/workspaces/ak-world/integrations/routing-rules", headers=auth_headers, json={"rule_key":"sales-email","name":"Sales email to CRM review","source_type":"email","destination":"crm","priority":10,"conditions":{"subject_keywords":["quote","proposal"]},"action_mode":"suggest_only","requires_human_review":True})
    assert response.status_code==201, response.text
    assert response.json()["action_mode"]=="suggest_only"
    rules=client.get("/api/v1/workspaces/ak-world/integrations/routing-rules", headers=auth_headers)
    assert len(rules.json())==1
