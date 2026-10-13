"""Domain-separated stream authentication; no Google or Flask dependency."""
import hashlib
import hmac
import json
import re
import time


class ReplayGuard:
    def __init__(self):
        self.used = {}

    def verify(self, raw: str, path: str, secret: bytes) -> dict:
        if not secret or not isinstance(raw, str) or len(raw.encode()) > 20000:
            raise ValueError("Invalid stream authentication")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Invalid stream authentication")
        stamp, nonce, payload = data.get("timestamp"), data.get("nonce"), data.get("payload")
        signature = data.get("signature")
        if (not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{10}", stamp) or
                not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce) or
                not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{64}", signature) or
                not isinstance(payload, dict) or path not in {"/stream/stt", "/stream/tts"}):
            raise ValueError("Invalid stream authentication")
        now = time.time()
        if abs(now - int(stamp)) > 30:
            raise ValueError("Expired stream authentication")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        expected = hmac.new(secret, f"{stamp}.{nonce}.{path}.{canonical}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise ValueError("Invalid stream authentication")
        self.used = {key: expiry for key, expiry in self.used.items() if expiry > now}
        if nonce in self.used or len(self.used) >= 2048:
            raise ValueError("Replayed or overloaded stream authentication")
        self.used[nonce] = now + 65
        return payload
