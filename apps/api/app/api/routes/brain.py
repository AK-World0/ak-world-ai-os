from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import DbSession, WorkspaceAccess, require_permission
from app.models import (
    JobRun,
    KnowledgeChunk,
    KnowledgeCitation,
    KnowledgeDocument,
    KnowledgeEvaluationCase,
    KnowledgeEvaluationRun,
    KnowledgeRetrieval,
    KnowledgeSource,
)
from app.schemas.knowledge import (
    CompanyBrainStatusRead,
    KnowledgeChunkRead,
    KnowledgeCitationRead,
    KnowledgeDocumentRead,
    KnowledgeEmbeddingJobRead,
    KnowledgeEvaluationCaseCreate,
    KnowledgeEvaluationCaseRead,
    KnowledgeEvaluationRunRead,
    KnowledgeRetrieveRequest,
    KnowledgeRetrievalHistoryRead,
    KnowledgeRetrievalRead,
    KnowledgeSourceAction,
    KnowledgeSourceCreate,
    KnowledgeSourceRead,
    KnowledgeSourceUpdate,
)
from app.services.audit import record_audit_event
from app.services.job_runtime import append_job_event
from app.services.knowledge_ingestion import (
    ALLOWED_MEDIA_TYPES,
    KnowledgeIngestionError,
    allowed_extension,
    sanitize_filename,
)
from app.services.brain_storage import BrainStorageError, document_object_key, get_brain_storage, storage_status
from app.services.embeddings import embedding_status
from app.services.knowledge_embeddings import source_embedding_allowed
from app.services.knowledge_evaluation import run_retrieval_evaluation
from app.services.malware_scanning import MalwareScanError, malware_status, scan_or_raise
from app.services.knowledge_retrieval import RetrievalActor, citation_dict, retrieve_chunks
from app.services.queue_broker import RedisQueueBroker

router = APIRouter(prefix="/workspaces/{workspace}/brain", tags=["company-brain"])


def source_counts(db: Session, source_id: str) -> tuple[int, int, int]:
    document_count = int(
        db.scalar(select(func.count()).select_from(KnowledgeDocument).where(KnowledgeDocument.source_id == source_id))
        or 0
    )
    ready_document_count = int(
        db.scalar(
            select(func.count())
            .select_from(KnowledgeDocument)
            .where(KnowledgeDocument.source_id == source_id, KnowledgeDocument.status == "ready")
        )
        or 0
    )
    chunk_count = int(
        db.scalar(select(func.count()).select_from(KnowledgeChunk).where(KnowledgeChunk.source_id == source_id))
        or 0
    )
    return document_count, ready_document_count, chunk_count


