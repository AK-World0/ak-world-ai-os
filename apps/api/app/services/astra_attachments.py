from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from typing import Any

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
    "text/plain": ("document", (".txt",)),
    "text/markdown": ("document", (".md", ".markdown")),
    "text/csv": ("document", (".csv",)),
    "application/json": ("document", (".json",)),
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


def _extract_text(media_type: str, data: bytes) -> str:
    if media_type == "application/pdf":
        reader = PdfReader(BytesIO(data))
        chunks = [(page.extract_text() or "").strip() for page in reader.pages[:80]]
        return "\n\n".join(chunk for chunk in chunks if chunk)[:50_000]
    if media_type.startswith("text/") or media_type == "application/json":
        return data.decode("utf-8", errors="replace")[:50_000]
    return ""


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
    normalized_type = media_type.split(";", 1)[0].strip().lower()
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
        attachment_metadata={"malware_scan_engine": scan.engine, "temporary_binary": True},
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
        elif item.extracted_text:
            remaining = max(0, document_context_max_chars - used_chars)
            if remaining:
                excerpt = item.extracted_text[:remaining]
                text_parts.append(f"FILE: {item.original_filename}\n{excerpt}")
                used_chars += len(excerpt)
        metadata.append({
            "id": item.id,
            "filename": item.original_filename,
            "content_type": item.content_type,
            "kind": item.attachment_kind,
            "expires_at": item.expires_at.isoformat(),
            "temporary_binary": True,
        })
    return "\n\n".join(text_parts), images, metadata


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
