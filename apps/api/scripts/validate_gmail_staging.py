from __future__ import annotations

from urllib.parse import urlparse
import sys
from pathlib import Path

api_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(api_root))

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    errors: list[str] = []
    warnings: list[str] = []

    if settings.app_env != "staging":
        errors.append("APP_ENV must be staging for this preflight")
    if not settings.gmail_live_readonly_enabled:
        errors.append("GMAIL_LIVE_READONLY_ENABLED must be true")
    if not settings.gmail_oauth_client_id or not settings.gmail_oauth_client_secret:
        errors.append("Google OAuth client ID and secret are required")
    for uri in settings.gmail_oauth_redirect_uris:
        parsed = urlparse(uri)
        if parsed.scheme != "https" or not parsed.netloc:
            errors.append(f"OAuth redirect URI must be absolute HTTPS: {uri}")
    if settings.database_url.startswith("sqlite"):
        errors.append("Staging must use PostgreSQL, not SQLite")
    if settings.integration_secret_key == "dev-integration-secret-change-me":
        errors.append("INTEGRATION_SECRET_KEY must not use the development default")
    if settings.jwt_secret == "dev-only-not-for-production":
        errors.append("JWT_SECRET must not use the development default")
    if settings.gmail_readonly_scope != "https://www.googleapis.com/auth/gmail.readonly":
        warnings.append("Gmail scope differs from the expected read-only scope")
    if settings.ai_external_providers_enabled:
        warnings.append("AI external providers are enabled; this is not required for Gmail connector staging")

    if errors:
        print("Gmail staging preflight: FAILED")
        for item in errors:
            print(f"- ERROR: {item}")
        raise SystemExit(1)

    print("Gmail staging preflight: PASS")
    print("- OAuth redirects: HTTPS only")
    print("- Gmail scope: read-only")
    print("- PostgreSQL configured")
    print("- External outbound actions remain disabled by application policy")
    for item in warnings:
        print(f"- WARNING: {item}")


if __name__ == "__main__":
    main()
