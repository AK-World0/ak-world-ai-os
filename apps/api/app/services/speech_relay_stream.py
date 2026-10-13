"""Streaming bridge to the owner's existing HMAC Cloud Run speech relay.

Google credentials remain on Cloud Run. Device credentials never leave the API.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import time
import uuid
import io
import wave
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlparse

from app.services.speech_alignment import align_audio


def relay_selected() -> bool:
    mode = os.getenv("SPEECH_STREAMING_TRANSPORT", "relay").strip()
    if mode not in {"relay", "google_adc"}:
        raise ValueError("Unknown speech streaming transport")
    return mode == "relay" and bool(os.getenv("SPEECH_RELAY_URL", "").strip())


def relay_address(path: str) -> str:
    parsed = urlparse(os.getenv("SPEECH_RELAY_URL", "").strip())
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or
            parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}):
        raise ValueError("Invalid speech relay URL")
    if path not in {"/stream/stt", "/stream/tts"}:
        raise ValueError("Invalid speech relay route")
    return "wss://" + parsed.netloc + path


def signed_start(path: str, payload: dict) -> str:
    from app.core.config import get_settings

    secret = Path(get_settings().fcm_relay_hmac_file).read_bytes().strip()
    if not secret:
        raise RuntimeError("Speech relay authentication unavailable")
    stamp, nonce = str(int(time.time())), uuid.uuid4().hex
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    message = f"{stamp}.{nonce}.{path}.{raw}".encode()
    signature = hmac.new(secret, message, hashlib.sha256).hexdigest()
    return json.dumps({"timestamp": stamp, "nonce": nonce, "payload": payload,
                       "signature": signature}, separators=(",", ":"), ensure_ascii=False)


def validate_packet(raw: str, kind: str) -> dict:
    if not isinstance(raw, str) or len(raw.encode()) > 180000:
        raise ValueError("Invalid relay packet")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Invalid relay packet")
    packet_type = data.get("type")
    if packet_type == "error":
        raise RuntimeError("Speech relay provider unavailable")
    if packet_type == "ready":
        return {"type": "ready"}
    if kind == "stt" and packet_type == "transcript":
        if not isinstance(data.get("text"), str) or not isinstance(data.get("final"), bool):
            raise ValueError("Invalid relay transcript")
        return {"type": "transcript", "text": data["text"][:4000], "final": data["final"]}
    if packet_type == "done":
        if kind == "stt" and not isinstance(data.get("transcript"), str):
            raise ValueError("Invalid relay final transcript")
        return {"type": "done", **({"transcript": data["transcript"][:4000]} if kind == "stt" else {})}
    if kind == "tts" and packet_type == "audio":
        if data.get("mime_type") != "audio/wav" or not isinstance(data.get("audio_base64"), str):
            raise ValueError("Invalid relay audio")
        audio = base64.b64decode(data["audio_base64"], validate=True)
        if not audio or len(audio) > 96044 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise ValueError("Invalid relay WAV block")
        with wave.open(io.BytesIO(audio), "rb") as reader:
            if (reader.getnchannels() != 1 or reader.getsampwidth() != 2 or
                    reader.getframerate() != 24000 or not 0 < reader.getnframes() <= 48000 or
                    len(reader.readframes(reader.getnframes())) != reader.getnframes() * 2):
                raise ValueError("Invalid relay PCM format")
        return {"type": "audio", "audio_base64": data["audio_base64"], "mime_type": "audio/wav"}
    raise ValueError("Unexpected relay packet")


async def bridge(websocket, kind: str, payload: dict, authorize) -> None:
    from websockets.asyncio.client import connect
    from app.services.streaming_speech import PCMStreamBudget

    path = "/stream/" + kind
    budget = PCMStreamBudget()
    total_audio = 0
    await authorize()
    class RelayConnect(connect):
        def process_redirect(self, exc):
            return exc  # Authenticated payloads must stay on the configured relay.
    # No redirects, auth query strings, device headers, or ADC fallback on failure.
    async with RelayConnect(relay_address(path), open_timeout=8, close_timeout=2,
                            proxy=None, max_size=180000, max_queue=2,
                            ping_interval=10, ping_timeout=10) as relay:
        await authorize()
        await relay.send(signed_start(path, payload))
        ready = validate_packet(await asyncio.wait_for(relay.recv(), 10), kind)
        if ready["type"] != "ready":
            raise ValueError("Relay did not become ready")
        await authorize()
        await websocket.send_json(ready)

        async def upstream():
            while True:
                message = await asyncio.wait_for(websocket.receive(), 4 if kind == "stt" else 15)
                await authorize()
                if message["type"] == "websocket.disconnect":
                    raise ConnectionError("Device speech disconnected")
                if kind == "stt" and message.get("bytes") is not None:
                    budget.accept(message["bytes"])
                    await asyncio.wait_for(relay.send(message["bytes"]), 2)
                elif kind == "stt" and message.get("text") == "finish":
                    await relay.send("finish")
                    return
                elif kind == "tts" and message.get("text") == "next":
                    await relay.send("next")
                else:
                    raise ValueError("Invalid streaming device message")

        async def downstream():
            nonlocal total_audio
            while True:
                packet = validate_packet(await asyncio.wait_for(relay.recv(), 20), kind)
                await authorize()
                if packet["type"] == "ready":
                    raise ValueError("Duplicate relay readiness")
                if packet["type"] == "audio":
                    total_audio += len(base64.b64decode(packet["audio_base64"])) - 44
                    if total_audio > 24000 * 2 * 120:
                        raise ValueError("Relay audio exceeds session budget")
                    # Analyzer stays on VPS; Cloud Run need not gain ffmpeg/Rhubarb.
                    packet["alignment"] = await asyncio.to_thread(align_audio, packet["audio_base64"])
                    await authorize()
                await websocket.send_json(packet)
                if packet["type"] == "done":
                    return

        receiver, responder = asyncio.create_task(upstream()), asyncio.create_task(downstream())
        try:
            done, _ = await asyncio.wait([receiver, responder], timeout=24 if kind == "stt" else 120,
                                         return_when=asyncio.FIRST_COMPLETED)
            if not done:
                raise TimeoutError("Relay speech deadline")
            for task in done:
                task.result()
            if not responder.done():
                await asyncio.wait_for(responder, 20)
        finally:
            for task in (receiver, responder):
                task.cancel()
            for task in (receiver, responder):
                with suppress(asyncio.CancelledError, Exception):
                    await task
