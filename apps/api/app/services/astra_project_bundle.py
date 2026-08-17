from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AstraAttachment
from app.services.brain_storage import BrainStorageError, get_brain_storage, normalize_key
from app.services.astra_web import extract_urls


class AstraProjectBundleError(RuntimeError):
    pass


@dataclass(frozen=True)
class GeneratedProjectBundle:
    attachment: AstraAttachment
    project_name: str
    file_count: int
    source_url: str
    asset_kind: str = "website_source_zip"

    def public_metadata(self) -> dict[str, Any]:
        return {
            "id": self.attachment.id,
            "filename": self.attachment.original_filename,
            "content_type": self.attachment.content_type,
            "asset_kind": self.asset_kind,
            "file_count": self.file_count,
            "download_ttl_minutes": GENERATED_PROJECT_ASSET_TTL_MINUTES,
            "source_url": self.source_url,
            "download_path": f"generated-assets/{self.attachment.id}?download=1",
            "expires_at": self.attachment.expires_at.isoformat(),
        }


def utc_now() -> datetime:
    return datetime.now(UTC)


_REFERENCE_TERMS = re.compile(
    r"\b(?:same|similar|reference|inspired|like this|is tarah|isi tarah|same look|same design|"
    r"same layout|same style|same jaisi|same jesi|same jesa|same jaisa|copy jaisi|"
    r"bilkul is tarah|exact look|hoo bahoo|hu bahu|jaisi|jesi|jaisa|jesa)\b",
    re.IGNORECASE,
)
_BUILD_TERMS = re.compile(
    r"\b(?:build|create|make|generate|develop|implement|code|banao|bnao|bana\s+do|banado|bnado|"
    r"tayyar\s+karo|tayyar\s+kar\s+do|complete\s+bana(?:o|do|kar)|poori\s+website\s+bana(?:o|do|kar))\b",
    re.IGNORECASE,
)
_IDEA_ONLY_TERMS = re.compile(
    r"\b(?:idea|ideas|suggest|suggestion|concept|inspiration|options?|examples?|feature\s+ideas?)\b",
    re.IGNORECASE,
)
GENERATED_PROJECT_ASSET_TTL_MINUTES = 5
_SOURCE_PACKAGE_TERMS = re.compile(
    r"\b(?:complete|full|production[- ]ready|project files?|source files?|codebase|repository|repo|zip|download|"
    r"saara code|poora project|poori website|complete bana(?:o|do|kar))\b",
    re.IGNORECASE,
)


def is_reference_website_bundle_request(text: str, *, plan_code: str) -> bool:
    if plan_code == "astra_free":
        return False
    value = " ".join((text or "").split())
    urls = extract_urls(value)
    if not urls:
        return False
    return bool(_REFERENCE_TERMS.search(value) and _BUILD_TERMS.search(value))


def is_source_project_bundle_request(text: str, *, plan_code: str, capability: str) -> bool:
    if plan_code == "astra_free" or capability not in {"website_builder", "software_builder"}:
        return False
    value = " ".join((text or "").split())
    explicit_build = bool(_BUILD_TERMS.search(value))
    if _IDEA_ONLY_TERMS.search(value) and not explicit_build:
        return False
    if not explicit_build and capability != "software_builder":
        return False
    return bool(_SOURCE_PACKAGE_TERMS.search(value))


