from __future__ import annotations

import base64
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.astra import AstraAttachment
from app.models.billing import SubscriptionPlan, TenantSubscription
from app.services.brain_storage import BrainStorageError, get_brain_storage, normalize_key
from app.services.malware_scanning import MalwareScanError, scan_or_raise

ALLOWED_TYPES: dict[str, tuple[str, tuple[str, ...]]] = {
    "image/jpeg": ("image", (".jpg", ".jpeg")),
    "image/png": ("image", (".png",)),
    "image/webp": ("image", (".webp",)),
    "application/pdf": ("document", (".pdf",)),
    "text/plain": ("document", (".txt", ".log", ".py", ".ts", ".tsx", ".js", ".jsx", ".css", ".html", ".xml", ".yml", ".yaml", ".sql", ".sh")),
    "text/markdown": ("document", (".md", ".markdown")),
    "text/csv": ("document", (".csv",)),
    "text/html": ("document", (".html", ".htm")),
    "text/xml": ("document", (".xml",)),
    "application/xml": ("document", (".xml",)),
    "application/json": ("document", (".json",)),
    "application/javascript": ("document", (".js",)),
    "text/javascript": ("document", (".js", ".jsx")),
    "text/css": ("document", (".css",)),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("document", (".docx",)),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ("document", (".xlsx",)),
    "application/zip": ("archive", (".zip",)),
    "application/x-zip-compressed": ("archive", (".zip",)),
}

EXTENSION_MEDIA_TYPES: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".zip": "application/zip",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".xml": "application/xml",
    ".html": "text/html",
    ".htm": "text/html",
    ".css": "text/css",
    ".js": "application/javascript",
    ".jsx": "text/javascript",
    ".txt": "text/plain",
    ".log": "text/plain",
    ".py": "text/plain",
    ".ts": "text/plain",
    ".tsx": "text/plain",
    ".yml": "text/plain",
    ".yaml": "text/plain",
    ".sql": "text/plain",
    ".sh": "text/plain",
}


PLAN_POLICIES: dict[str, dict[str, int]] = {
    "astra_free": {"max_files": 1, "image_max_bytes": 204_800, "document_max_bytes": 2_097_152},
    "astra_pro": {"max_files": 5, "image_max_bytes": 10_485_760, "document_max_bytes": 10_485_760},
    "astra_max": {"max_files": 10, "image_max_bytes": 26_214_400, "document_max_bytes": 26_214_400},
}


class AstraAttachmentError(RuntimeError):
    pass


@dataclass(frozen=True)
class AttachmentPolicy:
    plan_code: str
    max_files_per_message: int
    image_max_bytes: int
    document_max_bytes: int
    ttl_minutes: int


def utc_now() -> datetime:
    return datetime.now(UTC)


def current_plan_code(db: Session, tenant_id: str) -> str:
    value = db.scalar(
        select(SubscriptionPlan.code)
        .join(TenantSubscription, TenantSubscription.plan_id == SubscriptionPlan.id)
        .where(
            TenantSubscription.tenant_id == tenant_id,
            TenantSubscription.status.in_(["active", "trialing"]),
        )
        .order_by(TenantSubscription.created_at.desc())
    )
    return str(value or "astra_free")


def attachment_policy(db: Session, tenant_id: str) -> AttachmentPolicy:
    plan_code = current_plan_code(db, tenant_id)
    values = PLAN_POLICIES.get(plan_code, PLAN_POLICIES["astra_free"])
    return AttachmentPolicy(
        plan_code=plan_code,
        max_files_per_message=values["max_files"],
        image_max_bytes=values["image_max_bytes"],
        document_max_bytes=values["document_max_bytes"],
        ttl_minutes=get_settings().astra_attachment_ttl_minutes,
    )


def _safe_filename(value: str) -> str:
    name = Path(value or "attachment").name.replace("\\", "_").strip()[:220]
    return name or "attachment"


