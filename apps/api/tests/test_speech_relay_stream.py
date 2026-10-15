import asyncio
import base64
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.speech_relay_stream import bridge, relay_address, validate_packet
from app.services.streaming_tts import wav_audio

RELAY_ROOT = Path(__file__).resolve().parents[3] / "infra" / "companion-speech-relay"
sys.path.insert(0, str(RELAY_ROOT))
from relay_auth import ReplayGuard


class RelayBridgeTests(unittest.IsolatedAsyncioTestCase):
    def test_url_and_audio_are_fail_closed(self):
        for url in ("http://relay", "https://owner:secret@relay", "https://relay?key=secret", "https://relay/tts"):
            with patch.dict("os.environ", {"SPEECH_RELAY_URL": url}):
                with self.assertRaises(ValueError):
                    relay_address("/stream/stt")
        with self.assertRaises(ValueError):
            validate_packet(json.dumps({"type": "audio", "mime_type": "audio/wav", "audio_base64": "AA=="}), "tts")

    def test_authentication_rejects_expired_and_tampered_envelopes(self):
        import hashlib
        import hmac
        import time
        stamp = str(int(time.time()) - 31)
        nonce = "a" * 32
        payload = {"language_code": "en-US"}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        signature = hmac.new(b"key", f"{stamp}.{nonce}./stream/stt.{canonical}".encode(), hashlib.sha256).hexdigest()
        raw = json.dumps({"timestamp": stamp, "nonce": nonce, "payload": payload, "signature": signature})
        with self.assertRaises(ValueError):
            ReplayGuard().verify(raw, "/stream/stt", b"key")
        with self.assertRaises(ValueError):
            ReplayGuard().verify(raw.replace('en-US', 'ur-IN'), "/stream/stt", b"key")

    async def run_bridge(self, kind, provider, device, authorize):
        from websockets.asyncio.server import serve
        from app.services.speech_relay_stream import signed_start

        with tempfile.TemporaryDirectory() as temp:
            key = Path(temp) / "hmac"
            key.write_text("test-only-existing-relay-secret")
            settings = types.SimpleNamespace(fcm_relay_hmac_file=str(key))
            async with serve(provider, "127.0.0.1", 0) as server:
                port = server.sockets[0].getsockname()[1]
                payload = {"language_code": "en-US"}
                if kind == "tts":
                    payload.update(text="owner words", voice_name="en-US-Chirp3-HD-Aoede")
                with patch("app.core.config.get_settings", return_value=settings), patch(
                        "app.services.speech_relay_stream.relay_address", return_value=f"ws://127.0.0.1:{port}/stream/{kind}"):
                    # Existing secret authenticates the entire canonical payload and route.
                    envelope = signed_start(f"/stream/{kind}", payload)
                    guard = ReplayGuard()
                    self.assertEqual(guard.verify(envelope, f"/stream/{kind}", key.read_bytes()), payload)
                    with self.assertRaises(ValueError):
                        guard.verify(envelope, f"/stream/{kind}", key.read_bytes())
                    with self.assertRaises(ValueError):
                        ReplayGuard().verify(envelope, "/stream/" + ("tts" if kind == "stt" else "stt"), key.read_bytes())
                    await asyncio.wait_for(bridge(device, kind, payload, authorize), 5)

    async def test_actual_socket_stt_forwards_before_finish_and_redacts_credentials(self):
        frames, outputs, authorization = [], [], []
        queue = asyncio.Queue()

        async def provider(socket):
            start = json.loads(await socket.recv())
            self.assertNotIn("device_secret", start)
            self.assertEqual(start["payload"], {"language_code": "en-US"})
            await socket.send('{"type":"ready"}')
            frames.append(await socket.recv())
            await socket.send('{"type":"transcript","text":"hello","final":false}')
            self.assertEqual(await socket.recv(), "finish")
            await socket.send('{"type":"done","transcript":"hello"}')

        class Device:
            async def receive(self):
                return await queue.get()
            async def send_json(self, data):
                outputs.append(data)
                if data["type"] == "ready":
                    await queue.put({"type": "websocket.receive", "bytes": b"00"})
                if data["type"] == "transcript":
                    await queue.put({"type": "websocket.receive", "text": "finish"})

        async def authorize():
            authorization.append(True)
        await self.run_bridge("stt", provider, Device(), authorize)
        self.assertEqual(frames, [b"00"])
        self.assertEqual(outputs[-1], {"type": "done", "transcript": "hello"})
        self.assertGreaterEqual(len(authorization), 6)

    async def test_tts_credit_alignment_and_cancel_close_actual_relay_socket(self):
        queue, outputs, closed = asyncio.Queue(), [], asyncio.Event()

        async def provider(socket):
            await socket.recv()
            await socket.send('{"type":"ready"}')
            self.assertEqual(await socket.recv(), "next")
            await socket.send(json.dumps({"type": "audio", "mime_type": "audio/wav", "audio_base64": wav_audio(b"00" * 100)}))
            await socket.wait_closed()
            closed.set()

        class Device:
            async def receive(self):
                return await queue.get()
            async def send_json(self, data):
                outputs.append(data)
                if data["type"] == "ready":
                    await queue.put({"type": "websocket.receive", "text": "next"})
                if data["type"] == "audio":
                    await queue.put({"type": "websocket.disconnect"})

        async def authorize():
            return None
        with patch("app.services.speech_relay_stream.align_audio", return_value={"available": True, "cues": []}):
            with self.assertRaises(ConnectionError):
                await self.run_bridge("tts", provider, Device(), authorize)
        await asyncio.wait_for(closed.wait(), 2)
        self.assertIn("alignment", outputs[-1])

    async def test_revocation_stops_pcm_before_relay_send(self):
        received = []
        calls = 0
        queue = asyncio.Queue()

        async def provider(socket):
            await socket.recv()
            await socket.send('{"type":"ready"}')
            try:
                received.append(await socket.recv())
            except Exception:
                pass

        class Device:
            async def receive(self):
                return await queue.get()
            async def send_json(self, data):
                await queue.put({"type": "websocket.receive", "bytes": b"00"})

        async def authorize():
            nonlocal calls
            calls += 1
            if calls >= 4:
                raise PermissionError("grant revoked")
        with self.assertRaises(PermissionError):
            await self.run_bridge("stt", provider, Device(), authorize)
        self.assertEqual(received, [])
