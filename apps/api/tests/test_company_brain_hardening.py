from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import KnowledgeDocument, KnowledgeEvaluationRun
from app.services.job_runtime import execute_job_once
from app.services.malware_scanning import EICAR_MARKER


def process_document(document: dict) -> None:
    with SessionLocal() as db:
        job = execute_job_once(db, document["ingestion_job_id"], "hardening-test-worker")
        assert job.status == "completed", job.error_message


def test_brain_status_reports_hardened_foundation(client, auth_headers) -> None:
    response = client.get("/api/v1/workspaces/ak-world/brain/status", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["storage"]["backend"] == "local"
    assert body["storage"]["public_access"] is False
    assert body["malware"]["scanner"] == "signature"
    assert body["malware"]["upload_scan"] is True
    assert body["malware"]["worker_rescan"] is True
    assert body["embeddings"]["enabled"] is False
    assert body["retrieval_method"] == "lexical_v2_bm25"


def test_eicar_signature_is_blocked_before_document_persistence(client, auth_headers) -> None:
    response = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={"file": ("eicar-test.txt", EICAR_MARKER, "text/plain")},
        data={"source_name": "Blocked Malware Test"},
    )
    assert response.status_code == 422
    assert "malware policy" in response.text.lower()
    with SessionLocal() as db:
        assert db.scalar(select(KnowledgeDocument)) is None


def test_explicit_access_policy_is_enforced(client, auth_headers) -> None:
    source_response = client.post(
        "/api/v1/workspaces/ak-world/brain/sources",
        headers=auth_headers,
        json={
            "name": "Owner Only Playbook",
            "source_type": "document",
            "domain": "Security",
            "access_scope": "workspace",
            "access_policy": {
                "allow_roles": ["owner"],
                "deny_roles": [],
                "allow_users": [],
                "deny_users": [],
                "require_permission_codes": ["brain.retrieve"],
            },
            "sensitivity": "internal",
        },
    )
    assert source_response.status_code == 201, source_response.text
    source = source_response.json()
    upload = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={"file": ("owner-only.txt", b"Owner only launch code is BLUEBIRD-41.", "text/plain")},
        data={"source_id": source["id"]},
    )
    assert upload.status_code == 201, upload.text
    process_document(upload.json())

    owner_result = client.post(
        "/api/v1/workspaces/ak-world/brain/retrieve",
        headers=auth_headers,
        json={"query": "What is the owner only launch code?"},
    )
    assert owner_result.status_code == 200
    assert owner_result.json()["result_count"] >= 1


def test_retrieval_evaluation_dataset_and_metrics(client, auth_headers) -> None:
    upload = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={
            "file": (
                "deployment-sop.md",
                b"Production deployment requires staging validation, rollback evidence, QA approval and owner approval.",
                "text/markdown",
            )
        },
        data={"source_name": "Deployment SOP", "domain": "SOPs & Policies"},
    )
    assert upload.status_code == 201, upload.text
    process_document(upload.json())
    source_id = upload.json()["source_id"]
    document_id = upload.json()["id"]

    case = client.post(
        "/api/v1/workspaces/ak-world/brain/evaluations/cases",
        headers=auth_headers,
        json={
            "name": "Deployment approval evidence",
            "query": "What is required before production deployment?",
            "expected_source_id": source_id,
            "expected_document_id": document_id,
            "expected_terms": ["owner approval", "rollback"],
            "role_code": "owner",
            "permission_codes": ["brain.retrieve"],
            "top_k": 5,
        },
    )
    assert case.status_code == 201, case.text

    run_response = client.post(
        "/api/v1/workspaces/ak-world/brain/evaluations/run",
        headers=auth_headers,
    )
    assert run_response.status_code == 201, run_response.text
    run = run_response.json()
    assert run["retrieval_method"] == "lexical_v2_bm25"
    assert run["case_count"] == 1
    assert run["passed_count"] == 1
    assert run["pass_rate"] == 1.0
    assert run["recall_at_k"] == 1.0
    assert run["mrr"] == 1.0
    assert run["results"][0]["passed"] is True

    with SessionLocal() as db:
        persisted = db.scalar(select(KnowledgeEvaluationRun).where(KnowledgeEvaluationRun.id == run["id"]))
        assert persisted is not None
        assert persisted.results[0]["top_document_id"] == document_id
