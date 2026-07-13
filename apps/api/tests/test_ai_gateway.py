from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AIExecution, AIProvider, AIUsageLedger, AuditEvent


def test_gateway_catalog_and_safe_status(client, auth_headers) -> None:
    status = client.get("/api/v1/workspaces/ak-world/ai/status", headers=auth_headers)
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["gateway_status"] == "safe_internal_only"
    assert body["external_provider_execution_enabled"] is False
    assert body["active_provider_count"] == 1
    providers = client.get("/api/v1/workspaces/ak-world/ai/providers", headers=auth_headers)
    provider_map = {item["provider_key"]: item for item in providers.json()}
    assert provider_map["ak-internal-mock"]["status"] == "active"
    assert provider_map["openai-adapter"]["status"] == "disabled"
    assert provider_map["anthropic-adapter"]["status"] == "disabled"
    assert provider_map["google-ai-adapter"]["status"] == "disabled"


def test_safe_text_execution_is_metered_and_audited(client, auth_headers) -> None:
    response = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"task_type": "text.safe_analysis", "input_text": "A qualified client needs a proposal before Friday. Payment terms require owner review. Do not publish anything yet.", "instruction": "Summarize priorities and governance risks.", "idempotency_key": "test-safe-analysis-001"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["provider_key"] == "ak-internal-mock"
    assert body["external_actions_allowed"] is False
    assert body["total_tokens"] > 0
    assert body["cost_microusd"] > 0
    assert "no external action" in body["output_text"].lower()
    with SessionLocal() as db:
        execution = db.scalar(select(AIExecution).where(AIExecution.id == body["id"]))
        assert execution is not None and len(execution.input_hash) == 64
        ledger = db.scalar(select(AIUsageLedger).where(AIUsageLedger.execution_id == execution.id))
        assert ledger is not None and ledger.total_tokens == execution.total_tokens
        audit = db.scalar(select(AuditEvent).where(AuditEvent.resource_id == execution.id, AuditEvent.action == "ai.execution.completed"))
        assert audit is not None


def test_execution_idempotency_does_not_double_meter(client, auth_headers) -> None:
    payload = {"input_text": "Review this internal update safely.", "idempotency_key": "repeat-safe-analysis"}
    first = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json=payload)
    second = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json=payload)
    assert first.json()["id"] == second.json()["id"]
    with SessionLocal() as db:
        assert len(db.scalars(select(AIUsageLedger)).all()) == 1


def test_usage_summary_and_history(client, auth_headers) -> None:
    for index in range(2):
        response = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"input_text": f"Internal update {index}: highlight deadline risk.", "idempotency_key": f"usage-test-{index}"})
        assert response.status_code == 201
    usage = client.get("/api/v1/workspaces/ak-world/ai/usage?period_days=30", headers=auth_headers)
    assert usage.status_code == 200
    assert usage.json()["execution_count"] == 2
    assert usage.json()["total_tokens"] > 0
    history = client.get("/api/v1/workspaces/ak-world/ai/executions", headers=auth_headers)
    assert len(history.json()) == 2


def test_external_actions_and_unknown_tasks_remain_disabled(client, auth_headers) -> None:
    response = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"input_text": "Send this email and charge the card."})
    assert response.status_code == 201
    assert response.json()["external_actions_allowed"] is False
    invalid = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"task_type": "email.send", "input_text": "Send an email."})
    assert invalid.status_code == 422


def test_full_prompt_is_not_persisted(client, auth_headers) -> None:
    tail = "UNIQUE-SENSITIVE-TAIL-SHOULD-NOT-BE-STORED-998877"
    response = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"input_text": ("Internal context. " * 30) + tail, "idempotency_key": "prompt-storage-test"})
    with SessionLocal() as db:
        execution = db.scalar(select(AIExecution).where(AIExecution.id == response.json()["id"]))
        assert execution is not None and tail not in execution.input_preview and len(execution.input_preview) <= 320


def test_disabled_provider_cannot_execute(client, auth_headers) -> None:
    with SessionLocal() as db:
        provider = db.scalar(select(AIProvider).where(AIProvider.provider_key == "ak-internal-mock"))
        assert provider is not None
        provider.status = "disabled"
        db.commit()
    response = client.post("/api/v1/workspaces/ak-world/ai/execute", headers=auth_headers, json={"input_text": "Safe analysis request."})
    assert response.status_code == 400
