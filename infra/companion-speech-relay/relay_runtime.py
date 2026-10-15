"""ASGI streaming extension; mount the unchanged, existing Flask endpoints."""
import asyncio
import re

from fastapi import FastAPI, WebSocket
from starlette.middleware.wsgi import WSGIMiddleware

from main import app as legacy, _secret
from relay_auth import ReplayGuard
from stream_providers import LANGUAGES, recognize_google, synthesize_google

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
guard = ReplayGuard()
active = set()


def validate_payload(kind, payload):
    if payload.get("language_code") not in LANGUAGES:
        raise ValueError("Unsupported speech language")
    if kind == "stt":
        if set(payload) != {"language_code"}:
            raise ValueError("Invalid recognition configuration")
    else:
        allowed = {"text", "language_code", "voice_name", "speaking_rate", "pitch"}
        voice, text = payload.get("voice_name"), payload.get("text")
        if (set(payload) - allowed or not isinstance(text, str) or not text.strip() or
                len(text) > 4000 or len(text.encode()) > 15000 or not isinstance(voice, str) or
                not re.fullmatch(re.escape(payload["language_code"]) + r"-Chirp3-HD-[A-Za-z]{1,40}", voice)):
            raise ValueError("Invalid synthesis configuration")


@app.get("/stream/capabilities")
async def capabilities():
    return {"protocol": "ak_hmac_stream_v1", "stt": True, "tts": True,
            "pcm_sample_rate": 16000, "tts_sample_rate": 24000,
            "google_identity": "cloud_run", "raw_audio_stored": False}


async def handle(websocket, kind):
    # No browser is allowed to call the relay directly, even with a stolen device token.
    if websocket.headers.get("origin") or len(active) >= 32:
        await websocket.close(code=4403)
        return
    token = object()
    active.add(token)
    try:
        await websocket.accept()
        raw = await asyncio.wait_for(websocket.receive_text(), 5)
        try:
            payload = guard.verify(raw, "/stream/" + kind, _secret())
            validate_payload(kind, payload)
        except (ValueError, TypeError, RuntimeError):
            await websocket.close(code=4403)
            return

        async def authorize():
            if token not in active:
                raise ConnectionError("Stream closed")

        if kind == "stt":
            await asyncio.wait_for(recognize_google(websocket, payload["language_code"], authorize), 24)
        else:
            await asyncio.wait_for(synthesize_google(websocket, payload, authorize), 120)
        await websocket.close(code=1000)
    except Exception:
        # Do not leak provider credentials, exception content, audio, or user text.
        try:
            await websocket.send_json({"type": "error", "detail": "stream unavailable"})
            await websocket.close(code=1011)
        except Exception:
            pass
    finally:
        active.discard(token)


@app.websocket("/stream/stt")
async def stt(websocket: WebSocket):
    await handle(websocket, "stt")


@app.websocket("/stream/tts")
async def tts(websocket: WebSocket):
    await handle(websocket, "tts")


app.mount("/", WSGIMiddleware(legacy))
