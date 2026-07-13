from __future__ import annotations

import socket
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Response
from redis import Redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import engine
from app.schemas.common import HealthDependency, HealthResponse, ReadinessResponse
from app.services.brain_storage import S3BrainStorage


router = APIRouter(tags=["system"])


def _timed_check(name: str, callback) -> HealthDependency:
    started = time.perf_counter()
    try:
        detail = callback()
        return HealthDependency(name=name, status="ok", latency_ms=round((time.perf_counter() - started) * 1000, 2), detail=detail)
    except Exception as exc:
        return HealthDependency(name=name, status="error", latency_ms=round((time.perf_counter() - started) * 1000, 2), detail=type(exc).__name__)


def _check_database() -> str:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return "reachable"


def _check_redis() -> str:
    settings = get_settings()
    client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        if client.ping() is not True:
            raise RuntimeError("Redis ping failed")
    finally:
        client.close()
    return "reachable"


def _check_storage() -> str:
    settings = get_settings()
    if settings.brain_storage_backend == "s3":
        storage = S3BrainStorage()
        storage.client.head_bucket(Bucket=storage.bucket)
        return "s3-private-bucket-reachable"
    root = Path(settings.brain_storage_root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    probe = root / ".readiness-probe"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink(missing_ok=True)
    return "local-private-storage-writable"


def _check_malware_scanner() -> str:
    settings = get_settings()
    if settings.brain_malware_scanner == "signature":
        return "internal-signature-scanner"
    if settings.brain_malware_scanner == "disabled":
        if settings.app_env in {"staging", "production"}:
            raise RuntimeError("Malware scanner is disabled")
        return "disabled-development-only"
    with socket.create_connection((settings.brain_clamav_host, settings.brain_clamav_port), timeout=2) as connection:
        connection.sendall(b"zPING\0")
        response = connection.recv(32)
    if b"PONG" not in response:
        raise RuntimeError("ClamAV ping failed")
    return "clamav-reachable"


@router.get("/health", response_model=HealthResponse)
@router.get("/health/live", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", service=settings.app_name, environment=settings.app_env)


@router.get("/health/ready", response_model=ReadinessResponse, responses={503: {"model": ReadinessResponse}})
def readiness(response: Response) -> ReadinessResponse:
    settings = get_settings()
    dependencies = {
        "database": _timed_check("database", _check_database),
        "redis": _timed_check("redis", _check_redis),
        "storage": _timed_check("storage", _check_storage),
        "malware_scanner": _timed_check("malware_scanner", _check_malware_scanner),
    }
    ready = all(item.status == "ok" for item in dependencies.values())
    if not ready:
        response.status_code = 503
    return ReadinessResponse(
        status="ready" if ready else "not_ready",
        service=settings.app_name,
        environment=settings.app_env,
        checked_at=datetime.now(UTC),
        dependencies=dependencies,
    )
