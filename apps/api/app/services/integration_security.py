from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _fernet() -> Fernet:
    secret = get_settings().integration_secret_key.encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def encrypt_secret(payload: dict[str, Any]) -> tuple[str, str]:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    encrypted = _fernet().encrypt(canonical).decode("utf-8")
    fingerprint = hashlib.sha256(canonical).hexdigest()
    return encrypted, fingerprint


def decrypt_secret(encrypted_payload: str) -> dict[str, Any]:
    try:
        raw = _fernet().decrypt(encrypted_payload.encode("utf-8"))
    except InvalidToken as exc:
        raise ValueError("Credential payload cannot be decrypted") from exc
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Credential payload is invalid")
    return value


def create_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("utf-8")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("utf-8").rstrip("=")
    return verifier, challenge


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sign_webhook(secret: str, timestamp: int, raw_body: bytes) -> str:
    payload = f"{timestamp}.".encode("utf-8") + raw_body
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_webhook_signature(*, secret: str, timestamp: int, raw_body: bytes, provided: str, replay_window: int) -> bool:
    now = int(datetime.now(UTC).timestamp())
    if abs(now - timestamp) > replay_window:
        return False
    expected = sign_webhook(secret, timestamp, raw_body)
    return hmac.compare_digest(expected, provided.strip().lower())