def normalize_attachment_media_type(filename: str, media_type: str) -> str:
    normalized = (media_type or "").split(";", 1)[0].strip().lower()
    if normalized in ALLOWED_TYPES:
        return normalized
    safe_name = _safe_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    inferred = EXTENSION_MEDIA_TYPES.get(suffix)
    if inferred:
        return inferred
    if safe_name.lower() in {"dockerfile", "makefile", "readme", ".env"}:
        return "text/plain"
    return normalized or "application/octet-stream"


def _xml_text(data: bytes) -> str:
    root = ET.fromstring(data)
    return " ".join(text.strip() for text in root.itertext() if text and text.strip())


def _safe_archive_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = archive.infolist()
    if len(members) > 500:
        raise AstraAttachmentError("Archive contains too many files")
    total_uncompressed = 0
    for item in members:
        path = Path(item.filename)
        if path.is_absolute() or ".." in path.parts:
            raise AstraAttachmentError("Archive contains an unsafe file path")
        if item.flag_bits & 0x1:
            raise AstraAttachmentError("Password-protected archives are not supported")
        total_uncompressed += int(item.file_size or 0)
        if item.file_size > 1_048_576 and item.compress_size > 0 and item.file_size / item.compress_size > 200:
            raise AstraAttachmentError("Archive compression ratio is unsafe")
    if total_uncompressed > 52_428_800:
        raise AstraAttachmentError("Archive expands beyond the safe inspection limit")
    return members


def _docx_text(data: bytes) -> str:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        _safe_archive_members(archive)
        return _xml_text(archive.read("word/document.xml"))


def _xlsx_text(data: bytes) -> str:
    with zipfile.ZipFile(BytesIO(data)) as archive:
        members = _safe_archive_members(archive)
        names = {item.filename for item in members}
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            for item in root:
                shared.append(" ".join(text.strip() for text in item.itertext() if text and text.strip()))
        rows: list[str] = []
        for name in sorted(value for value in names if value.startswith("xl/worksheets/sheet") and value.endswith(".xml"))[:50]:
            root = ET.fromstring(archive.read(name))
            rows.append(f"SHEET: {name}")
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                cells: list[str] = []
                for cell in row:
                    if not cell.tag.endswith("}c"):
                        continue
                    kind = cell.attrib.get("t")
                    value = next((child.text for child in cell if child.tag.endswith("}v")), "") or ""
                    if kind == "s" and value.isdigit() and int(value) < len(shared):
                        value = shared[int(value)]
                    cells.append(value)
                if cells:
                    rows.append(" | ".join(cells))
        return "\n".join(rows)


def _archive_text(data: bytes) -> str:
    text_extensions = {
        ".txt", ".md", ".markdown", ".csv", ".json", ".xml", ".html", ".htm", ".css",
        ".js", ".jsx", ".ts", ".tsx", ".py", ".java", ".php", ".rb", ".go", ".rs", ".sql",
        ".sh", ".bash", ".yml", ".yaml", ".toml", ".ini", ".env", ".dockerfile", ".vue", ".svelte",
    }
    parts: list[str] = []
    with zipfile.ZipFile(BytesIO(data)) as archive:
        members = _safe_archive_members(archive)
        files = [item for item in members if not item.is_dir()]
        parts.append("ARCHIVE FILE INVENTORY:\n" + "\n".join(item.filename for item in files))
        used = len(parts[0])
        for item in files:
            suffix = Path(item.filename).suffix.lower()
            name = Path(item.filename).name.lower()
            if suffix not in text_extensions and name not in {"dockerfile", "makefile", "readme"}:
                continue
            if item.file_size > 1_048_576:
                continue
            raw = archive.read(item)
            text = raw.decode("utf-8", errors="replace")
            remaining = max(0, get_settings().astra_attachment_extracted_text_max_chars - used)
            if not remaining:
                break
            block = f"\n\nFILE: {item.filename}\n{text[:remaining]}"
            parts.append(block)
            used += len(block)
    return "".join(parts)


