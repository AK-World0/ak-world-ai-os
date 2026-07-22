from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.services.astra_attachments import ALLOWED_TYPES


GOOGLE_NATIVE_EXPORTS: dict[str, tuple[str, str]] = {
    "application/vnd.google-apps.document": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.presentation": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.drawing": ("application/pdf", ".pdf"),
    "application/vnd.google-apps.spreadsheet": ("text/csv", ".csv"),
}


class GoogleDriveImportError(RuntimeError):
    pass


@dataclass(frozen=True)
class GoogleDriveDownload:
    filename: str
    media_type: str
    data: bytes
    metadata: dict[str, Any]


def _safe_filename(value: str, required_extensions: tuple[str, ...]) -> str:
    name = Path(value or "Google Drive file").name.replace("\\", "_").strip()[:200]
    if not name:
        name = "Google Drive file"
    lower = name.lower()
    if not lower.endswith(required_extensions):
        name = f"{name}{required_extensions[0]}"
    return name[:220]


def _error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"Google Drive returned HTTP {response.status_code}"
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or f"Google Drive returned HTTP {response.status_code}")[:300]
    return f"Google Drive returned HTTP {response.status_code}"


def _read_limited(response: httpx.Response, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise GoogleDriveImportError("Selected Google Drive file exceeds your Astra plan attachment limit")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise GoogleDriveImportError("Selected Google Drive file is empty")
    return data


def download_google_drive_file(
    *,
    access_token: str,
    file_id: str,
    requested_name: str,
    requested_mime_type: str,
    resource_key: str | None,
    image_max_bytes: int,
    document_max_bytes: int,
) -> GoogleDriveDownload:
    settings = get_settings()
    if not settings.astra_google_drive_enabled:
        raise GoogleDriveImportError("Google Drive is not enabled for Astra AI")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,240}", file_id):
        raise GoogleDriveImportError("Google Drive returned an invalid file identifier")
    if image_max_bytes < 1 or document_max_bytes < 1:
        raise GoogleDriveImportError("Attachment size policy is unavailable")

    base = settings.astra_google_drive_api_base_url.rstrip("/")
    headers = {"Authorization": f"Bearer {access_token.strip()}"}
    if resource_key:
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,512}", resource_key):
            raise GoogleDriveImportError("Google Drive returned an invalid resource key")
        headers["X-Goog-Drive-Resource-Keys"] = f"{file_id}/{resource_key}"
    timeout = httpx.Timeout(settings.astra_google_drive_request_timeout_seconds)
    quoted_id = quote(file_id, safe="")
    metadata_url = f"{base}/files/{quoted_id}"

    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            metadata_response = client.get(
                metadata_url,
                headers=headers,
                params={
                    "fields": "id,name,mimeType,size,trashed,resourceKey",
                    "supportsAllDrives": "true",
                },
            )
            if metadata_response.is_error:
                raise GoogleDriveImportError(_error_detail(metadata_response))
            metadata = metadata_response.json()
            if not isinstance(metadata, dict):
                raise GoogleDriveImportError("Google Drive returned invalid file metadata")
            if metadata.get("trashed") is True:
                raise GoogleDriveImportError("The selected Google Drive file is in Trash")

            actual_mime = str(metadata.get("mimeType") or requested_mime_type or "").split(";", 1)[0].strip().lower()
            actual_name = str(metadata.get("name") or requested_name or "Google Drive file")
            reported_size = int(metadata.get("size") or 0)

            if actual_mime in GOOGLE_NATIVE_EXPORTS:
                media_type, extension = GOOGLE_NATIVE_EXPORTS[actual_mime]
                download_url = f"{base}/files/{quoted_id}/export"
                params = {"mimeType": media_type}
                extensions = (extension,)
                exported = True
            else:
                if actual_mime not in ALLOWED_TYPES:
                    raise GoogleDriveImportError(
                        "This Google Drive file type is not supported. Choose an image, PDF, text, Markdown, CSV, JSON, Google Doc, Sheet, or Slides file."
                    )
                media_type = actual_mime
                extensions = ALLOWED_TYPES[media_type][1]
                download_url = metadata_url
                params = {"alt": "media", "supportsAllDrives": "true"}
                exported = False

            kind = ALLOWED_TYPES[media_type][0]
            max_bytes = image_max_bytes if kind == "image" else document_max_bytes
            if not exported and reported_size and reported_size > max_bytes:
                raise GoogleDriveImportError("Selected Google Drive file exceeds your Astra plan attachment limit")

            with client.stream("GET", download_url, headers=headers, params=params) as response:
                if response.is_error:
                    raise GoogleDriveImportError(_error_detail(response))
                data = _read_limited(response, max_bytes)
    except GoogleDriveImportError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise GoogleDriveImportError("Google Drive could not deliver the selected file. Reconnect Drive and try again.") from exc

    filename = _safe_filename(actual_name, extensions)
    return GoogleDriveDownload(
        filename=filename,
        media_type=media_type,
        data=data,
        metadata={
            "google_drive_file_id": file_id,
            "google_drive_source_mime_type": actual_mime,
            "google_drive_exported": exported,
            "google_drive_resource_key_present": bool(resource_key or metadata.get("resourceKey")),
            "oauth_token_persisted": False,
        },
    )