def project_source_bundle_instruction(language: str, *, capability: str) -> str:
    visible_language = {
        "roman_ur": "Use the user's requested language for visible copy and README guidance.",
        "ur": "Use clear Urdu for visible copy when appropriate, while keeping code identifiers conventional.",
        "hi": "Use clear Hindi for visible copy when appropriate, while keeping code identifiers conventional.",
        "en": "Use professional English for visible copy and README guidance unless the user requests another language.",
    }.get(language, "Use the language requested by the user for visible copy and README guidance.")
    role = "website/app" if capability == "website_builder" else "software project"
    return (
        f"Create a complete editable {role} source package that directly satisfies the user's request. "
        "Choose a coherent minimal production-appropriate stack from the request and existing context; do not invent external services, credentials, successful deployment or tests that were not actually run. "
        "All generated files must be mutually consistent, complete, and safe to edit. Include README.md with setup, validation and deployment guidance. "
        "Keep the package within 20 files and avoid large binary/base64 assets. "
        + visible_language
        + " OUTPUT FORMAT IS STRICT. Return only this protocol, with no commentary before or after it:\n"
        "ASTRA_PROJECT_MANIFEST\n"
        "NAME: short-project-name\n"
        "SUMMARY: one-line summary\n"
        "ASTRA_FILE: relative/path.ext\n"
        "ASTRA_CONTENT_BEGIN\n"
        "<complete file content>\n"
        "ASTRA_CONTENT_END\n"
        "ASTRA_FILE_END\n"
        "Repeat ASTRA_FILE blocks for every required file, including README.md.\n"
        "ASTRA_PROJECT_END"
    )


def project_bundle_instruction(language: str) -> str:
    visible_language = {
        "roman_ur": "Use the user's requested language for visible website copy; when no language is specified, use natural Roman Urdu only if the user's request is Roman Urdu.",
        "ur": "Use clear Urdu for visible website copy unless the user requests another language.",
        "hi": "Use clear Hindi for visible website copy unless the user requests another language.",
        "en": "Use professional English for visible website copy unless the user requests another language.",
    }.get(language, "Use the language requested by the user for visible website copy.")
    return (
        "Create a complete, editable, responsive static website source package from the supplied public reference website evidence. "
        "Match the reference's visual direction, page hierarchy, spacing rhythm, section order, responsiveness and relevant interaction patterns, "
        "but write original source code and original copy. Do not copy proprietary source code, protected logos, trademarks, photographs, private content, "
        "tracking scripts, credentials or third-party copyrighted assets. Use user-supplied/authorised assets when provided; otherwise use safe CSS shapes, "
        "gradients and clearly labelled replaceable placeholders. Do not deploy or publish anything. "
        "The package must work by opening index.html and must not require a build step. Include at minimum index.html, assets/styles.css, assets/app.js and README.md. "
        "Create additional HTML pages only when the reference evidence clearly supports them. All internal links, mobile navigation, forms' client-side validation, "
        "buttons and responsive layouts must work. Keep the project within 20 files and avoid large base64 assets. "
        + visible_language
        + " OUTPUT FORMAT IS STRICT. Return only this protocol, with no commentary before or after it:\n"
        "ASTRA_PROJECT_MANIFEST\n"
        "NAME: short-project-name\n"
        "SUMMARY: one-line summary\n"
        "ASTRA_FILE: index.html\n"
        "ASTRA_CONTENT_BEGIN\n"
        "<complete file content>\n"
        "ASTRA_CONTENT_END\n"
        "ASTRA_FILE_END\n"
        "ASTRA_FILE: assets/styles.css\n"
        "ASTRA_CONTENT_BEGIN\n"
        "<complete file content>\n"
        "ASTRA_CONTENT_END\n"
        "ASTRA_FILE_END\n"
        "ASTRA_FILE: assets/app.js\n"
        "ASTRA_CONTENT_BEGIN\n"
        "<complete file content>\n"
        "ASTRA_CONTENT_END\n"
        "ASTRA_FILE_END\n"
        "ASTRA_FILE: README.md\n"
        "ASTRA_CONTENT_BEGIN\n"
        "<complete setup, edit and deployment instructions>\n"
        "ASTRA_CONTENT_END\n"
        "ASTRA_FILE_END\n"
        "ASTRA_PROJECT_END"
    )


def _safe_project_name(value: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9_-]+", "-", (value or "").strip()).strip("-_").lower()
    return (name or "astra-website")[:60]


