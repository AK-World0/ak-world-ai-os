from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from app.core.config import get_settings


class BrainStorageError(RuntimeError):
    pass


@dataclass(frozen=True)
class StoredObject:
    backend: str
    key: str
    byte_size: int
    etag: str | None = None


class BrainStorageBackend(Protocol):
    name: str

    def put_bytes(self, key: str, data: bytes, *, content_type: str) -> StoredObject: ...

    def get_bytes(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...

    def exists(self, key: str) -> bool: ...


def normalize_key(value: str) -> str:
    key = PurePosixPath(value.strip().lstrip("/"))
    if not value.strip() or key.is_absolute() or ".." in key.parts:
        raise BrainStorageError("Invalid Company Brain object key")
    return key.as_posix()


def document_object_key(*, tenant_id: str, source_id: str, document_id: str, filename: str) -> str:
    safe_name = Path(filename).name.replace("\\", "_")[:240]
    return normalize_key(f"tenants/{tenant_id}/sources/{source_id}/documents/{document_id}/{safe_name}")


class LocalBrainStorage:
    name = "local"

    def __init__(self, root: str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        normalized = normalize_key(key)
        path = (self.root / normalized).resolve()
        if path != self.root and self.root not in path.parents:
            raise BrainStorageError("Object key resolves outside the Company Brain storage root")
        return path

    def put_bytes(self, key: str, data: bytes, *, content_type: str) -> StoredObject:
        del content_type
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".uploading")
        temporary.write_bytes(data)
        temporary.replace(path)
        return StoredObject(backend=self.name, key=normalize_key(key), byte_size=len(data))

    def get_bytes(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists() or not path.is_file():
            raise BrainStorageError("Stored Company Brain object is missing")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()


class S3BrainStorage:
    name = "s3"

    def __init__(self) -> None:
        settings = get_settings()
        if not settings.brain_s3_bucket:
            raise BrainStorageError("BRAIN_S3_BUCKET is required when the S3 storage backend is enabled")
        try:
            import boto3
            from botocore.config import Config
        except ImportError as exc:  # pragma: no cover - deployment dependency guard
            raise BrainStorageError("boto3 is required for the S3 Company Brain storage backend") from exc
        addressing_style = "path" if settings.brain_s3_force_path_style else "virtual"
        self.bucket = settings.brain_s3_bucket
        self.server_side_encryption = settings.brain_s3_server_side_encryption
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.brain_s3_endpoint_url or None,
            region_name=settings.brain_s3_region or None,
            aws_access_key_id=settings.brain_s3_access_key or None,
            aws_secret_access_key=settings.brain_s3_secret_key or None,
            config=Config(s3={"addressing_style": addressing_style}),
        )

    def put_bytes(self, key: str, data: bytes, *, content_type: str) -> StoredObject:
        normalized = normalize_key(key)
        put_object_kwargs: dict[str, object] = {
            "Bucket": self.bucket,
            "Key": normalized,
            "Body": data,
            "ContentType": content_type,
        }
        if self.server_side_encryption != "none":
            put_object_kwargs["ServerSideEncryption"] = self.server_side_encryption
        response = self.client.put_object(**put_object_kwargs)
        return StoredObject(
            backend=self.name,
            key=normalized,
            byte_size=len(data),
            etag=str(response.get("ETag") or "").strip('"') or None,
        )

    def get_bytes(self, key: str) -> bytes:
        normalized = normalize_key(key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=normalized)
            return response["Body"].read()
        except Exception as exc:  # pragma: no cover - network/provider boundary
            raise BrainStorageError("Unable to read the Company Brain object from S3-compatible storage") from exc

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=normalize_key(key))

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=normalize_key(key))
            return True
        except Exception:
            return False


def get_brain_storage() -> BrainStorageBackend:
    settings = get_settings()
    if settings.brain_storage_backend == "s3":
        return S3BrainStorage()
    return LocalBrainStorage(settings.brain_storage_root)


def storage_status() -> dict[str, object]:
    settings = get_settings()
    server_side_encryption_mode = (
        settings.brain_s3_server_side_encryption
        if settings.brain_storage_backend == "s3"
        else "not_applicable"
    )
    return {
        "backend": settings.brain_storage_backend,
        "local_root_configured": bool(settings.brain_storage_root),
        "s3_bucket_configured": bool(settings.brain_s3_bucket),
        "server_side_encryption": (
            settings.brain_storage_backend == "s3"
            and server_side_encryption_mode != "none"
        ),
        "server_side_encryption_mode": server_side_encryption_mode,
        "public_access": False,
    }
