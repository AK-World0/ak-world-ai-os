from __future__ import annotations

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import KnowledgeChunk, KnowledgeDocument, KnowledgeRetrieval
from app.services.job_runtime import execute_job_once


def upload_text(client, auth_headers, *, filename="client-onboarding.md", sensitivity="internal", content=None):
    content = content or (
        "# Client onboarding SOP\n\n"
        "Every new client must receive a discovery summary and approved scope. "
        "The project manager prepares staging. Production deployment requires owner approval.\n\n"
        "The sales team creates the CRM handoff before delivery begins."
    )
    response = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={"file": (filename, content.encode("utf-8"), "text/markdown")},
        data={
            "source_name": "Client Onboarding SOP",
            "domain": "SOPs & Policies",
            "access_scope": "workspace",
            "sensitivity": sensitivity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def process_uploaded_document(document: dict) -> None:
    assert document["ingestion_job_id"]
    with SessionLocal() as db:
        completed = execute_job_once(db, document["ingestion_job_id"], "test-brain-worker")
        assert completed.status == "completed", completed.error_message


def test_secure_upload_worker_ingestion_chunks_and_citations(client, auth_headers) -> None:
    uploaded = upload_text(client, auth_headers)
    assert uploaded["status"] == "queued"
    assert uploaded["checksum"]
    process_uploaded_document(uploaded)

    documents = client.get("/api/v1/workspaces/ak-world/brain/documents", headers=auth_headers)
    assert documents.status_code == 200
    document = documents.json()[0]
    assert document["status"] == "ready"
    assert document["chunk_count"] >= 1
    assert document["extracted_characters"] > 40
    assert document["extraction_method"] == "text_decode"

    chunks = client.get(
        f"/api/v1/workspaces/ak-world/brain/documents/{document['id']}/chunks",
        headers=auth_headers,
    )
    assert chunks.status_code == 200
    assert "production deployment requires owner approval" in chunks.json()[0]["content"].lower()

    retrieval = client.post(
        "/api/v1/workspaces/ak-world/brain/retrieve",
        headers=auth_headers,
        json={"query": "Who approves production deployment?", "limit": 5},
    )
    assert retrieval.status_code == 200, retrieval.text
    result = retrieval.json()
    assert result["result_count"] >= 1
    citation = result["citations"][0]
    assert citation["source_name"] == "Client Onboarding SOP"
    assert citation["filename"] == "client-onboarding.md"
    assert citation["chunk_id"]
    assert "owner approval" in citation["excerpt"].lower()

    with SessionLocal() as db:
        assert db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.id == document["id"])).status == "ready"
        assert len(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_id == document["id"])).all()) >= 1
        persisted = db.scalar(select(KnowledgeRetrieval).where(KnowledgeRetrieval.id == result["retrieval_id"]))
        assert persisted is not None and len(persisted.query_hash) == 64
        assert persisted.query_preview == "Who approves production deployment?"


def test_duplicate_checksum_and_unsupported_extension_are_blocked(client, auth_headers) -> None:
    first = upload_text(client, auth_headers, content="Approved internal process for project staging and QA.")
    duplicate = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={"file": ("copy.md", b"Approved internal process for project staging and QA.", "text/markdown")},
        data={"source_name": "Duplicate"},
    )
    assert first["id"]
    assert duplicate.status_code == 409

    unsupported = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=auth_headers,
        files={"file": ("unsafe.exe", b"not executable", "application/octet-stream")},
        data={"source_name": "Unsafe"},
    )
    assert unsupported.status_code == 415


def test_restricted_source_is_filtered_for_viewer(client, auth_headers) -> None:
    from app.core.security import hash_password
    from app.models import Membership, Role, Tenant, User

    uploaded = upload_text(
        client,
        auth_headers,
        filename="restricted-policy.txt",
        sensitivity="restricted",
        content="Restricted compensation policy requires owner and finance manager approval.",
    )
    process_uploaded_document(uploaded)

    with SessionLocal() as db:
        tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
        viewer_role = db.scalar(select(Role).where(Role.tenant_id == tenant.id, Role.code == "viewer"))
        viewer = User(
            email="brain-viewer@example.com",
            full_name="Brain Viewer",
            password_hash=hash_password("Strong-Brain-Viewer-789!"),
            is_active=True,
            is_platform_admin=False,
        )
        db.add(viewer)
        db.flush()
        db.add(Membership(tenant_id=tenant.id, user_id=viewer.id, role_id=viewer_role.id, status="active"))
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "brain-viewer@example.com", "password": "Strong-Brain-Viewer-789!"},
    )
    viewer_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    result = client.post(
        "/api/v1/workspaces/ak-world/brain/retrieve",
        headers=viewer_headers,
        json={"query": "What approval is needed for compensation policy?"},
    )
    assert result.status_code == 200
    assert result.json()["result_count"] == 0
    assert result.json()["citations"] == []

    upload_denied = client.post(
        "/api/v1/workspaces/ak-world/brain/documents/upload",
        headers=viewer_headers,
        files={"file": ("blocked.txt", b"viewer cannot upload", "text/plain")},
        data={"source_name": "Blocked"},
    )
    assert upload_denied.status_code == 403


def test_ai_gateway_injects_company_brain_citations_without_external_action(client, auth_headers) -> None:
    uploaded = upload_text(
        client,
        auth_headers,
        filename="deployment-policy.txt",
        content="Production deployment needs QA evidence, a rollback command, staging validation and owner approval.",
    )
    process_uploaded_document(uploaded)

    response = client.post(
        "/api/v1/workspaces/ak-world/ai/execute",
        headers=auth_headers,
        json={
            "task_type": "text.company_brain_analysis",
            "input_text": "Explain the approved production deployment requirements.",
            "brain_query": "production deployment requirements approval rollback staging",
            "brain_limit": 5,
            "idempotency_key": "brain-ai-analysis-001",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["external_actions_allowed"] is False
    assert body["metadata"]["company_brain_retrieval"] is True
    assert body["metadata"]["brain_citation_count"] >= 1
    citations = body["output_data"]["brain_citations"]
    assert len(citations) >= 1
    assert citations[0]["citation_id"]
    assert "deployment" in citations[0]["excerpt"].lower()


def test_company_brain_ai_requires_matching_evidence(client, auth_headers) -> None:
    response = client.post(
        "/api/v1/workspaces/ak-world/ai/execute",
        headers=auth_headers,
        json={
            "task_type": "text.company_brain_analysis",
            "input_text": "What is the private policy?",
            "brain_query": "private policy",
        },
    )
    assert response.status_code == 422