def _safe_relative_path(value: str) -> str:
    raw = (value or "").strip().replace("\\", "/")
    path = PurePosixPath(raw)
    if not raw or raw.startswith("/") or path.is_absolute() or ".." in path.parts:
        raise AstraProjectBundleError("Generated website contained an unsafe file path")
    if len(path.parts) > 8 or len(raw) > 180:
        raise AstraProjectBundleError("Generated website file path was too deep or too long")
    if any(part in {"", ".", ".git", "node_modules", "__pycache__"} for part in path.parts):
        raise AstraProjectBundleError("Generated website contained a disallowed file path")
    return str(path)

_INCOMPLETE_SOURCE_MARKERS = (
    "<complete file content>",
    "<your code here>",
    "implementation goes here",
    "rest of code here",
)


class _BundleHTMLInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ids: set[str] = set()
        self.references: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {str(key).lower(): value for key, value in attrs}
        element_id = str(attributes.get("id") or "").strip()
        if element_id:
            self.ids.add(element_id)
        for key in ("href", "src"):
            raw = str(attributes.get(key) or "").strip()
            if raw:
                self.references.append((tag.lower(), raw))


def _decode_bundle_text(path: str, payload: bytes) -> str:
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AstraProjectBundleError(f"Generated project contained non-text content: {path}") from exc
    if "\x00" in text:
        raise AstraProjectBundleError(f"Generated project contained binary content: {path}")
    if not text.strip():
        raise AstraProjectBundleError(f"Generated project contained an empty file: {path}")
    lowered = text.casefold()
    if any(marker in lowered for marker in _INCOMPLETE_SOURCE_MARKERS):
        raise AstraProjectBundleError(f"Generated project contained an incomplete placeholder: {path}")
    return text


def _local_reference_target(current_path: str, reference: str) -> str | None:
    raw = unquote((reference or "").strip())
    if not raw or raw.startswith("#"):
        return None
    parsed = urlparse(raw)
    if parsed.scheme or parsed.netloc or raw.startswith("//"):
        return None
    path = parsed.path
    if not path:
        return None
    directory_reference = path.endswith("/")
    if path.startswith("/"):
        normalized = path.lstrip("/")
    else:
        normalized = str(PurePosixPath(current_path).parent / path)
    normalized = str(PurePosixPath(normalized))
    if normalized in {"", "."}:
        normalized = "index.html"
    elif directory_reference:
        normalized = str(PurePosixPath(normalized) / "index.html")
    return _safe_relative_path(normalized)


def _validate_html_references(files: dict[str, bytes]) -> dict[str, Any]:
    available = {path.casefold(): path for path in files}
    html_files = [path for path in files if PurePosixPath(path).suffix.casefold() in {".html", ".htm"}]
    checked_refs = 0
    anchor_refs = 0
    for path in html_files:
        text = _decode_bundle_text(path, files[path])
        parser = _BundleHTMLInspector()
        try:
            parser.feed(text)
        except Exception as exc:
            raise AstraProjectBundleError(f"Generated HTML could not be parsed safely: {path}") from exc
        for _tag, reference in parser.references:
            if reference.startswith("#"):
                anchor = reference[1:].strip()
                if anchor and anchor not in parser.ids:
                    raise AstraProjectBundleError(
                        f"Generated website contained a broken in-page anchor in {path}: #{anchor}"
                    )
                anchor_refs += 1
                continue
            target = _local_reference_target(path, reference)
            if target is None:
                continue
            checked_refs += 1
            if target.casefold() not in available:
                raise AstraProjectBundleError(
                    f"Generated website referenced a missing local file from {path}: {target}"
                )
    return {
        "html_files_checked": len(html_files),
        "local_references_checked": checked_refs,
        "anchors_checked": anchor_refs,
    }


