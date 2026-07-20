from __future__ import annotations

from types import SimpleNamespace

import boto3

from app.services import brain_storage


class FakeS3Client:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def put_object(self, **kwargs):
        self.calls.append(kwargs)
        return {"ETag": '"etag-test"'}


def _settings(mode: str):
    return SimpleNamespace(
        brain_s3_bucket="brain-test",
        brain_s3_endpoint_url="http://minio:9000",
        brain_s3_region="us-east-1",
        brain_s3_access_key="test-access",
        brain_s3_secret_key="test-secret",
        brain_s3_force_path_style=True,
        brain_s3_server_side_encryption=mode,
        brain_storage_backend="s3",
        brain_storage_root="./data/company_brain",
    )


def test_minio_compatible_none_mode_omits_sse_header(monkeypatch):
    client = FakeS3Client()
    monkeypatch.setattr(brain_storage, "get_settings", lambda: _settings("none"))
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: client)

    storage = brain_storage.S3BrainStorage()
    stored = storage.put_bytes(
        "tenants/t1/sources/s1/documents/d1/test.txt",
        b"test",
        content_type="text/plain",
    )

    assert stored.backend == "s3"
    assert stored.etag == "etag-test"
    assert len(client.calls) == 1
    assert "ServerSideEncryption" not in client.calls[0]


def test_aes256_mode_preserves_s3_sse_header(monkeypatch):
    client = FakeS3Client()
    monkeypatch.setattr(brain_storage, "get_settings", lambda: _settings("AES256"))
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: client)

    storage = brain_storage.S3BrainStorage()
    storage.put_bytes(
        "tenants/t1/sources/s1/documents/d1/test.txt",
        b"test",
        content_type="text/plain",
    )

    assert len(client.calls) == 1
    assert client.calls[0]["ServerSideEncryption"] == "AES256"


def test_storage_status_reports_effective_sse_mode(monkeypatch):
    monkeypatch.setattr(brain_storage, "get_settings", lambda: _settings("none"))

    status = brain_storage.storage_status()

    assert status["backend"] == "s3"
    assert status["server_side_encryption"] is False
    assert status["server_side_encryption_mode"] == "none"
    assert status["public_access"] is False