def _pdf_image_inputs(data: bytes, *, filename: str, max_images: int = 8) -> list[dict[str, str]]:
    images: list[dict[str, str]] = []
    total_bytes = 0
    reader = PdfReader(BytesIO(data))
    for page_index, page in enumerate(reader.pages[:50], start=1):
        try:
            page_images = list(page.images)
        except Exception:
            continue
        for image_index, image in enumerate(page_images, start=1):
            raw = bytes(image.data)
            if not raw or len(raw) > 5_242_880 or total_bytes + len(raw) > 10_485_760:
                continue
            name = str(getattr(image, "name", "") or "").lower()
            if raw.startswith(b"\x89PNG\r\n\x1a\n") or name.endswith(".png"):
                media_type = "image/png"
            elif raw.startswith(b"\xff\xd8\xff") or name.endswith((".jpg", ".jpeg")):
                media_type = "image/jpeg"
            elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
                media_type = "image/webp"
            else:
                continue
            images.append({
                "media_type": media_type,
                "data_base64": base64.b64encode(raw).decode("ascii"),
                "filename": f"{filename} page {page_index} image {image_index}",
            })
            total_bytes += len(raw)
            if len(images) >= max_images:
                return images
    return images


def _extract_text(media_type: str, data: bytes) -> str:
    limit = get_settings().astra_attachment_extracted_text_max_chars
    if media_type == "application/pdf":
        reader = PdfReader(BytesIO(data))
        chunks = [(page.extract_text() or "").strip() for page in reader.pages[:500]]
        return "\n\n".join(chunk for chunk in chunks if chunk)[:limit]
    if media_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return _docx_text(data)[:limit]
    if media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        return _xlsx_text(data)[:limit]
    if media_type in {"application/zip", "application/x-zip-compressed"}:
        return _archive_text(data)[:limit]
    if media_type in {"application/xml", "text/xml"}:
        return _xml_text(data)[:limit]
    if media_type == "application/json":
        decoded = data.decode("utf-8", errors="replace")
        try:
            return json.dumps(json.loads(decoded), ensure_ascii=False, indent=2)[:limit]
        except json.JSONDecodeError:
            return decoded[:limit]
    if media_type == "text/html":
        decoded = data.decode("utf-8", errors="replace")
        return re.sub(r"<[^>]+>", " ", decoded)[:limit]
    if media_type.startswith("text/") or media_type in {"application/javascript"}:
        return data.decode("utf-8", errors="replace")[:limit]
    return ""


def _pdf_page_count(data: bytes) -> int:
    try:
        return len(PdfReader(BytesIO(data)).pages)
    except Exception as exc:
        raise AstraAttachmentError("The uploaded PDF could not be read safely") from exc


def _enforce_free_pdf_page_limit(*, plan_code: str, page_count: int) -> None:
    limit = get_settings().astra_free_max_pdf_pages
    if plan_code == "astra_free" and page_count > limit:
        raise AstraAttachmentError(
            f"Free Plan supports one small PDF of up to {limit} pages. "
            "Upgrade for larger PDFs and advanced document analysis."
        )


def _object_key(*, tenant_id: str, user_id: str, attachment_id: str, filename: str) -> str:
    safe = _safe_filename(filename)
    return normalize_key(f"tenants/{tenant_id}/astra-attachments/{user_id}/{attachment_id}/{safe}")