def serialize_source(db: Session, item: KnowledgeSource) -> KnowledgeSourceRead:
    document_count, ready_document_count, chunk_count = source_counts(db, item.id)
    return KnowledgeSourceRead(
        id=item.id,
        name=item.name,
        source_type=item.source_type,
        domain=item.domain,
        status=item.status,
        ingestion_status=item.ingestion_status,
        access_scope=item.access_scope,
        access_policy=dict(item.access_policy or {}),
        sensitivity=item.sensitivity,
        source_uri=item.source_uri,
        external_id=item.external_id,
        checksum=item.checksum,
        metadata=dict(item.source_metadata or {}),
        last_synced_at=item.last_synced_at,
        document_count=document_count,
        ready_document_count=ready_document_count,
        chunk_count=chunk_count,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def latest_ingestion_job_id(db: Session, item: KnowledgeDocument) -> str | None:
    del db
    value = (item.document_metadata or {}).get("ingestion_job_id")
    return str(value) if value else None


def serialize_document(db: Session, item: KnowledgeDocument, source_name: str) -> KnowledgeDocumentRead:
    return KnowledgeDocumentRead(
        id=item.id,
        source_id=item.source_id,
        source_name=source_name,
        original_filename=item.original_filename,
        media_type=item.media_type,
        extension=item.extension,
        byte_size=item.byte_size,
        checksum=item.checksum,
        status=item.status,
        extraction_method=item.extraction_method,
        extracted_characters=item.extracted_characters,
        chunk_count=item.chunk_count,
        error_message=item.error_message,
        metadata=dict(item.document_metadata or {}),
        created_at=item.created_at,
        processed_at=item.processed_at,
        updated_at=item.updated_at,
        ingestion_job_id=latest_ingestion_job_id(db, item),
    )


def create_ingestion_job(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    document: KnowledgeDocument,
    source: KnowledgeSource,
) -> JobRun:
    revision = int((document.document_metadata or {}).get("ingestion_revision", 1))
    idempotency_key = f"brain-ingest:{document.id}:{document.checksum}:{revision}"
    existing = db.scalar(
        select(JobRun).where(
            JobRun.tenant_id == tenant_id,
            JobRun.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing
    item = JobRun(
        tenant_id=tenant_id,
        job_key=f"brain-ingest-{document.id[:8]}",
        handler_key="brain.ingest_document",
        name=f"Ingest Company Brain document: {document.original_filename}",
        status="queued",
        progress=0,
        owner_type="human",
        owner_id=user_id,
        queue_name=get_settings().default_queue,
        idempotency_key=idempotency_key,
        requires_approval=False,
        max_attempts=3,
        run_metadata={
            "document_id": document.id,
            "source_id": source.id,
            "filename": document.original_filename,
            "checksum": document.checksum,
            "external_execution": False,
            "content_in_job_metadata": False,
        },
    )
    db.add(item)
    db.flush()
    append_job_event(
        db,
        item,
        event_type="created",
        message="Company Brain ingestion job created and queued.",
        progress=0,
        evidence={"document_id": document.id, "source_id": source.id, "external_execution": False},
    )
    document.status = "queued"
    source.status = "indexing"
    source.ingestion_status = "pending"
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="brain.document_ingestion_queued",
        resource_type="knowledge_document",
        resource_id=document.id,
        metadata={"job_id": item.id, "source_id": source.id, "filename": document.original_filename},
    )
    db.commit()
    db.refresh(item)
    try:
        settings = get_settings()
        broker = RedisQueueBroker(settings.redis_url, settings.queue_prefix)
        broker.enqueue(item.id, item.queue_name)
        item.last_enqueued_at = datetime.now(UTC)
        db.commit()
        db.refresh(item)
    except Exception:
        # The worker polling loop will enqueue this database-safe record when Redis becomes available.
        pass
    return item


def create_embedding_job(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    document: KnowledgeDocument,
    source: KnowledgeSource,
    force: bool,
) -> JobRun:
    settings = get_settings()
    revision = int((document.document_metadata or {}).get("embedding_revision", 1))
    idempotency_key = (
        f"brain-embed:{document.id}:{document.checksum}:{revision}:"
        f"{settings.brain_embedding_provider}:{settings.brain_embedding_model}:"
        f"{settings.brain_embedding_dimensions}"
    )
    existing = db.scalar(
        select(JobRun).where(
            JobRun.tenant_id == tenant_id,
            JobRun.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing

    item = JobRun(
        tenant_id=tenant_id,
        job_key=f"brain-embed-{document.id[:8]}",
        handler_key="brain.embed_document",
        name=f"Build Company Brain embeddings: {document.original_filename}",
        status="queued",
        progress=0,
        owner_type="human",
        owner_id=user_id,
        queue_name=settings.default_queue,
        idempotency_key=idempotency_key,
        requires_approval=False,
        max_attempts=3,
        run_metadata={
            "document_id": document.id,
            "source_id": source.id,
            "filename": document.original_filename,
            "checksum": document.checksum,
            "force": force,
            "embedding_provider": settings.brain_embedding_provider,
            "embedding_model": settings.brain_embedding_model,
            "embedding_dimensions": settings.brain_embedding_dimensions,
            "external_execution": True,
            "outbound_enabled": False,
            "content_in_job_metadata": False,
        },
    )
    db.add(item)
    db.flush()
    append_job_event(
        db,
        item,
        event_type="created",
        message="Company Brain semantic embedding job created and queued.",
        progress=0,
        evidence={
            "document_id": document.id,
            "source_id": source.id,
            "provider": settings.brain_embedding_provider,
            "model": settings.brain_embedding_model,
            "dimensions": settings.brain_embedding_dimensions,
            "external_execution": True,
            "outbound_enabled": False,
            "content_persisted_in_job_evidence": False,
        },
    )
    document.document_metadata = {
        **(document.document_metadata or {}),
        "embedding_job_id": item.id,
        "embedding_status": "queued",
        "embedding_provider": settings.brain_embedding_provider,
        "embedding_model": settings.brain_embedding_model,
        "embedding_dimensions": settings.brain_embedding_dimensions,
    }
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="brain.embedding_rebuild_queued",
        resource_type="knowledge_document",
        resource_id=document.id,
        metadata={
            "job_id": item.id,
            "source_id": source.id,
            "force": force,
            "provider": settings.brain_embedding_provider,
            "model": settings.brain_embedding_model,
            "dimensions": settings.brain_embedding_dimensions,
            "content_in_audit": False,
            "external_execution": True,
            "outbound_enabled": False,
        },
    )
    db.commit()
    db.refresh(item)
    try:
        broker = RedisQueueBroker(settings.redis_url, settings.queue_prefix)
        broker.enqueue(item.id, item.queue_name)
        item.last_enqueued_at = datetime.now(UTC)
        db.commit()
        db.refresh(item)
    except Exception:
        pass
    return item


@router.get("/sources", response_model=list[KnowledgeSourceRead])
def list_sources(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
    domain: str | None = Query(default=None, max_length=120),
    source_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[KnowledgeSourceRead]:
    stmt = select(KnowledgeSource).where(KnowledgeSource.tenant_id == access.membership.tenant_id)
    if domain:
        stmt = stmt.where(KnowledgeSource.domain == domain)
    if source_status:
        stmt = stmt.where(KnowledgeSource.status == source_status)
    stmt = stmt.order_by(KnowledgeSource.updated_at.desc())
    return [serialize_source(db, item) for item in db.scalars(stmt).all()]


@router.post("/sources", response_model=KnowledgeSourceRead, status_code=status.HTTP_201_CREATED)
def create_source(
    payload: KnowledgeSourceCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeSourceRead:
    data = payload.model_dump()
    metadata = data.pop("metadata")
    item = KnowledgeSource(
        tenant_id=access.membership.tenant_id,
        source_metadata=metadata,
        **data,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.source_created",
        resource_type="knowledge_source",
        resource_id=item.id,
        metadata={"source_type": item.source_type, "domain": item.domain},
    )
    db.commit()
    db.refresh(item)
    return serialize_source(db, item)


@router.patch("/sources/{source_id}", response_model=KnowledgeSourceRead)
def update_source(
    source_id: str,
    payload: KnowledgeSourceUpdate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeSourceRead:
    item = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.id == source_id,
            KnowledgeSource.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found")
    changes = payload.model_dump(exclude_unset=True)
    if "metadata" in changes:
        item.source_metadata = changes.pop("metadata")
    for field, value in changes.items():
        setattr(item, field, value)
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.source_updated",
        resource_type="knowledge_source",
        resource_id=item.id,
        metadata={"fields": sorted(payload.model_fields_set), "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return serialize_source(db, item)


@router.post("/sources/{source_id}/action", response_model=KnowledgeSourceRead)
def act_on_source(
    source_id: str,
    payload: KnowledgeSourceAction,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeSourceRead:
    item = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.id == source_id,
            KnowledgeSource.tenant_id == access.membership.tenant_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge source not found")

    if payload.action == "sync":
        item.last_synced_at = datetime.now(UTC)
        document_count, _, _ = source_counts(db, item.id)
        if document_count == 0:
            item.ingestion_status = "ready"
        if item.ingestion_status != "failed":
            item.status = "healthy"
    elif payload.action == "mark_review_due":
        item.status = "review_due"
    elif payload.action == "archive":
        item.status = "archived"
    elif payload.action == "restore":
        if item.status != "archived":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only archived sources can restore")
        item.status = "review_due"

    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action=f"brain.source_{payload.action}",
        resource_type="knowledge_source",
        resource_id=item.id,
        metadata={"note": payload.note or "", "status": item.status},
    )
    db.commit()
    db.refresh(item)
    return serialize_source(db, item)


@router.post("/documents/upload", response_model=KnowledgeDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
    file: UploadFile = File(...),
    source_id: str | None = Form(default=None),
    source_name: str | None = Form(default=None, max_length=220),
    domain: str = Form(default="SOPs & Policies", max_length=120),
    access_scope: str = Form(default="workspace", max_length=160),
    sensitivity: str = Form(default="internal", max_length=32),
) -> KnowledgeDocumentRead:
    settings = get_settings()
    filename = sanitize_filename(file.filename or "document")
    try:
        extension = allowed_extension(filename)
    except KnowledgeIngestionError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    media_type = (file.content_type or "application/octet-stream").lower()
    if media_type not in ALLOWED_MEDIA_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported media type for Company Brain ingestion")
    if sensitivity not in {"public", "internal", "restricted", "confidential"}:
        raise HTTPException(status_code=422, detail="Invalid source sensitivity")

    content = await file.read(settings.brain_max_upload_bytes + 1)
    await file.close()
    if not content:
        raise HTTPException(status_code=422, detail="Uploaded file is empty")
    if len(content) > settings.brain_max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.brain_max_upload_bytes // 1_048_576} MB Company Brain limit",
        )
    checksum = hashlib.sha256(content).hexdigest()
    try:
        malware_scan = scan_or_raise(content, filename=filename)
    except MalwareScanError as exc:
        record_audit_event(
            db,
            tenant_id=access.membership.tenant_id,
            actor_user_id=access.user.id,
            action="brain.document_upload_blocked",
            resource_type="knowledge_upload",
            resource_id=checksum[:24],
            outcome="blocked",
            metadata={"filename": filename, "checksum": checksum, "reason": str(exc), "content_persisted": False},
        )
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    existing = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.tenant_id == access.membership.tenant_id,
            KnowledgeDocument.checksum == checksum,
        )
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail={"message": "This exact document is already registered in the workspace", "document_id": existing.id},
        )

    source: KnowledgeSource | None = None
    if source_id:
        source = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.id == source_id,
                KnowledgeSource.tenant_id == access.membership.tenant_id,
            )
        )
        if source is None:
            raise HTTPException(status_code=404, detail="Knowledge source not found")
        if source.status == "archived":
            raise HTTPException(status_code=409, detail="Cannot upload into an archived knowledge source")
    else:
        source = KnowledgeSource(
            tenant_id=access.membership.tenant_id,
            name=(source_name or Path(filename).stem or filename)[:220],
            source_type="uploaded_document",
            domain=domain,
            status="indexing",
            ingestion_status="pending",
            access_scope=access_scope,
            access_policy={},
            sensitivity=sensitivity,
            source_uri=None,
            checksum=checksum,
            source_metadata={"origin": "secure_upload", "executable_content": False},
        )
        db.add(source)
        db.flush()

    document = KnowledgeDocument(
        tenant_id=access.membership.tenant_id,
        source_id=source.id,
        uploaded_by_user_id=access.user.id,
        original_filename=filename,
        stored_filename="pending",
        media_type=media_type,
        extension=extension,
        byte_size=len(content),
        checksum=checksum,
        storage_path="pending",
        status="uploaded",
        document_metadata={
            "upload_origin": "workspace_ui",
            "antivirus_scanned": malware_scan.status == "clean",
            "upload_malware_scan": {"status": malware_scan.status, "engine": malware_scan.engine, "signature": malware_scan.signature},
            "executable_content": False,
            "allowed_extension": True,
            "full_content_in_audit": False,
        },
    )
    db.add(document)
    db.flush()
    storage = get_brain_storage()
    object_key = document_object_key(
        tenant_id=access.membership.tenant_id,
        source_id=source.id,
        document_id=document.id,
        filename=f"{document.id}{extension}",
    )
    try:
        stored = storage.put_bytes(object_key, content, content_type=media_type)
    except BrainStorageError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Company Brain storage is unavailable") from exc
    document.stored_filename = Path(stored.key).name
    document.storage_path = stored.key
    document.document_metadata = {
        **(document.document_metadata or {}),
        "storage_backend": stored.backend,
        "storage_etag": stored.etag,
        "storage_public": False,
    }
    source.checksum = checksum
    source.status = "indexing"
    source.ingestion_status = "pending"
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.document_uploaded",
        resource_type="knowledge_document",
        resource_id=document.id,
        metadata={
            "source_id": source.id,
            "filename": filename,
            "byte_size": len(content),
            "checksum": checksum,
            "content_persisted_in_audit": False,
        },
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        try:
            storage.delete(document.storage_path)
        except BrainStorageError:
            pass
        raise HTTPException(status_code=409, detail="This exact document is already registered") from exc
    db.refresh(document)
    job = create_ingestion_job(
        db,
        tenant_id=access.membership.tenant_id,
        user_id=access.user.id,
        document=document,
        source=source,
    )
    document.document_metadata = {**document.document_metadata, "ingestion_job_id": job.id}
    db.commit()
    db.refresh(document)
    return serialize_document(db, document, source.name)


@router.get("/documents", response_model=list[KnowledgeDocumentRead])
def list_documents(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
    source_id: str | None = Query(default=None),
    document_status: str | None = Query(default=None, alias="status", max_length=32),
) -> list[KnowledgeDocumentRead]:
    statement = (
        select(KnowledgeDocument, KnowledgeSource)
        .join(KnowledgeSource, KnowledgeSource.id == KnowledgeDocument.source_id)
        .where(KnowledgeDocument.tenant_id == access.membership.tenant_id)
    )
    if source_id:
        statement = statement.where(KnowledgeDocument.source_id == source_id)
    if document_status:
        statement = statement.where(KnowledgeDocument.status == document_status)
    return [
        serialize_document(db, document, source.name)
        for document, source in db.execute(statement.order_by(KnowledgeDocument.created_at.desc())).all()
    ]


@router.get("/documents/{document_id}/chunks", response_model=list[KnowledgeChunkRead])
def list_document_chunks(
    document_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
    limit: int = Query(default=100, ge=1, le=500),
) -> list[KnowledgeChunkRead]:
    document = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.tenant_id == access.membership.tenant_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    chunks = db.scalars(
        select(KnowledgeChunk)
        .where(KnowledgeChunk.document_id == document.id, KnowledgeChunk.tenant_id == access.membership.tenant_id)
        .order_by(KnowledgeChunk.ordinal)
        .limit(limit)
    ).all()
    return [
        KnowledgeChunkRead(
            id=item.id,
            source_id=item.source_id,
            document_id=item.document_id,
            ordinal=item.ordinal,
            content=item.content,
            token_estimate=item.token_estimate,
            page_number=item.page_number,
            section_title=item.section_title,
            metadata=dict(item.chunk_metadata or {}),
            embedding_status=item.embedding_status,
            embedding_provider=item.embedding_provider,
            embedding_model=item.embedding_model,
            embedding_dimensions=item.embedding_dimensions,
            created_at=item.created_at,
        )
        for item in chunks
    ]


@router.post("/documents/{document_id}/reingest", response_model=KnowledgeDocumentRead)
def reingest_document(
    document_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeDocumentRead:
    row = db.execute(
        select(KnowledgeDocument, KnowledgeSource)
        .join(KnowledgeSource, KnowledgeSource.id == KnowledgeDocument.source_id)
        .where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.tenant_id == access.membership.tenant_id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    document, source = row
    if document.status == "processing":
        raise HTTPException(status_code=409, detail="Document is already processing")
    revision = int((document.document_metadata or {}).get("ingestion_revision", 1)) + 1
    document.document_metadata = {**(document.document_metadata or {}), "ingestion_revision": revision}
    document.status = "uploaded"
    document.error_message = None
    db.commit()
    job = create_ingestion_job(
        db,
        tenant_id=access.membership.tenant_id,
        user_id=access.user.id,
        document=document,
        source=source,
    )
    document.document_metadata = {**document.document_metadata, "ingestion_job_id": job.id, "reingested": True}
    db.commit()
    db.refresh(document)
    return serialize_document(db, document, source.name)


@router.post(
    "/documents/{document_id}/embeddings/rebuild",
    response_model=KnowledgeEmbeddingJobRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def rebuild_document_embeddings(
    document_id: str,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
    force: bool = Query(default=False),
) -> KnowledgeEmbeddingJobRead:
    settings = get_settings()
    if not settings.brain_embeddings_enabled:
        raise HTTPException(status_code=409, detail="Company Brain embeddings are not enabled")

    row = db.execute(
        select(KnowledgeDocument, KnowledgeSource)
        .join(KnowledgeSource, KnowledgeSource.id == KnowledgeDocument.source_id)
        .where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.tenant_id == access.membership.tenant_id,
            KnowledgeSource.tenant_id == access.membership.tenant_id,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")

    document, source = row
    if document.status != "ready":
        raise HTTPException(status_code=409, detail="Knowledge document must be ready before embedding")
    if not source_embedding_allowed(source, settings):
        raise HTTPException(
            status_code=403,
            detail="Sensitive source embeddings require explicit policy approval",
        )

    revision = int((document.document_metadata or {}).get("embedding_revision", 0)) + 1
    document.document_metadata = {
        **(document.document_metadata or {}),
        "embedding_revision": revision,
    }
    db.commit()

    job = create_embedding_job(
        db,
        tenant_id=access.membership.tenant_id,
        user_id=access.user.id,
        document=document,
        source=source,
        force=force,
    )
    return KnowledgeEmbeddingJobRead(
        job_id=job.id,
        document_id=document.id,
        status=job.status,
        force=force,
        provider=settings.brain_embedding_provider,
        model=settings.brain_embedding_model,
        dimensions=settings.brain_embedding_dimensions,
    )


@router.post("/retrieve", response_model=KnowledgeRetrievalRead)
def retrieve(
    payload: KnowledgeRetrieveRequest,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.retrieve"))],
) -> KnowledgeRetrievalRead:
    settings = get_settings()
    limit = min(payload.limit, settings.brain_retrieval_max_limit)
    actor = RetrievalActor(
        user_id=access.user.id,
        role_code=access.membership.role.code,
        permission_codes=frozenset(access.permission_codes),
        is_platform_admin=access.user.is_platform_admin,
    )
    retrieval, ranked = retrieve_chunks(
        db,
        tenant_id=access.membership.tenant_id,
        actor=actor,
        query=payload.query,
        purpose=payload.purpose,
        limit=limit,
        source_ids=payload.source_ids,
        domain=payload.domain,
        persist=True,
    )
    if retrieval is None:
        raise HTTPException(status_code=500, detail="Retrieval evidence record was not created")
    citations = db.scalars(
        select(KnowledgeCitation)
        .where(KnowledgeCitation.retrieval_id == retrieval.id)
        .order_by(KnowledgeCitation.rank)
    ).all()
    citation_by_rank = {item.rank: item for item in citations}
    serialized: list[KnowledgeCitationRead] = []
    for rank, item in enumerate(ranked, start=1):
        citation = citation_by_rank[rank]
        serialized.append(KnowledgeCitationRead(**citation_dict(rank, item, citation.id)))
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.retrieval.completed",
        resource_type="knowledge_retrieval",
        resource_id=retrieval.id,
        metadata={
            "result_count": len(serialized),
            "method": retrieval.retrieval_method,
            "purpose": payload.purpose,
            "full_query_in_audit": False,
        },
    )
    db.commit()
    return KnowledgeRetrievalRead(
        retrieval_id=retrieval.id,
        query_preview=retrieval.query_preview,
        purpose=retrieval.purpose,
        method=retrieval.retrieval_method,
        result_count=retrieval.result_count,
        citations=serialized,
        created_at=retrieval.created_at,
    )


@router.get("/retrievals", response_model=list[KnowledgeRetrievalHistoryRead])
def retrieval_history(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
    limit: int = Query(default=25, ge=1, le=100),
) -> list[KnowledgeRetrievalHistoryRead]:
    rows = db.scalars(
        select(KnowledgeRetrieval)
        .where(KnowledgeRetrieval.tenant_id == access.membership.tenant_id)
        .order_by(KnowledgeRetrieval.created_at.desc())
        .limit(limit)
    ).all()
    return [
        KnowledgeRetrievalHistoryRead(
            id=item.id,
            query_preview=item.query_preview,
            purpose=item.purpose,
            result_count=item.result_count,
            retrieval_method=item.retrieval_method,
            metadata=dict(item.retrieval_metadata or {}),
            created_at=item.created_at,
        )
        for item in rows
    ]


def serialize_evaluation_case(item: KnowledgeEvaluationCase) -> KnowledgeEvaluationCaseRead:
    return KnowledgeEvaluationCaseRead(
        id=item.id,
        name=item.name,
        query=item.query,
        expected_source_id=item.expected_source_id,
        expected_document_id=item.expected_document_id,
        expected_terms=list(item.expected_terms or []),
        role_code=item.role_code,
        permission_codes=list(item.permission_codes or []),
        top_k=item.top_k,
        enabled=item.enabled,
        metadata=dict(item.case_metadata or {}),
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def serialize_evaluation_run(item: KnowledgeEvaluationRun) -> KnowledgeEvaluationRunRead:
    return KnowledgeEvaluationRunRead(
        id=item.id,
        retrieval_method=item.retrieval_method,
        case_count=item.case_count,
        passed_count=item.passed_count,
        pass_rate=(item.passed_count / item.case_count) if item.case_count else 0.0,
        recall_at_k=item.recall_at_k_millis / 1000,
        mrr=item.mrr_millis / 1000,
        results=list(item.results or []),
        metadata=dict(item.run_metadata or {}),
        created_at=item.created_at,
    )


@router.get("/status", response_model=CompanyBrainStatusRead)
def brain_status(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
) -> CompanyBrainStatusRead:
    settings = get_settings()
    case_count = int(
        db.scalar(
            select(func.count())
            .select_from(KnowledgeEvaluationCase)
            .where(KnowledgeEvaluationCase.tenant_id == access.membership.tenant_id)
        )
        or 0
    )
    latest = db.scalar(
        select(KnowledgeEvaluationRun)
        .where(KnowledgeEvaluationRun.tenant_id == access.membership.tenant_id)
        .order_by(KnowledgeEvaluationRun.created_at.desc())
        .limit(1)
    )
    embedding_counts = {
        str(status_name): int(count)
        for status_name, count in db.execute(
            select(KnowledgeChunk.embedding_status, func.count())
            .where(KnowledgeChunk.tenant_id == access.membership.tenant_id)
            .group_by(KnowledgeChunk.embedding_status)
        ).all()
    }
    embeddings = {
        **embedding_status(),
        "status_counts": embedding_counts,
        "ready_chunk_count": embedding_counts.get("ready", 0),
        "pending_chunk_count": embedding_counts.get("pending", 0),
        "failed_chunk_count": embedding_counts.get("failed", 0),
    }
    return CompanyBrainStatusRead(
        storage=storage_status(),
        malware=malware_status(),
        embeddings=embeddings,
        retrieval_method=settings.brain_retrieval_method,
        candidate_limit=settings.brain_retrieval_candidate_limit,
        evaluation_case_count=case_count,
        latest_evaluation=(
            {
                "id": latest.id,
                "case_count": latest.case_count,
                "passed_count": latest.passed_count,
                "pass_rate": (latest.passed_count / latest.case_count) if latest.case_count else 0.0,
                "recall_at_k": latest.recall_at_k_millis / 1000,
                "mrr": latest.mrr_millis / 1000,
                "created_at": latest.created_at.isoformat(),
            }
            if latest
            else None
        ),
    )


@router.get("/evaluations/cases", response_model=list[KnowledgeEvaluationCaseRead])
def list_evaluation_cases(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
) -> list[KnowledgeEvaluationCaseRead]:
    items = db.scalars(
        select(KnowledgeEvaluationCase)
        .where(KnowledgeEvaluationCase.tenant_id == access.membership.tenant_id)
        .order_by(KnowledgeEvaluationCase.created_at.desc())
    ).all()
    return [serialize_evaluation_case(item) for item in items]


@router.post("/evaluations/cases", response_model=KnowledgeEvaluationCaseRead, status_code=status.HTTP_201_CREATED)
def create_evaluation_case(
    payload: KnowledgeEvaluationCaseCreate,
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeEvaluationCaseRead:
    if payload.expected_source_id:
        source = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.id == payload.expected_source_id,
                KnowledgeSource.tenant_id == access.membership.tenant_id,
            )
        )
        if source is None:
            raise HTTPException(status_code=404, detail="Expected knowledge source not found")
    if payload.expected_document_id:
        document = db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == payload.expected_document_id,
                KnowledgeDocument.tenant_id == access.membership.tenant_id,
            )
        )
        if document is None:
            raise HTTPException(status_code=404, detail="Expected knowledge document not found")
    if not payload.expected_source_id and not payload.expected_document_id and not payload.expected_terms:
        raise HTTPException(status_code=422, detail="Evaluation case needs an expected source, document or term")
    item = KnowledgeEvaluationCase(
        tenant_id=access.membership.tenant_id,
        name=payload.name,
        query=payload.query,
        expected_source_id=payload.expected_source_id,
        expected_document_id=payload.expected_document_id,
        expected_terms=[term.strip().lower() for term in payload.expected_terms if term.strip()],
        role_code=payload.role_code.lower(),
        permission_codes=sorted(set(payload.permission_codes)),
        top_k=payload.top_k,
        enabled=payload.enabled,
        case_metadata=payload.metadata,
        created_by_user_id=access.user.id,
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.evaluation_case_created",
        resource_type="knowledge_evaluation_case",
        resource_id=item.id,
        metadata={"name": item.name, "top_k": item.top_k, "role_code": item.role_code},
    )
    db.commit()
    db.refresh(item)
    return serialize_evaluation_case(item)


@router.get("/evaluations/runs", response_model=list[KnowledgeEvaluationRunRead])
def list_evaluation_runs(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.view"))],
    limit: int = Query(default=20, ge=1, le=100),
) -> list[KnowledgeEvaluationRunRead]:
    items = db.scalars(
        select(KnowledgeEvaluationRun)
        .where(KnowledgeEvaluationRun.tenant_id == access.membership.tenant_id)
        .order_by(KnowledgeEvaluationRun.created_at.desc())
        .limit(limit)
    ).all()
    return [serialize_evaluation_run(item) for item in items]


@router.post("/evaluations/run", response_model=KnowledgeEvaluationRunRead, status_code=status.HTTP_201_CREATED)
def run_evaluation(
    db: DbSession,
    access: Annotated[WorkspaceAccess, Depends(require_permission("brain.manage"))],
) -> KnowledgeEvaluationRunRead:
    run = run_retrieval_evaluation(
        db,
        tenant_id=access.membership.tenant_id,
        triggered_by_user_id=access.user.id,
    )
    record_audit_event(
        db,
        tenant_id=access.membership.tenant_id,
        actor_user_id=access.user.id,
        action="brain.retrieval_evaluation_completed",
        resource_type="knowledge_evaluation_run",
        resource_id=run.id,
        metadata={
            "case_count": run.case_count,
            "passed_count": run.passed_count,
            "recall_at_k": run.recall_at_k_millis / 1000,
            "mrr": run.mrr_millis / 1000,
            "external_calls": bool((run.run_metadata or {}).get("external_calls")),
            "query_embedding_request_count": int(
                (run.run_metadata or {}).get("query_embedding_request_count") or 0
            ),
            "query_embedding_cost_microusd": int(
                (run.run_metadata or {}).get("query_embedding_cost_microusd") or 0
            ),
        },
    )
    db.commit()
    return serialize_evaluation_run(run)
