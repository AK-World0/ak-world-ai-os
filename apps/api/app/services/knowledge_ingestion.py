from __future__ import annotations

import hashlib
import json
import re
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree

from pypdf import PdfReader
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import KnowledgeChunk, KnowledgeDocument, KnowledgeSource
from app.services.brain_storage import get_brain_storage
from app.services.knowledge_embeddings import source_embedding_allowed
from app.services.malware_scanning import MalwareScanError, scan_or_raise

ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".pdf", ".docx"}
ALLOWED_MEDIA_TYPES = {
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",
}


class KnowledgeIngestionError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExtractedUnit:
    text: str
    page_number: int | None = None
    section_title: str | None = None


@dataclass(frozen=True)
class IngestionResult:
    extraction_method: str
    extracted_characters: int
    chunk_count: int
    page_count: int | None


def utc_now() -> datetime:
    return datetime.now(UTC)


def storage_root() -> Path:
    root = Path(get_settings().brain_storage_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def sanitize_filename(value: str) -> str:
    raw = Path(value or "document").name.strip()
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw).strip(" .")
    return (cleaned or "document")[:240]


def allowed_extension(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise KnowledgeIngestionError(
            "Unsupported file type. Allowed: TXT, MD, CSV, JSON, PDF and DOCX."
        )
    return extension


def tenant_document_path(*, tenant_id: str, source_id: str, document_id: str, filename: str) -> tuple[Path, str]:
    root = storage_root()
    safe = sanitize_filename(filename)
    relative = Path(tenant_id) / source_id / document_id / safe
    absolute = (root / relative).resolve()
    if root not in absolute.parents:
        raise KnowledgeIngestionError("Invalid storage path")
    absolute.parent.mkdir(parents=True, exist_ok=True)
    return absolute, relative.as_posix()


def resolve_storage_path(relative_path: str) -> Path:
    root = storage_root()
    absolute = (root / relative_path).resolve()
    if absolute != root and root not in absolute.parents:
        raise KnowledgeIngestionError("Stored document path is outside the configured Company Brain root")
    return absolute


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_docx(path: Path) -> list[ExtractedUnit]:
    try:
        with zipfile.ZipFile(path) as archive:
            raw = archive.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise KnowledgeIngestionError("DOCX package is invalid or missing document.xml") from exc
    root = ElementTree.fromstring(raw)
    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{namespace}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t")).strip()
        if text:
            paragraphs.append(text)
    return [ExtractedUnit(text="\n\n".join(paragraphs))]


def _extract_pdf(path: Path) -> list[ExtractedUnit]:
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise KnowledgeIngestionError("PDF could not be opened safely") from exc
    units: list[ExtractedUnit] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as exc:
            raise KnowledgeIngestionError(f"PDF text extraction failed on page {index}") from exc
        if text:
            units.append(ExtractedUnit(text=text, page_number=index))
    if not units:
        raise KnowledgeIngestionError(
            "No machine-readable text was found. Scanned-image OCR is intentionally not enabled in this sprint."
        )
    return units


def extract_units(path: Path, extension: str) -> tuple[str, list[ExtractedUnit]]:
    if not path.exists() or not path.is_file():
        raise KnowledgeIngestionError("Uploaded document file is missing")
    if extension == ".pdf":
        return "pypdf_text", _extract_pdf(path)
    if extension == ".docx":
        return "docx_xml", _extract_docx(path)
    data = path.read_bytes()
    text = _decode_text(data)
    if extension == ".json":
        try:
            parsed = json.loads(text)
            text = json.dumps(parsed, indent=2, ensure_ascii=False)
        except json.JSONDecodeError as exc:
            raise KnowledgeIngestionError("JSON file is not valid JSON") from exc
    return "text_decode", [ExtractedUnit(text=text)]




def extract_units_from_bytes(data: bytes, extension: str) -> tuple[str, list[ExtractedUnit]]:
    if extension in {".pdf", ".docx"}:
        with tempfile.NamedTemporaryFile(suffix=extension) as temporary:
            temporary.write(data)
            temporary.flush()
            return extract_units(Path(temporary.name), extension)
    text = _decode_text(data)
    if extension == ".json":
        try:
            parsed = json.loads(text)
            text = json.dumps(parsed, indent=2, ensure_ascii=False)
        except json.JSONDecodeError as exc:
            raise KnowledgeIngestionError("JSON file is not valid JSON") from exc
    return "text_decode", [ExtractedUnit(text=text)]


def normalize_text(value: str) -> str:
    value = value.replace("\x00", " ")
    value = re.sub(r"[\t\r ]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def estimate_tokens(value: str) -> int:
    return max(1, (len(value.strip()) + 3) // 4) if value.strip() else 0


def _split_long_segment(segment: str, size: int) -> Iterable[str]:
    remaining = segment.strip()
    while len(remaining) > size:
        boundary = remaining.rfind(" ", 0, size + 1)
        if boundary < max(80, size // 2):
            boundary = size
        yield remaining[:boundary].strip()
        remaining = remaining[boundary:].strip()
    if remaining:
        yield remaining


def chunk_units(units: list[ExtractedUnit], *, size: int, overlap: int) -> list[dict[str, object]]:
    chunks: list[dict[str, object]] = []
    ordinal = 0
    for unit in units:
        text = normalize_text(unit.text)
        if not text:
            continue
        segments: list[str] = []
        for paragraph in re.split(r"\n\s*\n", text):
            paragraph = paragraph.strip()
            if paragraph:
                segments.extend(_split_long_segment(paragraph, size))
        current = ""
        for segment in segments:
            candidate = f"{current}\n\n{segment}".strip() if current else segment
            if len(candidate) <= size:
                current = candidate
                continue
            if current:
                chunks.append(
                    {
                        "ordinal": ordinal,
                        "content": current,
                        "page_number": unit.page_number,
                        "section_title": unit.section_title,
                    }
                )
                ordinal += 1
                tail = current[-overlap:].strip() if overlap else ""
                current = f"{tail}\n\n{segment}".strip() if tail else segment
            else:
                current = segment
        if current:
            chunks.append(
                {
                    "ordinal": ordinal,
                    "content": current,
                    "page_number": unit.page_number,
                    "section_title": unit.section_title,
                }
            )
            ordinal += 1
    return chunks


def process_document(db: Session, *, tenant_id: str, document_id: str) -> IngestionResult:
    document = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.tenant_id == tenant_id,
        )
    )
    if document is None:
        raise KnowledgeIngestionError("Knowledge document not found")
    source = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.id == document.source_id,
            KnowledgeSource.tenant_id == tenant_id,
        )
    )
    if source is None:
        raise KnowledgeIngestionError("Knowledge source not found")

    document.status = "processing"
    document.error_message = None
    source.status = "indexing"
    source.ingestion_status = "processing"
    db.commit()

    try:
        storage = get_brain_storage()
        raw = storage.get_bytes(document.storage_path)
        scan = scan_or_raise(raw, filename=document.original_filename)
        document.document_metadata = {
            **(document.document_metadata or {}),
            "worker_malware_scan": {"status": scan.status, "engine": scan.engine, "signature": scan.signature},
            "storage_backend": storage.name,
        }
        extraction_method, units = extract_units_from_bytes(raw, document.extension)
        settings = get_settings()
        chunks = chunk_units(
            units,
            size=settings.brain_chunk_size_chars,
            overlap=settings.brain_chunk_overlap_chars,
        )
        embeddings_pending = bool(
            settings.brain_embeddings_enabled
            and source_embedding_allowed(source, settings)
        )
        initial_embedding_status = "pending" if embeddings_pending else "disabled"
        if not chunks:
            raise KnowledgeIngestionError("No usable text chunks were produced")

        db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id))
        total_characters = 0
        for item in chunks:
            content = str(item["content"])
            total_characters += len(content)
            db.add(
                KnowledgeChunk(
                    tenant_id=tenant_id,
                    source_id=source.id,
                    document_id=document.id,
                    ordinal=int(item["ordinal"]),
                    content=content,
                    content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                    token_estimate=estimate_tokens(content),
                    page_number=item["page_number"],
                    section_title=item["section_title"],
                    chunk_metadata={
                        "retrieval_ready": True,
                        "embedding_status": initial_embedding_status,
                    },
                    embedding_status=initial_embedding_status,
                    embedding_provider=None,
                    embedding_model=None,
                    embedding_dimensions=None,
                    embedding_vector=None,
                    embedding_updated_at=None,
                )
            )
        now = utc_now()
        document.status = "ready"
        document.extraction_method = extraction_method
        document.extracted_characters = total_characters
        document.chunk_count = len(chunks)
        document.processed_at = now
        document.error_message = None
        document.document_metadata = {
            **(document.document_metadata or {}),
            "embedding_status": initial_embedding_status,
            "embedding_provider": settings.brain_embedding_provider if embeddings_pending else None,
            "embedding_model": settings.brain_embedding_model if embeddings_pending else None,
            "embedding_dimensions": settings.brain_embedding_dimensions if embeddings_pending else None,
        }
        source.status = "healthy"
        source.ingestion_status = "ready"
        source.last_synced_at = now
        source.checksum = document.checksum
        source.source_metadata = {
            **(source.source_metadata or {}),
            "latest_document_id": document.id,
            "latest_filename": document.original_filename,
            "retrieval_method": settings.brain_retrieval_method,
            "embedding_status": initial_embedding_status,
            "embedding_provider": settings.brain_embedding_provider if embeddings_pending else None,
            "embedding_model": settings.brain_embedding_model if embeddings_pending else None,
            "storage_backend": settings.brain_storage_backend,
        }
        db.commit()
        return IngestionResult(
            extraction_method=extraction_method,
            extracted_characters=total_characters,
            chunk_count=len(chunks),
            page_count=len(units) if document.extension == ".pdf" else None,
        )
    except Exception as exc:
        db.rollback()
        document = db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.tenant_id == tenant_id,
            )
        )
        source = db.scalar(
            select(KnowledgeSource).where(
                KnowledgeSource.id == document.source_id,
                KnowledgeSource.tenant_id == tenant_id,
            )
        ) if document else None
        if document:
            document.status = "quarantined" if isinstance(exc, MalwareScanError) else "failed"
            document.error_message = str(exc)[:2000]
            document.processed_at = utc_now()
        if source:
            source.status = "review_due"
            source.ingestion_status = "failed"
        db.commit()
        if isinstance(exc, KnowledgeIngestionError):
            raise
        raise KnowledgeIngestionError(str(exc)) from exc
