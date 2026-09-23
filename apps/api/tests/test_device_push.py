from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.services.device_push import decrypt_push_token, encrypt_push_token, token_hash


def _settings(tmp_path: Path):
    secret = tmp_path / "relay-secret"
    secret.write_bytes(b"x" * 64)
    return SimpleNamespace(fcm_relay_hmac_file=str(secret))


def test_push_token_encryption_round_trip(tmp_path):
    settings = _settings(tmp_path)
    token = "fcm:test-token:abcdefghijklmnopqrstuvwxyz0123456789"
    encrypted = encrypt_push_token(token, settings)
    assert encrypted != token
    assert token not in encrypted
    assert decrypt_push_token(encrypted, settings) == token


def test_push_token_hash_is_stable_and_nonplaintext():
    token = "fcm:test-token:abcdefghijklmnopqrstuvwxyz0123456789"
    digest = token_hash(token)
    assert len(digest) == 64
    assert digest != token
    assert digest == token_hash(token)
