from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from flask import Flask, jsonify, request
from google.cloud import speech_v1 as speech
from google.cloud import texttospeech_v1 as tts

app = Flask(__name__)
MAX_AUDIO_BYTES = 7 * 1024 * 1024
MAX_TEXT_CHARS = 4000
ALLOWED_ENCODINGS = {
    "LINEAR16": speech.RecognitionConfig.AudioEncoding.LINEAR16,
    "MP3": speech.RecognitionConfig.AudioEncoding.MP3,
    "OGG_OPUS": speech.RecognitionConfig.AudioEncoding.OGG_OPUS,
    "WEBM_OPUS": speech.RecognitionConfig.AudioEncoding.WEBM_OPUS,
}


def _secret() -> bytes:
    value = os.environ.get("AK_RELAY_HMAC", "").strip()
    if not value:
        raise RuntimeError("relay secret is not configured")
    return value.encode("utf-8")


def _verify(raw: bytes) -> bool:
    stamp = request.headers.get("X-AK-Timestamp", "").strip()
    supplied = request.headers.get("X-AK-Signature", "").strip()
    if not stamp or not supplied:
        return False
    try:
        ts = int(stamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > 300:
        return False
    expected = hmac.new(_secret(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    if supplied.startswith("sha256="):
        supplied = supplied[7:]
    return hmac.compare_digest(expected, supplied)


def _json_body() -> tuple[dict[str, Any] | None, Any | None]:
    raw = request.get_data(cache=True)
    if not _verify(raw):
        return None, (jsonify({"detail": "invalid relay authentication"}), 401)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return None, (jsonify({"detail": "invalid JSON"}), 400)
    if not isinstance(data, dict):
        return None, (jsonify({"detail": "JSON object required"}), 400)
    return data, None


@app.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "ak-world-speech-relay",
        "raw_audio_stored": False,
        "service_account_json_key": False,
    })


@app.post("/tts")
def synthesize():
    data, error = _json_body()
    if error:
        return error
    text = str(data.get("text") or "").strip()
    language = str(data.get("language_code") or "en-US").strip()
    voice_name = str(data.get("voice_name") or "").strip()
    if not text or len(text) > MAX_TEXT_CHARS:
        return jsonify({"detail": "text length is invalid"}), 422

    client = tts.TextToSpeechClient()
    voice_kwargs: dict[str, Any] = {
        "language_code": language,
        "ssml_gender": tts.SsmlVoiceGender.FEMALE,
    }
    if voice_name:
        voice_kwargs["name"] = voice_name
    response = client.synthesize_speech(
        input=tts.SynthesisInput(text=text),
        voice=tts.VoiceSelectionParams(**voice_kwargs),
        audio_config=tts.AudioConfig(
            audio_encoding=tts.AudioEncoding.MP3,
            speaking_rate=float(data.get("speaking_rate") or 1.0),
            pitch=float(data.get("pitch") or 0.0),
        ),
    )
    return jsonify({
        "audio_base64": base64.b64encode(response.audio_content).decode("ascii"),
        "mime_type": "audio/mpeg",
        "language_code": language,
        "raw_audio_stored": False,
    })


@app.post("/stt")
def transcribe():
    data, error = _json_body()
    if error:
        return error
    audio_b64 = str(data.get("audio_base64") or "")
    encoding_name = str(data.get("encoding") or "LINEAR16").upper()
    language = str(data.get("language_code") or "en-US").strip()
    if encoding_name not in ALLOWED_ENCODINGS:
        return jsonify({"detail": "unsupported audio encoding"}), 422
    try:
        audio = base64.b64decode(audio_b64, validate=True)
    except Exception:
        return jsonify({"detail": "invalid audio payload"}), 422
    if not audio or len(audio) > MAX_AUDIO_BYTES:
        return jsonify({"detail": "audio size is invalid"}), 422

    kwargs: dict[str, Any] = {
        "encoding": ALLOWED_ENCODINGS[encoding_name],
        "language_code": language,
        "enable_automatic_punctuation": True,
    }
    rate = int(data.get("sample_rate_hertz") or 0)
    if rate > 0:
        kwargs["sample_rate_hertz"] = rate
    client = speech.SpeechClient()
    response = client.recognize(
        config=speech.RecognitionConfig(**kwargs),
        audio=speech.RecognitionAudio(content=audio),
    )
    chunks = []
    confidence = 0.0
    for result in response.results:
        if not result.alternatives:
            continue
        best = result.alternatives[0]
        chunks.append(best.transcript.strip())
        confidence = max(confidence, float(best.confidence or 0.0))
    return jsonify({
        "transcript": " ".join(x for x in chunks if x).strip(),
        "confidence": confidence,
        "language_code": language,
        "raw_audio_stored": False,
    })
