from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import httpx

from app.core.config import Settings, get_settings
from app.services.astra_identity import ASTRA_IDENTITY_INSTRUCTION


class AstraRealtimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class RealtimeCallAnswer:
    sdp: str
    request_id: str | None


def _session_config(settings: Settings) -> dict[str, object]:
    return {
        "type": "realtime",
        "model": settings.astra_realtime_model,
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "noise_reduction": {"type": "near_field"},
                "transcription": {"model": "gpt-4o-mini-transcribe"},
                "turn_detection": {
                    "type": "semantic_vad",
                    "create_response": True,
                    "interrupt_response": True,
                },
            },
            "output": {
                "voice": settings.astra_realtime_voice,
            },
        },
        "instructions": (
            ASTRA_IDENTITY_INSTRUCTION
            + " Speak naturally, warmly, and clearly. Detect the user's language automatically and reply in the same language. "
            + "For Roman Urdu, continue in Roman Urdu unless the user asks for another script. Keep spoken answers concise unless detail is requested. "
            + "Never claim to be ChatGPT or OpenAI. Do not claim external actions were completed."
        ),
    }


async def create_realtime_call(*, offer_sdp: str, user_id: str, settings: Settings | None = None) -> RealtimeCallAnswer:
    active = settings or get_settings()
    if not active.astra_realtime_enabled:
        raise AstraRealtimeError("Astra Live Voice is not enabled")
    if not active.openai_api_key:
        raise AstraRealtimeError("Astra Live Voice provider is not configured")
    if not offer_sdp.strip() or len(offer_sdp) > 200_000:
        raise AstraRealtimeError("Invalid WebRTC session offer")

    files = {
        "sdp": (None, offer_sdp, "application/sdp"),
        "session": (None, json.dumps(_session_config(active)), "application/json"),
    }
    safety_id = hashlib.sha256(f"astra:{user_id}".encode("utf-8")).hexdigest()
    try:
        async with httpx.AsyncClient(timeout=active.astra_realtime_request_timeout_seconds) as client:
            response = await client.post(
                f"{active.openai_api_base_url.rstrip('/')}/realtime/calls",
                headers={
                    "Authorization": f"Bearer {active.openai_api_key}",
                    "OpenAI-Safety-Identifier": safety_id,
                },
                files=files,
            )
    except httpx.HTTPError as exc:
        raise AstraRealtimeError("Astra Live Voice could not reach the realtime provider") from exc

    if response.is_error:
        raise AstraRealtimeError(f"Astra Live Voice session failed ({response.status_code})")
    answer = response.text.strip()
    if not answer.startswith("v=0"):
        raise AstraRealtimeError("Realtime provider returned an invalid SDP answer")
    return RealtimeCallAnswer(sdp=answer, request_id=response.headers.get("x-request-id"))