def create_attachment(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    filename: str,
    media_type: str,
    data: bytes,
) -> AstraAttachment:
    normalized_type = normalize_attachment_media_type(filename, media_type)
    if normalized_type not in ALLOWED_TYPES:
        raise AstraAttachmentError("Unsupported attachment type")
    kind, required_extensions = ALLOWED_TYPES[normalized_type]
    safe_name = _safe_filename(filename)
    if not safe_name.lower().endswith(required_extensions):
        raise AstraAttachmentError("File extension does not match the uploaded content type")
    if not data:
        raise AstraAttachmentError("Uploaded file is empty")

    policy = attachment_policy(db, tenant_id)
    active_pending = int(db.scalar(
        select(func.count()).select_from(AstraAttachment).where(
            AstraAttachment.tenant_id == tenant_id,
            AstraAttachment.user_id == user_id,
            AstraAttachment.expires_at > utc_now(),
            AstraAttachment.deleted_at.is_(None),
            AstraAttachment.status.in_(["ready", "consumed", "delete_pending"]),
        )
    ) or 0)
    active_cap = max(3, policy.max_files_per_message * 3)
    if active_pending >= active_cap:
        raise AstraAttachmentError(
            "Too many temporary attachments are active. Wait for automatic cleanup or remove an unused file."
        )
    max_bytes = policy.image_max_bytes if kind == "image" else policy.document_max_bytes
    pdf_page_count: int | None = None
    if normalized_type == "application/pdf":
        pdf_page_count = _pdf_page_count(data)
        _enforce_free_pdf_page_limit(plan_code=policy.plan_code, page_count=pdf_page_count)
    if len(data) > max_bytes:
        label = f"{max_bytes / 1_048_576:.1f} MB" if max_bytes >= 1_048_576 else f"{max_bytes // 1024} KB"
        raise AstraAttachmentError(f"{kind.title()} exceeds the {label} {policy.plan_code.replace('astra_', '').title()} plan limit")

    try:
        scan = scan_or_raise(data, filename=safe_name)
    except MalwareScanError as exc:
        raise AstraAttachmentError(str(exc)) from exc

    attachment_id = str(uuid4())
    storage = get_brain_storage()
    key = _object_key(tenant_id=tenant_id, user_id=user_id, attachment_id=attachment_id, filename=safe_name)
    try:
        stored = storage.put_bytes(key, data, content_type=normalized_type)
    except BrainStorageError as exc:
        raise AstraAttachmentError("Temporary attachment storage is unavailable") from exc

    try:
        extracted_text = _extract_text(normalized_type, data)
    except Exception as exc:
        try:
            storage.delete(stored.key)
        except Exception:
            pass
        raise AstraAttachmentError("The uploaded document could not be read safely") from exc

    item = AstraAttachment(
        id=attachment_id,
        tenant_id=tenant_id,
        user_id=user_id,
        original_filename=safe_name,
        content_type=normalized_type,
        attachment_kind=kind,
        byte_size=len(data),
        checksum=hashlib.sha256(data).hexdigest(),
        storage_backend=stored.backend,
        object_key=stored.key,
        status="ready",
        extracted_text=extracted_text,
        attachment_metadata={
            "malware_scan_engine": scan.engine,
            "temporary_binary": True,
            "extracted_text_characters": len(extracted_text),
            "pdf_page_count": pdf_page_count,
        },
        expires_at=utc_now() + timedelta(minutes=policy.ttl_minutes),
    )
    db.add(item)
    db.flush()
    return item


def load_turn_attachments(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    attachment_ids: list[str],
    document_context_max_chars: int = 3500,
) -> tuple[str, list[dict[str, str]], list[dict[str, Any]]]:
    unique_ids = list(dict.fromkeys(attachment_ids))
    if not unique_ids:
        return "", [], []
    policy = attachment_policy(db, tenant_id)
    if len(unique_ids) > policy.max_files_per_message:
        raise AstraAttachmentError(f"Your {policy.plan_code.replace('astra_', '').title()} plan allows {policy.max_files_per_message} attachment(s) per message")

    items = list(
        db.scalars(
            select(AstraAttachment).where(
                AstraAttachment.id.in_(unique_ids),
                AstraAttachment.tenant_id == tenant_id,
                AstraAttachment.user_id == user_id,
                AstraAttachment.deleted_at.is_(None),
            )
        ).all()
    )
    by_id = {item.id: item for item in items}
    if len(by_id) != len(unique_ids):
        raise AstraAttachmentError("One or more attachments are unavailable")

    now = utc_now()
    storage = get_brain_storage()
    text_parts: list[str] = []
    images: list[dict[str, str]] = []
    metadata: list[dict[str, Any]] = []
    used_chars = 0
    for attachment_id in unique_ids:
        item = by_id[attachment_id]
        if item.expires_at <= now or item.status == "deleted":
            raise AstraAttachmentError(f"Attachment {item.original_filename} has expired; upload it again")
        if item.conversation_id and item.conversation_id != conversation_id:
            raise AstraAttachmentError("Attachment already belongs to another conversation")
        item.conversation_id = conversation_id
        item.status = "consumed"
        if item.attachment_kind == "image":
            try:
                raw = storage.get_bytes(item.object_key)
            except BrainStorageError as exc:
                raise AstraAttachmentError(f"Image {item.original_filename} is no longer available") from exc
            images.append({
                "media_type": item.content_type,
                "data_base64": base64.b64encode(raw).decode("ascii"),
                "filename": item.original_filename,
            })
        else:
            if item.extracted_text:
                remaining = max(0, document_context_max_chars - used_chars)
                if remaining:
                    excerpt = item.extracted_text[:remaining]
                    text_parts.append(f"FILE: {item.original_filename}\n{excerpt}")
                    used_chars += len(excerpt)
            if item.content_type == "application/pdf":
                try:
                    raw = storage.get_bytes(item.object_key)
                    images.extend(_pdf_image_inputs(raw, filename=item.original_filename))
                except Exception:
                    # Text extraction remains usable even when embedded PDF images cannot be decoded.
                    pass
        metadata.append({
            "id": item.id,
            "filename": item.original_filename,
            "content_type": item.content_type,
            "kind": item.attachment_kind,
            "expires_at": item.expires_at.isoformat(),
            "temporary_binary": True,
        })
    return "\n\n".join(text_parts), images, metadata