def _validate_javascript_syntax(files: dict[str, bytes]) -> dict[str, Any]:
    node = shutil.which("node")
    candidates = [
        path for path in files
        if PurePosixPath(path).suffix.casefold() in {".js", ".mjs", ".cjs"}
    ]
    if not candidates:
        return {"javascript_files_checked": 0, "node_syntax_runtime": bool(node)}
    if not node:
        return {"javascript_files_checked": 0, "node_syntax_runtime": False}

    checked = 0
    with tempfile.TemporaryDirectory(prefix="astra-js-check-") as temp:
        temp_dir = Path(temp)
        for index, path in enumerate(candidates, start=1):
            source = _decode_bundle_text(path, files[path])
            target = temp_dir / f"source-{index}{PurePosixPath(path).suffix}"
            target.write_text(source, encoding="utf-8")
            try:
                completed = subprocess.run(
                    [node, "--check", str(target)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    check=False,
                    timeout=8,
                    text=True,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise AstraProjectBundleError(
                    f"Generated JavaScript syntax validation could not complete: {path}"
                ) from exc
            if completed.returncode != 0:
                detail = (completed.stderr or "").strip().splitlines()[-1:] or ["syntax error"]
                raise AstraProjectBundleError(
                    f"Generated JavaScript did not pass syntax validation: {path}: {detail[0][:220]}"
                )
            checked += 1
    return {"javascript_files_checked": checked, "node_syntax_runtime": True}


_RENDER_SCRIPT_RE = re.compile(r"(?is)<script\b[^>]*>.*?</script\s*>")
_RENDER_EMBED_RE = re.compile(r"(?is)<(?:iframe|object|embed)\b[^>]*>.*?</(?:iframe|object|embed)\s*>")
_RENDER_META_REFRESH_RE = re.compile(r"(?is)<meta\b[^>]*http-equiv\s*=\s*[\"']?refresh[\"']?[^>]*>")
_RENDER_EVENT_ATTR_RE = re.compile(r"""(?is)\s+on[a-z0-9_-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""")


def _safe_static_render_validation(files: dict[str, bytes]) -> dict[str, Any]:
    chromium = shutil.which("chromium-headless-shell")
    index_key = next((path for path in files if path.casefold() == "index.html"), None)
    if index_key is None:
        return {
            "status": "not_applicable",
            "reason": "index.html not present",
            "javascript_executed": False,
            "network_access": False,
        }
    if chromium is None:
        raise AstraProjectBundleError("Static website visual validation runtime is unavailable")

    with tempfile.TemporaryDirectory(prefix="astra-static-render-") as temp:
        root = Path(temp)
        for path, payload in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)

        html = _decode_bundle_text(index_key, files[index_key])
        sanitized = _RENDER_SCRIPT_RE.sub("", html)
        sanitized = _RENDER_EMBED_RE.sub("", sanitized)
        sanitized = _RENDER_META_REFRESH_RE.sub("", sanitized)
        sanitized = _RENDER_EVENT_ATTR_RE.sub("", sanitized)
        smoke_path = root / "astra-render-smoke.html"
        smoke_path.write_text(sanitized, encoding="utf-8")
        screenshot = root / "astra-render-smoke.png"
        profile_dir = root / "chromium-profile"
        profile_dir.mkdir(parents=True, exist_ok=True)
        command = [
            chromium,
            "--headless",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--disable-crashpad-for-testing",
            f"--user-data-dir={profile_dir}",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-default-apps",
            "--disable-extensions",
            "--disable-sync",
            "--hide-scrollbars",
            "--no-first-run",
            "--no-default-browser-check",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--window-size=1365,900",
            f"--screenshot={screenshot}",
            smoke_path.resolve().as_uri(),
        ]
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
                timeout=20,
                text=True,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AstraProjectBundleError("Static website visual validation timed out or could not start") from exc
        if completed.returncode != 0 or not screenshot.exists() or screenshot.stat().st_size < 1000:
            detail = (completed.stderr or "").strip().splitlines()[-1:] or ["unknown renderer error"]
            raise AstraProjectBundleError(
                f"Generated website did not pass safe static visual validation: {detail[0][:220]}"
            )
        return {
            "status": "passed",
            "screenshot_bytes": screenshot.stat().st_size,
            "javascript_executed": False,
            "network_access": False,
            "viewport": "1365x900",
        }


def _validate_reference_website_files(files: dict[str, bytes]) -> dict[str, Any]:
    validation: dict[str, Any] = {
        "file_count": len(files),
        "nonempty_files_checked": 0,
        "json_files_checked": 0,
    }
    for path, payload in files.items():
        text = _decode_bundle_text(path, payload)
        validation["nonempty_files_checked"] += 1
        if PurePosixPath(path).suffix.casefold() == ".json":
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise AstraProjectBundleError(f"Generated JSON file was invalid: {path}") from exc
            if not isinstance(parsed, (dict, list)):
                raise AstraProjectBundleError(f"Generated JSON file used an unsupported top-level type: {path}")
            validation["json_files_checked"] += 1

    validation.update(_validate_html_references(files))
    validation.update(_validate_javascript_syntax(files))
    validation["safe_static_render"] = _safe_static_render_validation(files)
    return validation




def parse_project_bundle(raw: str) -> tuple[str, str, dict[str, bytes]]:
    text = (raw or "").strip()
    if "ASTRA_PROJECT_MANIFEST" not in text or "ASTRA_PROJECT_END" not in text:
        raise AstraProjectBundleError("Website package response was incomplete")
    name_match = re.search(r"(?m)^NAME:\s*(.+?)\s*$", text)
    summary_match = re.search(r"(?m)^SUMMARY:\s*(.+?)\s*$", text)
    project_name = _safe_project_name(name_match.group(1) if name_match else "astra-website")
    summary = " ".join((summary_match.group(1) if summary_match else "Astra generated website source package").split())[:300]

    pattern = re.compile(
        r"(?ms)^ASTRA_FILE:\s*(?P<path>[^\r\n]+)\r?\n"
        r"ASTRA_CONTENT_BEGIN\r?\n(?P<content>.*?)\r?\nASTRA_CONTENT_END\r?\n"
        r"ASTRA_FILE_END\s*$"
    )
    files: dict[str, bytes] = {}
    for match in pattern.finditer(text):
        path = _safe_relative_path(match.group("path"))
        if path in files:
            raise AstraProjectBundleError(f"Generated website repeated the file path: {path}")
        payload = match.group("content").replace("\r\n", "\n").encode("utf-8")
        if len(payload) > 700_000:
            raise AstraProjectBundleError(f"Generated website file was too large: {path}")
        files[path] = payload

    if not files:
        raise AstraProjectBundleError("Website package did not contain any complete files")
    lowered = {path.lower() for path in files}
    if "index.html" not in lowered:
        raise AstraProjectBundleError("Website package did not include index.html")
    if not any(path.endswith(".css") for path in lowered):
        raise AstraProjectBundleError("Website package did not include a CSS file")
    if len(files) > 20:
        raise AstraProjectBundleError("Website package exceeded the safe file-count limit")
    return project_name, summary, files


def _zip_project(
    *,
    project_name: str,
    summary: str,
    files: dict[str, bytes],
    source_url: str,
    max_bytes: int,
) -> bytes:
    output = io.BytesIO()
    root = _safe_project_name(project_name)
    build_info = (
        "Generated by Astra AI for an authorised user request.\n"
        f"Reference URL: {source_url}\n"
        f"Summary: {summary}\n"
        "The package contains original editable source code. Review and replace any placeholders before production use.\n"
    ).encode("utf-8")
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
        for path in sorted(files):
            archive.writestr(f"{root}/{path}", files[path])
        archive.writestr(f"{root}/ASTRA_BUILD_INFO.txt", build_info)
    payload = output.getvalue()
    if len(payload) > max_bytes:
        raise AstraProjectBundleError("Generated website ZIP exceeded the safe package-size limit")
    return payload


def create_project_bundle_asset(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    raw_answer: str,
    request_text: str,
) -> GeneratedProjectBundle:
    settings = get_settings()
    urls = extract_urls(request_text)
    if not urls:
        raise AstraProjectBundleError("A public reference website URL is required")
    source_url = urls[0]
    parsed = urlparse(source_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise AstraProjectBundleError("The reference website URL was invalid")

    project_name, summary, files = parse_project_bundle(raw_answer)
    validation = _validate_reference_website_files(files)
    payload = _zip_project(
        project_name=project_name,
        summary=summary,
        files=files,
        source_url=source_url,
        max_bytes=settings.builder_max_artifact_bytes,
    )

    attachment_id = str(uuid4())
    filename = f"{project_name}-{attachment_id[:8]}.zip"
    object_key = normalize_key(
        f"tenants/{tenant_id}/astra-generated/{user_id}/{attachment_id}/{filename}"
    )
    try:
        stored = get_brain_storage().put_bytes(
            object_key,
            payload,
            content_type="application/zip",
        )
    except BrainStorageError as exc:
        raise AstraProjectBundleError("The generated website ZIP could not be stored safely") from exc

    item = AstraAttachment(
        id=attachment_id,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
        original_filename=filename,
        content_type="application/zip",
        attachment_kind="archive",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        storage_backend=stored.backend,
        object_key=stored.key,
        status="generated",
        extracted_text="",
        attachment_metadata={
            "generated_by_astra": True,
            "asset_kind": "website_source_zip",
            "source_url": source_url,
            "project_name": project_name,
            "file_count": len(files),
            "temporary_binary": True,
            "original_source_code_copied": False,
            "automatic_deployment_performed": False,
            "runtime_validation_claimed": False,
            "package_integrity_validation": "passed",
            "package_integrity_validation_summary": validation,
            "safe_static_visual_validation": validation.get("safe_static_render", {}).get("status"),
            "javascript_executed_during_validation": False,
            "network_access_during_validation": False,
        },
        expires_at=utc_now() + timedelta(minutes=GENERATED_PROJECT_ASSET_TTL_MINUTES),
    )
    db.add(item)
    db.flush()
    return GeneratedProjectBundle(
        attachment=item,
        project_name=project_name,
        file_count=len(files),
        source_url=source_url,
    )


def parse_source_project_bundle(raw: str) -> tuple[str, str, dict[str, bytes]]:
    text = (raw or "").strip()
    if "ASTRA_PROJECT_MANIFEST" not in text or "ASTRA_PROJECT_END" not in text:
        raise AstraProjectBundleError("Source project package response was incomplete")
    name_match = re.search(r"(?m)^NAME:\s*(.+?)\s*$", text)
    summary_match = re.search(r"(?m)^SUMMARY:\s*(.+?)\s*$", text)
    project_name = _safe_project_name(name_match.group(1) if name_match else "astra-project")
    summary = " ".join((summary_match.group(1) if summary_match else "Astra generated editable source project").split())[:300]

    pattern = re.compile(
        r"(?ms)^ASTRA_FILE:\s*(?P<path>[^\r\n]+)\r?\n"
        r"ASTRA_CONTENT_BEGIN\r?\n(?P<content>.*?)\r?\nASTRA_CONTENT_END\r?\n"
        r"ASTRA_FILE_END\s*$"
    )
    files: dict[str, bytes] = {}
    for match in pattern.finditer(text):
        path = _safe_relative_path(match.group("path"))
        if path in files:
            raise AstraProjectBundleError(f"Generated source project repeated the file path: {path}")
        payload = match.group("content").replace("\r\n", "\n").encode("utf-8")
        if len(payload) > 700_000:
            raise AstraProjectBundleError(f"Generated source project file was too large: {path}")
        files[path] = payload

    if not files:
        raise AstraProjectBundleError("Source project package did not contain any complete files")
    if len(files) > 20:
        raise AstraProjectBundleError("Source project package exceeded the safe file-count limit")
    if "readme.md" not in {path.casefold() for path in files}:
        raise AstraProjectBundleError("Source project package did not include README.md")
    return project_name, summary, files



def _validate_source_project_files(files: dict[str, bytes]) -> dict[str, Any]:
    if len(files) < 2:
        raise AstraProjectBundleError("Source project package must include README.md and at least one implementation file")

    validation = {
        "file_count": len(files),
        "python_files_checked": 0,
        "json_manifests_checked": 0,
        "nonempty_files_checked": 0,
    }
    implementation_files = 0
    for path, payload in files.items():
        text = _decode_bundle_text(path, payload)

        validation["nonempty_files_checked"] += 1
        if path.casefold() != "readme.md":
            implementation_files += 1

        suffix = PurePosixPath(path).suffix.casefold()
        if suffix == ".py":
            try:
                ast.parse(text, filename=path)
            except SyntaxError as exc:
                raise AstraProjectBundleError(f"Generated Python file did not pass syntax validation: {path}") from exc
            validation["python_files_checked"] += 1

        if PurePosixPath(path).name.casefold() in {"package.json", "composer.json"}:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise AstraProjectBundleError(f"Generated project manifest was invalid JSON: {path}") from exc
            if not isinstance(parsed, dict):
                raise AstraProjectBundleError(f"Generated project manifest must be a JSON object: {path}")
            validation["json_manifests_checked"] += 1

    if implementation_files < 1:
        raise AstraProjectBundleError("Source project package did not contain an implementation file")
    validation.update(_validate_javascript_syntax(files))
    if any(PurePosixPath(path).suffix.casefold() in {".html", ".htm"} for path in files):
        validation.update(_validate_html_references(files))
    return validation


def create_source_project_bundle_asset(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    raw_answer: str,
    request_text: str,
    capability: str,
) -> GeneratedProjectBundle:
    settings = get_settings()
    project_name, summary, files = parse_source_project_bundle(raw_answer)
    validation = _validate_source_project_files(files)
    if capability == "website_builder" and any(path.casefold() == "index.html" for path in files):
        validation["safe_static_render"] = _safe_static_render_validation(files)
    else:
        validation["safe_static_render"] = {
            "status": "not_applicable",
            "reason": "No static index.html website package was generated",
            "javascript_executed": False,
            "network_access": False,
        }
    source_url = (extract_urls(request_text) or [""])[0]
    payload = _zip_project(
        project_name=project_name,
        summary=summary,
        files=files,
        source_url=source_url or "Direct user build request",
        max_bytes=settings.builder_max_artifact_bytes,
    )

    attachment_id = str(uuid4())
    filename = f"{project_name}-{attachment_id[:8]}.zip"
    object_key = normalize_key(
        f"tenants/{tenant_id}/astra-generated/{user_id}/{attachment_id}/{filename}"
    )
    try:
        stored = get_brain_storage().put_bytes(
            object_key,
            payload,
            content_type="application/zip",
        )
    except BrainStorageError as exc:
        raise AstraProjectBundleError("The generated source project ZIP could not be stored safely") from exc

    item = AstraAttachment(
        id=attachment_id,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
        original_filename=filename,
        content_type="application/zip",
        attachment_kind="archive",
        byte_size=len(payload),
        checksum=hashlib.sha256(payload).hexdigest(),
        storage_backend=stored.backend,
        object_key=stored.key,
        status="generated",
        extracted_text="",
        attachment_metadata={
            "generated_by_astra": True,
            "asset_kind": "source_code_zip",
            "source_url": source_url,
            "project_name": project_name,
            "file_count": len(files),
            "capability": capability,
            "temporary_binary": True,
            "automatic_deployment_performed": False,
            "runtime_validation_claimed": False,
            "package_integrity_validation": "passed",
            "package_integrity_validation_summary": validation,
            "safe_static_visual_validation": validation.get("safe_static_render", {}).get("status"),
            "javascript_executed_during_validation": False,
            "network_access_during_validation": False,
        },
        expires_at=utc_now() + timedelta(minutes=GENERATED_PROJECT_ASSET_TTL_MINUTES),
    )
    db.add(item)
    db.flush()
    return GeneratedProjectBundle(
        attachment=item,
        project_name=project_name,
        file_count=len(files),
        source_url=source_url,
        asset_kind="source_code_zip",
    )
