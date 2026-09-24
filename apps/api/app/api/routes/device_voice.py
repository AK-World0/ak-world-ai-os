from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.routes.device_push import _authenticate_device
from app.core.config import get_settings
from app.core.dependencies import DbSession
from app.models import AIWorkspaceConversation, Tenant, User
from app.services.access import get_membership_for_workspace
from app.services.audit import record_audit_event
from app.services.knowledge_retrieval import RetrievalActor
from app.services.research_intelligence import (
    ResearchIntelligenceError,
    create_conversation,
    execute_workspace_turn,
)

router = APIRouter(prefix="/device-voice", tags=["device-voice"])

Language = Literal["en", "roman_ur", "ur", "hi"]
DEFAULT_PROFILE: dict[str, Any] = {
    "assistant_name": "Executive Companion",
    "preferred_language": "roman_ur",
    "use_company_brain": True,
    "voice_gender": "female",
    "speech_language_code": "ur-IN",
}
LANGUAGE_CODES = {"en": "en-US", "roman_ur": "ur-IN", "ur": "ur-IN", "hi": "hi-IN"}
LANGUAGE_INSTRUCTIONS = {
    "en": "Reply in clear natural English.",
    "roman_ur": "Jawab natural Roman Urdu mein Latin script mein do. Urdu/Hindi script use na karo jab tak user khud na maange.",
    "ur": "Jawab fitri Urdu script mein do.",
    "hi": "Jawab prakritik Hindi Devanagari mein do.",
}


class VoiceProfileUpdate(BaseModel):
    assistant_name: str = Field(default="Executive Companion", min_length=1, max_length=60)
    preferred_language: Language = "roman_ur"
    use_company_brain: bool = True


class VoiceAudioRequest(BaseModel):
    audio_base64: str = Field(min_length=8, max_length=12_000_000)
    encoding: str = Field(default="WEBM_OPUS", max_length=32)
    sample_rate_hertz: int = Field(default=0, ge=0, le=96_000)
    language_code: str = Field(default="en-US", min_length=2, max_length=20)


class VoiceTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    preferred_language: Language = "roman_ur"


class VoiceTurnRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    preferred_language: Language = "roman_ur"
    use_company_brain: bool = True
    idempotency_key: str | None = Field(default=None, max_length=180)


def _profile(device) -> dict[str, Any]:
    meta = dict(device.device_metadata or {})
    saved = meta.get("voice_companion")
    merged = dict(DEFAULT_PROFILE)
    if isinstance(saved, dict):
        merged.update({k: v for k, v in saved.items() if k in DEFAULT_PROFILE or k == "conversation_id"})
    return merged


def _save_profile(device, profile: dict[str, Any]) -> None:
    meta = dict(device.device_metadata or {})
    meta["voice_companion"] = profile
    device.device_metadata = meta


def _relay_secret() -> bytes:
    path = Path(get_settings().fcm_relay_hmac_file)
    value = path.read_bytes().strip()
    if not value:
        raise RuntimeError("Speech relay HMAC secret is unavailable")
    return value


