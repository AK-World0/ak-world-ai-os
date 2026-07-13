from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse


def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    normalized = re.sub(r"[^a-z0-9]+", "-", value.strip().lower())
    return normalized.strip("-")


def normalize_domain(value: str | None) -> str:
    if not value:
        return ""
    raw = value.strip().lower()
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def account_duplicate_key(*, name: str, domain: str | None, country: str = "") -> str:
    host = normalize_domain(domain)
    if host:
        return f"domain:{host}"
    return f"company:{normalize_text(name)}:{normalize_text(country)}"


def contact_duplicate_key(*, full_name: str, email: str | None, account_id: str | None = None) -> str:
    email_value = (email or "").strip().lower()
    if email_value:
        return f"email:{email_value}"
    return f"contact:{normalize_text(full_name)}:{account_id or 'unassigned'}"


def lead_duplicate_fingerprint(*, company_name: str, domain: str | None, market: str = "") -> str:
    raw = account_duplicate_key(name=company_name, domain=domain, country=market)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def slug_key(value: str, *, fallback: str = "item") -> str:
    normalized = normalize_text(value)
    return normalized or fallback
