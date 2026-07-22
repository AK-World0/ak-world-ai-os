from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.astra_identity import ASTRA_IDENTITY_INSTRUCTION


class AstraRealtimeError(RuntimeError):
    pass


@dataclass(frozen=True)
class RealtimeClientSecret:
    value: str
    expires_at: int | None
    request_id: str | None
    session: dict[str, Any]


@dataclass(frozen=True)
class RealtimeCallAnswer:
    sdp: str
    request_id: str | None


def _normalize_sdp(value: str) -> str:
    cleaned = value.lstrip("\ufeff").replace("\x00", "").strip()
    if cleaned.startswith("{"):
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AstraRealtimeError("Realtime provider returned an unreadable WebRTC answer") from exc
        if isinstance(payload, dict):
            cleaned = str(payload.get("sdp") or payload.get("answer_sdp") or "").strip()
    if "\\r\\n" in cleaned and "\n" not in cleaned:
        cleaned = cleaned.replace("\\r\\n", "\r\n").replace("\\n", "\n")
    lines = [line.strip() for line in cleaned.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]
    if not lines or lines[0] != "v=0" or not any(line.startswith("m=audio") for line in lines):
        raise AstraRealtimeError("Realtime provider returned an invalid WebRTC answer")
    if any(not re.match(r"^[a-z]=", line) for line in lines):
        raise AstraRealtimeError("Realtime provider returned a malformed WebRTC answer")
    return "\r\n".join(lines) + "\r\n"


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
            + " Speak naturally, warmly, and clearly. At the start of every turn, detect the language and script used in the user's latest spoken message, then reply in that same language and script. "
            + "If the user mixes languages, mirror the dominant language naturally. For Roman Urdu, continue in Roman Urdu unless the user asks for another script. Keep spoken answers concise unless detail is requested. "
            + "Never claim to be ChatGPT or OpenAI. Do not claim external actions were completed."
        ),
    }


async def create_realtime_client_secret(
    *,
    user_id: str,
    settings: Settings | None = None,
) -> RealtimeClientSecret:
    active = settings or get_settings()
    if not active.astra_realtime_enabled:
        raise AstraRealtimeError("Astra Live Voice is not enabled")
    if not active.openai_api_key:
        raise AstraRealtimeError("Astra Live Voice provider is not configured")

    safety_id = hashlib.sha256(f"astra:{user_id}".encode("utf-8")).hexdigest()
    try:
        async with httpx.AsyncClient(timeout=active.astra_realtime_request_timeout_seconds) as client:
            response = await client.post(
                f"{active.openai_api_base_url.rstrip('/')}/realtime/client_secrets",
                headers={
                    "Authorization": f"Bearer {active.openai_api_key}",
                    "Content-Type": "application/json",
                    "OpenAI-Safety-Identifier": safety_id,
                },
                json={"session": _session_config(active)},
            )
    except httpx.HTTPError as exc:
        raise AstraRealtimeError("Astra Live Voice could not reach the realtime provider") from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise AstraRealtimeError("Realtime provider returned an unreadable token response") from exc
    if response.is_error:
        detail = payload.get("error") if isinstance(payload, dict) else payload
        if isinstance(detail, dict):
            detail = detail.get("message") or detail
        raise AstraRealtimeError(
            f"Astra Live Voice token request failed ({response.status_code}): {str(detail)[:300]}"
        )
    if not isinstance(payload, dict):
        raise AstraRealtimeError("Realtime provider returned an invalid token response")
    value = str(payload.get("value") or "").strip()
    if not value:
        raise AstraRealtimeError("Realtime provider did not return a temporary client token")
    expires_raw = payload.get("expires_at")
    try:
        expires_at = int(expires_raw) if expires_raw is not None else None
    except (TypeError, ValueError):
        expires_at = None
    session = payload.get("session") if isinstance(payload.get("session"), dict) else {}
    return RealtimeClientSecret(
        value=value,
        expires_at=expires_at,
        request_id=response.headers.get("x-request-id"),
        session=session,
    )


async def create_realtime_call_answer(
    *,
    offer_sdp: str,
    user_id: str,
    settings: Settings | None = None,
) -> RealtimeCallAnswer:
    active = settings or get_settings()
    if not active.astra_realtime_enabled:
        raise AstraRealtimeError("Astra Live Voice is not enabled")
    if not active.openai_api_key:
        raise AstraRealtimeError("Astra Live Voice provider is not configured")
    normalized_offer = offer_sdp.lstrip("\ufeff").replace("\x00", "").strip()
    if len(normalized_offer) > 120_000 or not normalized_offer.startswith("v=0") or "m=audio" not in normalized_offer:
        raise AstraRealtimeError("Browser supplied an invalid WebRTC offer")

    safety_id = hashlib.sha256(f"astra:{user_id}".encode("utf-8")).hexdigest()
    multipart = {
        "sdp": (None, normalized_offer, "application/sdp"),
        "session": (None, json.dumps(_session_config(active)), "application/json"),
    }
    try:
        async with httpx.AsyncClient(timeout=active.astra_realtime_request_timeout_seconds) as client:
            response = await client.post(
                f"{active.openai_api_base_url.rstrip('/')}/realtime/calls",
                headers={
                    "Authorization": f"Bearer {active.openai_api_key}",
                    "OpenAI-Safety-Identifier": safety_id,
                },
                files=multipart,
            )
    except httpx.HTTPError as exc:
        raise AstraRealtimeError("Astra Live Voice could not reach the realtime provider") from exc

    if response.is_error:
        detail = response.text
        try:
            payload = response.json()
            if isinstance(payload, dict):
                error = payload.get("error")
                if isinstance(error, dict):
                    detail = str(error.get("message") or error)
        except ValueError:
            pass
        raise AstraRealtimeError(
            f"Astra Live Voice session request failed ({response.status_code}): {detail[:300]}"
        )
    return RealtimeCallAnswer(
        sdp=_normalize_sdp(response.text),
        request_id=response.headers.get("x-request-id"),
    )