def _relay(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    base = os.getenv("SPEECH_RELAY_URL", "").strip().rstrip("/")
    if not base.startswith("https://"):
        raise RuntimeError("Speech relay URL is not configured")
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    stamp = str(int(time.time()))
    signature = hmac.new(_relay_secret(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    response = httpx.post(
        base + path,
        content=raw,
        headers={
            "content-type": "application/json",
            "X-AK-Timestamp": stamp,
            "X-AK-Signature": "sha256=" + signature,
        },
        timeout=60.0,
    )
    try:
        data = response.json()
    except Exception as exc:
        raise RuntimeError("Speech relay returned invalid JSON") from exc
    if response.status_code >= 400:
        detail = str(data.get("detail") or "Speech relay request failed")
        raise RuntimeError(detail[:500])
    return data


def _speech_code(language: Language) -> str:
    return LANGUAGE_CODES.get(language, "en-US")


@router.get("/profile")
def get_profile(db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    return _profile(device)


@router.put("/profile")
def update_profile(payload: VoiceProfileUpdate, db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    previous = _profile(device)
    updated = {
        **previous,
        "assistant_name": payload.assistant_name.strip(),
        "preferred_language": payload.preferred_language,
        "use_company_brain": payload.use_company_brain,
        "voice_gender": "female",
        "speech_language_code": _speech_code(payload.preferred_language),
    }
    _save_profile(device, updated)
    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice_profile.updated",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={"preferred_language": payload.preferred_language, "voice_gender": "female"},
    )
    db.commit()
    return updated


@router.post("/transcribe")
def transcribe(payload: VoiceAudioRequest, db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    try:
        result = _relay("/stt", payload.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Speech transcription temporarily unavailable: {str(exc)[:300]}") from exc
    transcript = str(result.get("transcript") or "").strip()
    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice.transcribed",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={
            "language_code": payload.language_code,
            "encoding": payload.encoding,
            "audio_base64_chars": len(payload.audio_base64),
            "transcript_chars": len(transcript),
            "raw_audio_persisted": False,
        },
    )
    db.commit()
    return {"transcript": transcript, "confidence": result.get("confidence", 0.0), "raw_audio_persisted": False}


@router.post("/synthesize")
def synthesize(payload: VoiceTextRequest, db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    try:
        result = _relay("/tts", {"text": payload.text, "language_code": _speech_code(payload.preferred_language)})
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Speech synthesis temporarily unavailable: {str(exc)[:300]}") from exc
    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice.synthesized",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={"preferred_language": payload.preferred_language, "text_chars": len(payload.text), "raw_audio_persisted": False},
    )
    db.commit()
    return {"audio_base64": result.get("audio_base64", ""), "mime_type": result.get("mime_type", "audio/mpeg")}


@router.post("/turn")
def voice_turn(payload: VoiceTurnRequest, db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    user = db.get(User, device.owner_user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Device owner is unavailable")

    tenant = db.get(Tenant, device.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=409, detail="Device workspace is unavailable")
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug)
    if membership is None:
        raise HTTPException(status_code=403, detail="Device owner no longer has workspace access")
    permissions = {p.code for p in membership.role.permissions}
    if not user.is_platform_admin and "ai.execute" not in permissions:
        raise HTTPException(status_code=403, detail="Device owner cannot execute AI turns")
    use_brain = bool(payload.use_company_brain and (user.is_platform_admin or "brain.retrieve" in permissions))

    profile = _profile(device)
    conversation = None
    conversation_id = str(profile.get("conversation_id") or "").strip()
    if conversation_id:
        conversation = db.get(AIWorkspaceConversation, conversation_id)
        if conversation is not None and (
            conversation.tenant_id != device.tenant_id
            or conversation.created_by_user_id != user.id
            or conversation.status != "active"
        ):
            conversation = None
    if conversation is None:
        conversation = create_conversation(
            db,
            tenant_id=device.tenant_id,
            user_id=user.id,
            title="Executive Companion Voice",
            mode="assistant",
            metadata={"surface": "executive-companion", "device_id": device.id, "voice": True},
        )
        profile["conversation_id"] = conversation.id
        _save_profile(device, profile)
        db.add(device)
        db.commit()

    actor = RetrievalActor(
        user_id=user.id,
        role_code=membership.role.code,
        permission_codes=frozenset(permissions),
        is_platform_admin=user.is_platform_admin,
    )
    instruction = LANGUAGE_INSTRUCTIONS[payload.preferred_language]
    content = f"{instruction}\n\nUser voice request:\n{payload.content.strip()}"
    try:
        _user_message, assistant_message, execution, model, provider = execute_workspace_turn(
            db,
            tenant_id=device.tenant_id,
            user_id=user.id,
            conversation=conversation,
            content=content,
            actor=actor,
            use_company_brain=use_brain,
            brain_limit=5,
            idempotency_key=payload.idempotency_key or f"voice-{device.id}-{uuid4()}",
            metadata={
                "surface": "executive-companion",
                "voice_turn": True,
                "preferred_language": payload.preferred_language,
                "external_actions": False,
            },
        )
    except ResearchIntelligenceError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="AI response is temporarily unavailable; transcription remains available.") from exc

    response_text = str(assistant_message.content or "").strip()
    audio_base64 = ""
    tts_available = False
    try:
        speech = _relay("/tts", {"text": response_text[:4000], "language_code": _speech_code(payload.preferred_language)})
        audio_base64 = str(speech.get("audio_base64") or "")
        tts_available = bool(audio_base64)
    except Exception:
        tts_available = False

    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=user.id,
        action="device.voice.turn.completed",
        resource_type="ai_workspace_conversation",
        resource_id=conversation.id,
        metadata={
            "device_id": device.id,
            "execution_id": execution.id,
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "preferred_language": payload.preferred_language,
            "company_brain_requested": use_brain,
            "tts_available": tts_available,
            "external_actions": False,
        },
    )
    db.commit()
    return {
        "conversation_id": conversation.id,
        "response_text": response_text,
        "audio_base64": audio_base64,
        "mime_type": "audio/mpeg",
        "execution_id": execution.id,
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "tts_available": tts_available,
        "external_actions": False,
    }
