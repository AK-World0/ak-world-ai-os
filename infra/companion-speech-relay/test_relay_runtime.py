import hashlib
import hmac
import json
import os
import time
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from relay_runtime import app, active


def envelope(path, payload):
    stamp, nonce = str(int(time.time())), uuid.uuid4().hex
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"timestamp": stamp, "nonce": nonce, "payload": payload,
            "signature": hmac.new(b"test-only-key", f"{stamp}.{nonce}.{path}.{raw}".encode(), hashlib.sha256).hexdigest()}


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {"AK_RELAY_HMAC": "test-only-key"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_legacy_health_and_auth_still_work(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/stt", json={}).status_code, 401)
            self.assertEqual(client.post("/tts", json={}).status_code, 401)
            self.assertEqual(client.get("/stream/capabilities").json()["protocol"], "ak_hmac_stream_v1")

    def test_authenticated_stream_and_replay_denial(self):
        async def provider(socket, language, authorize):
            await socket.send_json({"type": "ready"})
            self.assertEqual(language, "en-US")
            self.assertEqual(await socket.receive_bytes(), b"00")
            self.assertEqual(await socket.receive_text(), "finish")
            await socket.send_json({"type": "done", "transcript": "hello"})
        start = envelope("/stream/stt", {"language_code": "en-US"})
        with patch("relay_runtime.recognize_google", side_effect=provider) as mocked, TestClient(app) as client:
            with client.websocket_connect("/stream/stt") as ws:
                ws.send_json(start)
                self.assertEqual(ws.receive_json()["type"], "ready")
                ws.send_bytes(b"00")
                ws.send_text("finish")
                self.assertEqual(ws.receive_json()["transcript"], "hello")
            with client.websocket_connect("/stream/stt") as ws:
                ws.send_json(start)
                with self.assertRaises(WebSocketDisconnect) as error:
                    ws.receive_json()
                self.assertEqual(error.exception.code, 4403)
            self.assertEqual(mocked.call_count, 1)
        self.assertEqual(len(active), 0)

    def test_invalid_auth_payload_and_browser_do_not_start_provider(self):
        with patch("relay_runtime.recognize_google") as provider, TestClient(app) as client:
            for payload in ({"language_code": "invalid"}, {"language_code": "en-US", "shell": "cmd"}):
                with client.websocket_connect("/stream/stt") as ws:
                    ws.send_json(envelope("/stream/stt", payload))
                    with self.assertRaises(WebSocketDisconnect):
                        ws.receive_json()
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect("/stream/stt", headers={"origin": "https://browser.example"}):
                    pass
            provider.assert_not_called()
        self.assertEqual(len(active), 0)

    def test_tts_credit_and_provider_errors_are_redacted(self):
        async def provider(socket, payload, authorize):
            await socket.send_json({"type": "ready"})
            self.assertEqual(await socket.receive_text(), "next")
            raise RuntimeError("private provider credential")
        with patch("relay_runtime.synthesize_google", side_effect=provider), TestClient(app) as client:
            with client.websocket_connect("/stream/tts") as ws:
                ws.send_json(envelope("/stream/tts", {"language_code": "en-US", "voice_name": "en-US-Chirp3-HD-Aoede", "text": "hello"}))
                self.assertEqual(ws.receive_json()["type"], "ready")
                ws.send_text("next")
                self.assertEqual(ws.receive_json(), {"type": "error", "detail": "stream unavailable"})
        self.assertEqual(len(active), 0)


if __name__ == "__main__":
    unittest.main()