def peek_turn_attachment_facts(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    attachment_ids: list[str],
) -> list[dict[str, Any]]:
    """
    Return structural facts about current attachments without reading binaries,
    extracted contents, filenames into the semantic router, or mutating records.

    These facts describe what kind of evidence is present. They are not
    authority for user intent and never reveal attachment contents.
    """

    unique_ids = list(
        dict.fromkeys(
            attachment_ids
        )
    )

    if not unique_ids:
        return []

    policy = attachment_policy(
        db,
        tenant_id,
    )

    if (
        len(unique_ids)
        > policy.max_files_per_message
    ):
        raise AstraAttachmentError(
            f"Your {policy.plan_code.replace('astra_', '').title()} "
            f"plan allows {policy.max_files_per_message} attachment(s) per message"
        )

    items = list(
        db.scalars(
            select(
                AstraAttachment
            ).where(
                AstraAttachment.id.in_(
                    unique_ids
                ),
                AstraAttachment.tenant_id
                == tenant_id,
                AstraAttachment.user_id
                == user_id,
                AstraAttachment.deleted_at.is_(
                    None
                ),
            )
        ).all()
    )

    by_id = {
        item.id: item
        for item in items
    }

    if len(by_id) != len(
        unique_ids
    ):
        raise AstraAttachmentError(
            "One or more attachments are unavailable"
        )

    now = utc_now()

    facts: list[
        dict[str, Any]
    ] = []

    for attachment_id in unique_ids:
        item = by_id[
            attachment_id
        ]

        if (
            item.expires_at <= now
            or item.status == "deleted"
        ):
            raise AstraAttachmentError(
                "One or more attachments have expired; upload them again"
            )

        if (
            item.conversation_id
            and item.conversation_id
            != conversation_id
        ):
            raise AstraAttachmentError(
                "Attachment already belongs to another conversation"
            )

        facts.append({
            "id": item.id,
            "kind": item.attachment_kind,
            "content_type": item.content_type,
            "byte_size": int(
                item.byte_size
                or 0
            ),
            "current_upload": True,
        })

    return facts


def delete_attachment(db: Session, item: AstraAttachment) -> None:
    if item.deleted_at is None:
        try:
            get_brain_storage().delete(item.object_key)
        except Exception:
            # Keep fail-safe deletion state retryable if storage is temporarily unavailable.
            item.status = "delete_pending"
            return
        item.status = "deleted"
        item.deleted_at = utc_now()
        metadata = dict(item.attachment_metadata or {})
        metadata["binary_deleted"] = True
        item.attachment_metadata = metadata


def cleanup_expired_astra_attachments(db: Session, limit: int = 100) -> int:
    items = list(
        db.scalars(
            select(AstraAttachment)
            .where(
                AstraAttachment.expires_at <= utc_now(),
                AstraAttachment.deleted_at.is_(None),
            )
            .order_by(AstraAttachment.expires_at.asc())
            .limit(limit)
        ).all()
    )
    for item in items:
        delete_attachment(db, item)
    if items:
        db.commit()
    return len(items)
