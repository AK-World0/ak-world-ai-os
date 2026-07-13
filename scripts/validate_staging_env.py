from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

PLACEHOLDER_MARKERS = ("replace-", "example.com", "change-me", "changeme", "your-")
REQUIRED = {
    "AK_STAGING_HOST",
    "CADDY_EMAIL",
    "AK_STAGING_BASE_URL",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "REDIS_PASSWORD",
    "MINIO_ROOT_USER",
    "MINIO_ROOT_PASSWORD",
    "BRAIN_S3_BUCKET",
    "JWT_SECRET",
    "INTEGRATION_SECRET_KEY",
    "AK_ADMIN_EMAIL",
    "AK_ADMIN_PASSWORD",
}


def parse_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else os.getenv("AK_STAGING_ENV_FILE", ".env.staging"))
    if not path.exists():
        print(f"ERROR: staging environment file not found: {path}", file=sys.stderr)
        return 2

    values = parse_env(path)
    errors: list[str] = []
    for key in sorted(REQUIRED):
        value = values.get(key, "").strip()
        if not value:
            fail(errors, f"{key} is required")
        elif is_placeholder(value):
            fail(errors, f"{key} still contains a placeholder value")

    for key in ("JWT_SECRET", "INTEGRATION_SECRET_KEY", "POSTGRES_PASSWORD", "REDIS_PASSWORD", "MINIO_ROOT_PASSWORD"):
        value = values.get(key, "")
        if value and len(value) < 32:
            fail(errors, f"{key} must contain at least 32 characters")

    if values.get("JWT_SECRET") and values.get("JWT_SECRET") == values.get("INTEGRATION_SECRET_KEY"):
        fail(errors, "JWT_SECRET and INTEGRATION_SECRET_KEY must be different")

    admin_password = values.get("AK_ADMIN_PASSWORD", "")
    if admin_password and (len(admin_password) < 16 or not re.search(r"[A-Za-z]", admin_password) or not re.search(r"\d", admin_password)):
        fail(errors, "AK_ADMIN_PASSWORD must be at least 16 characters and contain letters and numbers")

    host = values.get("AK_STAGING_HOST", "")
    if host in {"localhost", "127.0.0.1"} or "://" in host:
        fail(errors, "AK_STAGING_HOST must be a DNS hostname without a URL scheme")

    base_url = values.get("AK_STAGING_BASE_URL", "")
    parsed = urlparse(base_url)
    if parsed.scheme != "https" or parsed.hostname != host:
        fail(errors, "AK_STAGING_BASE_URL must be HTTPS and match AK_STAGING_HOST")

    email = values.get("CADDY_EMAIL", "")
    if "@" not in email:
        fail(errors, "CADDY_EMAIL must be a valid operational email address")

    admin_email = values.get("AK_ADMIN_EMAIL", "")
    if "@" not in admin_email:
        fail(errors, "AK_ADMIN_EMAIL must be a valid email address")

    if values.get("AK_SEED_DEMO_DATA", "false").lower() not in {"false", "0", "no", "off"}:
        fail(errors, "AK_SEED_DEMO_DATA must remain false for staging by default")

    if values.get("GMAIL_LIVE_READONLY_ENABLED", "false").lower() in {"true", "1", "yes", "on"}:
        if not values.get("GMAIL_OAUTH_CLIENT_ID") or not values.get("GMAIL_OAUTH_CLIENT_SECRET"):
            fail(errors, "Live Gmail read-only mode requires both OAuth client ID and client secret")

    retention = values.get("BACKUP_RETENTION_DAYS", "14")
    try:
        if int(retention) < 7:
            fail(errors, "BACKUP_RETENTION_DAYS must be at least 7")
    except ValueError:
        fail(errors, "BACKUP_RETENTION_DAYS must be an integer")

    if errors:
        print("Staging environment validation: FAIL", file=sys.stderr)
        for item in errors:
            print(f" - {item}", file=sys.stderr)
        return 1

    print("Staging environment validation: PASS")
    print(f" Host: {host}")
    print(f" Database: {values.get('POSTGRES_DB')}")
    print(f" Company Brain bucket: {values.get('BRAIN_S3_BUCKET')}")
    print(" External AI execution: disabled by compose policy")
    print(f" Gmail live read-only: {values.get('GMAIL_LIVE_READONLY_ENABLED', 'false').lower()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
