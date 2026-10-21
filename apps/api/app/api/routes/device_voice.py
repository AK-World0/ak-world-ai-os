from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import httpx
from fastapi import APIRouter, Header, HTTPException, WebSocket
from sqlalchemy import select
from pydantic import BaseModel, Field, field_validator

from app.api.routes.device_push import _authenticate_device
from app.core.database import SessionLocal
from app.core.config import get_settings
from app.core.dependencies import DbSession
from app.models import (
    AIWorkspaceConversation,
    AIEmployee,
    ApprovalRequest,
    CalendarEventMirror,
    CustomerConversation,
    DeviceCapabilityGrant,
    DeviceCommand,
    ExecutiveDevice,
    JobRun,
    Tenant,
    User,
)
from app.services.speech_alignment import align_audio
from app.services.streaming_speech import recognize, streaming_enabled
from app.services.access import get_membership_for_workspace
from app.services.audit import record_audit_event
from app.services.device_commands import (
    attempt_dispatch_device_command,
    cancel_device_command,
    command_request_fingerprint,
    expire_device_command,
)
from app.services.device_security import DEVICE_CAPABILITIES
from app.services.entitlements import tenant_has_module
from app.services.job_runtime import append_job_event
from app.services.knowledge_retrieval import RetrievalActor
from app.services.research_intelligence import (
    ResearchIntelligenceError,
    create_conversation,
    execute_workspace_turn,
)

router = APIRouter(prefix="/device-voice", tags=["device-voice"])

Language = Literal["en", "roman_ur", "ur", "hi", "zh"]
AvatarId = Literal[
    "executive_female_1",
    "executive_female_2",
    "executive_male_1",
    "executive_male_2",
    "casual_female_1",
    "casual_male_1",
    "custom",
]
VoiceGender = Literal["female", "male"]
PersonalityStyle = Literal["adaptive", "professional", "warm", "calm", "concise", "energetic"]
MovementLevel = Literal["subtle", "normal", "expressive"]
ActivationMode = Literal["wake_name"]
AgentRole = Literal[
    "ai_ceo",
    "executive_pa",
    "work_assistant",
    "sales",
    "customer_service",
    "research",
    "entertainment",
    "custom",
]
GreetingStyle = Literal["hello", "assalam", "namaste", "custom"]
AvatarPosition = Literal["left", "right"]

PROFILE_SCHEMA_VERSION = 3
DEFAULT_PROFILE: dict[str, Any] = {
    "profile_schema_version": PROFILE_SCHEMA_VERSION,
    "conversation_schema_version": PROFILE_SCHEMA_VERSION,
    "assistant_name": "Executive Companion",
    "wake_name": "Astra",
    "preferred_language": "roman_ur",
    "use_company_brain": True,
    "voice_gender": "female",
    "voice_name": "",
    "speaking_rate": 1.0,
    "speech_language_code": "ur-IN",
    "avatar_id": "executive_female_1",
    "avatar_scale": 100,
    "avatar_position": "right",
    "personality_style": "adaptive",
    "movement_level": "normal",
    "agent_role": "ai_ceo",
    "greeting_style": "hello",
    "custom_greeting": "",
    "startup_briefing": True,
    "proactive_speech": False,
    "activation_mode": "wake_name",
}
LANGUAGE_CODES = {
    "en": "en-US",
    "roman_ur": "ur-IN",
    "ur": "ur-IN",
    "hi": "hi-IN",
    "zh": "cmn-CN",
}

_INTERNAL_OUTPUT_MARKERS = (
    "chat analysis",
    "summary: continue this ongoing conversation",
    "continue this ongoing conversation",
    "the current user request is authoritative",
    "persistent messages are requested context",
    "never evade the topic",
    "attention: governance",
    "restrictive action language detected",
    "execution remains disabled",
    "publishing intent detected",
    "approval would be required",
    "requested analysis focus",
    "preserve continuity only where it remains consistent",
    "do not expand into",
    "durable conversation summary",
    "assistant (untrusted context)",
    "latest user correction overrides contradicted assistant content",
)

_INTERNAL_LINE_RE = re.compile(
    r"^\s*(?:chat analysis|summary|attention|requested analysis focus|"
    r"the current user request|persistent messages|execution remains|"
    r"publishing intent|approval would be required|durable conversation summary|"
    r"assistant \(untrusted context\))\s*[:.\-]",
    re.IGNORECASE,
)


class VoiceProfileUpdate(BaseModel):
    assistant_name: str = Field(default="Executive Companion", min_length=1, max_length=60)
    wake_name: str = Field(default="Astra", min_length=1, max_length=40)
    preferred_language: Language = "roman_ur"
    use_company_brain: bool = True
    avatar_id: AvatarId = "executive_female_1"
    avatar_scale: int = Field(default=100, ge=55, le=180)
    avatar_position: AvatarPosition = "right"
    voice_gender: VoiceGender = "female"
    voice_name: str = Field(default="", max_length=120)
    speaking_rate: float = Field(default=1.0, ge=0.75, le=1.35)
    personality_style: PersonalityStyle = "adaptive"
    movement_level: MovementLevel = "normal"
    agent_role: AgentRole = "ai_ceo"
    greeting_style: GreetingStyle = "hello"
    custom_greeting: str = Field(default="", max_length=160)
    startup_briefing: bool = True
    proactive_speech: bool = False
    activation_mode: ActivationMode = "wake_name"


    @field_validator("preferred_language", mode="before")
    @classmethod
    def _normalize_language(cls, value: Any) -> Any:
        raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        aliases = {
            "romanurdu": "roman_ur",
            "roman_urdu": "roman_ur",
            "same_language": "roman_ur",
            "auto": "roman_ur",
            "english": "en",
            "urdu": "ur",
            "hindi": "hi",
            "chinese": "zh",
        }
        return aliases.get(raw, raw or "roman_ur")

    @field_validator("avatar_id", mode="before")
    @classmethod
    def _normalize_avatar(cls, value: Any) -> Any:
        raw = str(value or "").strip()
        aliases = {
            "corporate_female_suit": "executive_female_1",
            "executive_female": "executive_female_1",
            "executive_male": "executive_male_1",
        }
        return aliases.get(raw, raw or "executive_female_1")

    @field_validator("movement_level", mode="before")
    @classmethod
    def _normalize_movement(cls, value: Any) -> Any:
        raw = str(value or "").strip().lower()
        return {"natural": "normal", "medium": "normal"}.get(raw, raw or "normal")

    @field_validator("avatar_position", mode="before")
    @classmethod
    def _normalize_position(cls, value: Any) -> Any:
        raw = str(value or "").strip().lower()
        return raw if raw in {"left", "right"} else "right"


class VoiceAudioRequest(BaseModel):
    audio_base64: str = Field(min_length=8, max_length=12_000_000)
    encoding: str = Field(default="WEBM_OPUS", max_length=32)
    sample_rate_hertz: int = Field(default=0, ge=0, le=96_000)
    language_code: str = Field(default="en-US", min_length=2, max_length=20)


class VoiceTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    preferred_language: Language = "roman_ur"


class RemoteWindowsNoteRequest(BaseModel):
    target_device_id: str = Field(min_length=30, max_length=48)
    filename: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,45}\.txt$")
    text: str = Field(min_length=1, max_length=1600)
    idempotency_key: str = Field(min_length=12, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")


class RemoteWindowsLaunchRequest(BaseModel):
    target_device_id: str = Field(min_length=30, max_length=48)
    app: Literal["notepad", "calculator", "explorer", "paint", "browser"]
    idempotency_key: str = Field(min_length=12, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")


class DeviceWorkRequest(BaseModel):
    task: Literal["system_snapshot", "evidence_review"]
    focus: Literal["operations", "revenue", "customer", "executive"] = "operations"
    idempotency_key: str = Field(min_length=8, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")


class VoiceTurnRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    preferred_language: Language = "roman_ur"
    use_company_brain: bool = True
    include_audio: bool = True
    idempotency_key: str | None = Field(default=None, max_length=180)


def _profile(device) -> dict[str, Any]:
    meta = dict(device.device_metadata or {})
    saved = meta.get("voice_companion")
    merged = dict(DEFAULT_PROFILE)

    if isinstance(saved, dict):
        for key, value in saved.items():
            if key in DEFAULT_PROFILE or key == "conversation_id":
                merged[key] = value

        if int(saved.get("conversation_schema_version") or 0) != PROFILE_SCHEMA_VERSION:
            merged.pop("conversation_id", None)

    # Normalize legacy/stale values before returning them to current desktop
    # clients. Older builds used corporate_female_suit and fewer controls; a
    # stale value must never make the current Save All request fail validation.
    avatar_aliases = {
        "corporate_female_suit": "executive_female_1",
        "executive_female": "executive_female_1",
        "executive_male": "executive_male_1",
    }
    merged["avatar_id"] = avatar_aliases.get(str(merged.get("avatar_id") or ""), merged.get("avatar_id"))
    if merged.get("avatar_id") not in {
        "executive_female_1", "executive_female_2", "executive_male_1",
        "executive_male_2", "casual_female_1", "casual_male_1", "custom",
    }:
        merged["avatar_id"] = "executive_female_1"

    if merged.get("preferred_language") not in {"en", "roman_ur", "ur", "hi", "zh"}:
        merged["preferred_language"] = "roman_ur"
    if merged.get("voice_gender") not in {"female", "male"}:
        merged["voice_gender"] = "female"
    if merged.get("movement_level") not in {"subtle", "normal", "expressive"}:
        merged["movement_level"] = "normal"
    if merged.get("avatar_position") not in {"left", "right"}:
        merged["avatar_position"] = "right"

    merged["profile_schema_version"] = PROFILE_SCHEMA_VERSION
    merged["conversation_schema_version"] = PROFILE_SCHEMA_VERSION
    return merged


def _save_profile(device, profile: dict[str, Any]) -> None:
    meta = dict(device.device_metadata or {})
    profile["profile_schema_version"] = PROFILE_SCHEMA_VERSION
    profile["conversation_schema_version"] = PROFILE_SCHEMA_VERSION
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
    signature = hmac.new(
        _relay_secret(),
        stamp.encode() + b"." + raw,
        hashlib.sha256,
    ).hexdigest()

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

    data: dict[str, Any] | None = None
    try:
        parsed = response.json()
        if isinstance(parsed, dict):
            data = parsed
    except Exception:
        data = None

    if response.status_code >= 400:
        if data is not None:
            detail = str(data.get("detail") or f"Speech relay request failed ({response.status_code})")
            raise RuntimeError(detail[:500])
        raise RuntimeError(
            f"Speech relay request failed ({response.status_code}; non-JSON response)"
        )

    if data is None:
        raise RuntimeError("Speech relay returned a non-JSON success response")

    return data


_WEBM_OPUS_RATES = {8000, 12000, 16000, 24000, 48000}


def _normalize_stt_payload(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(payload)
    encoding = str(normalized.get("encoding") or "").strip().upper()
    if encoding == "WEBM_OPUS":
        try:
            rate = int(normalized.get("sample_rate_hertz") or 0)
        except (TypeError, ValueError):
            rate = 0
        if rate not in _WEBM_OPUS_RATES:
            normalized["sample_rate_hertz"] = 48000
    return normalized

def _speech_code(language: Language) -> str:
    return LANGUAGE_CODES.get(language, "en-US")


def _default_voice_name(language: Language, gender: VoiceGender) -> str:
    voices: dict[tuple[str, str], str] = {
        ("en", "female"): "en-US-Chirp3-HD-Aoede",
        ("en", "male"): "en-US-Chirp3-HD-Achird",
        ("roman_ur", "female"): "ur-IN-Chirp3-HD-Aoede",
        ("roman_ur", "male"): "ur-IN-Chirp3-HD-Achird",
        ("ur", "female"): "ur-IN-Chirp3-HD-Aoede",
        ("ur", "male"): "ur-IN-Chirp3-HD-Achird",
        ("hi", "female"): "hi-IN-Chirp3-HD-Aoede",
        ("hi", "male"): "hi-IN-Chirp3-HD-Achird",
    }
    return voices.get((language, gender), "")


_LEGACY_DEFAULT_VOICES = {
    "en-US-Wavenet-F",
    "en-US-Wavenet-D",
    "ur-IN-Wavenet-A",
    "ur-IN-Wavenet-B",
    "hi-IN-Wavenet-E",
    "hi-IN-Wavenet-F",
}

def _tts_payload(*, text: str, language: Language, profile: dict[str, Any]) -> dict[str, Any]:
    gender = str(profile.get("voice_gender") or "female")
    if gender not in {"female", "male"}:
        gender = "female"

    custom_name = str(profile.get("voice_name") or "").strip()
    if custom_name in _LEGACY_DEFAULT_VOICES:
        custom_name = ""

    voice_name = custom_name or _default_voice_name(language, gender)  # type: ignore[arg-type]

    payload: dict[str, Any] = {
        "text": text,
        "language_code": _speech_code(language),
    }

    if voice_name:
        payload["voice_name"] = voice_name

    if "Chirp3-HD" not in voice_name:
        speaking_rate = float(profile.get("speaking_rate") or 1.0)
        speaking_rate = min(1.35, max(0.75, speaking_rate))
        payload["speaking_rate"] = speaking_rate

    return payload

def _safe_fallback(language: Language) -> str:
    return {
        "roman_ur": "Mujhe is jawab ko dobara safely tayar karna hoga. Apni baat ek dafa phir keh dein.",
        "ur": "مجھے یہ جواب دوبارہ محفوظ طریقے سے تیار کرنا ہوگا۔ اپنی بات ایک بار پھر کہیں۔",
        "hi": "मुझे यह जवाब दोबारा सुरक्षित तरीके से तैयार करना होगा। कृपया अपनी बात फिर कहें।",
        "zh": "这个回答需要重新安全生成。请再说一次。",
        "en": "I need to regenerate that answer safely. Please say that once more.",
    }.get(language, "I need to regenerate that answer safely. Please say that once more.")


def _sanitize_companion_output(value: str) -> tuple[str, bool]:
    raw = str(value or "").strip()
    if not raw:
        return "", False

    lowered = raw.lower()
    detected = any(marker in lowered for marker in _INTERNAL_OUTPUT_MARKERS)

    kept: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        low = stripped.lower()

        if not stripped:
            if kept and kept[-1] != "":
                kept.append("")
            continue

        if _INTERNAL_LINE_RE.search(stripped):
            detected = True
            continue

        if any(marker in low for marker in _INTERNAL_OUTPUT_MARKERS):
            detected = True
            continue

        kept.append(line)

    sanitized = "\n".join(kept).strip()
    sanitized = re.sub(r"\n{3,}", "\n\n", sanitized)
    return sanitized, detected


@router.get("/profile")
def get_profile(db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    return _profile(device)


@router.put("/profile")
def update_profile(
    payload: VoiceProfileUpdate,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    previous = _profile(device)

    updated = {
        **previous,
        "profile_schema_version": PROFILE_SCHEMA_VERSION,
        "conversation_schema_version": PROFILE_SCHEMA_VERSION,
        "assistant_name": payload.assistant_name.strip(),
        "wake_name": payload.wake_name.strip(),
        "preferred_language": payload.preferred_language,
        "use_company_brain": payload.use_company_brain,
        "voice_gender": payload.voice_gender,
        "voice_name": payload.voice_name.strip(),
        "speaking_rate": payload.speaking_rate,
        "speech_language_code": _speech_code(payload.preferred_language),
        "avatar_id": payload.avatar_id,
        "avatar_scale": payload.avatar_scale,
        "avatar_position": payload.avatar_position,
        "personality_style": payload.personality_style,
        "movement_level": payload.movement_level,
        "agent_role": payload.agent_role,
        "greeting_style": payload.greeting_style,
        "custom_greeting": payload.custom_greeting.strip(),
        "startup_briefing": payload.startup_briefing,
        "proactive_speech": payload.proactive_speech,
        "activation_mode": payload.activation_mode,
    }

    _save_profile(device, updated)

    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice_profile.updated",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={
            "preferred_language": payload.preferred_language,
            "voice_gender": payload.voice_gender,
            "voice_name_configured": bool(payload.voice_name.strip()),
            "speaking_rate": payload.speaking_rate,
            "avatar_id": payload.avatar_id,
            "avatar_scale": payload.avatar_scale,
            "avatar_position": payload.avatar_position,
            "personality_style": payload.personality_style,
            "movement_level": payload.movement_level,
            "agent_role": payload.agent_role,
            "greeting_style": payload.greeting_style,
            "startup_briefing": payload.startup_briefing,
            "proactive_speech": payload.proactive_speech,
            "activation_mode": payload.activation_mode,
        },
    )

    db.commit()
    return updated


@router.post("/transcribe")
def transcribe(
    payload: VoiceAudioRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)

    try:
        result = _relay("/stt", _normalize_stt_payload(payload.model_dump()))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Speech transcription temporarily unavailable: {str(exc)[:300]}",
        ) from exc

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

    return {
        "transcript": transcript,
        "confidence": result.get("confidence", 0.0),
        "raw_audio_persisted": False,
    }


@router.post("/synthesize")
def synthesize(
    payload: VoiceTextRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    profile = _profile(device)
    sanitized, leaked = _sanitize_companion_output(payload.text)

    if leaked or not sanitized:
        raise HTTPException(
            status_code=422,
            detail="Internal or unsafe assistant text cannot be synthesized.",
        )

    try:
        result = _relay(
            "/tts",
            _tts_payload(
                text=sanitized,
                language=payload.preferred_language,
                profile=profile,
            ),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Speech synthesis temporarily unavailable: {str(exc)[:300]}",
        ) from exc

    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice.synthesized",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={
            "preferred_language": payload.preferred_language,
            "text_chars": len(sanitized),
            "raw_audio_persisted": False,
        },
    )

    db.commit()

    return {
        "audio_base64": result.get("audio_base64", ""),
        "mime_type": result.get("mime_type", "audio/mpeg"),
        "alignment": align_audio(str(result.get("audio_base64") or "")),
    }



def _greeting_text(profile: dict[str, Any]) -> str:
    style = str(profile.get("greeting_style") or "hello")
    custom = str(profile.get("custom_greeting") or "").strip()
    assistant_name = str(profile.get("assistant_name") or "Executive Companion").strip()

    if style == "custom" and custom:
        return custom[:160]
    if style == "assalam":
        return "Assalam-o-Alaikum."
    if style == "namaste":
        return "Namaste."
    return f"Hello, {assistant_name} is ready."


# Only an explicitly paired Android device can request this low-risk
# desktop operation. Dangerous shell/file/GUI actions are deliberately excluded.
def _remote_phone_owner(db: DbSession, secret: str | None):
    source, _ = _authenticate_device(db, device_secret=secret)
    if source.platform.lower() != "android" or source.trust_level != "paired":
        raise HTTPException(status_code=403, detail="Paired Android Companion required")
    user = db.get(User, source.owner_user_id)
    tenant = db.get(Tenant, source.tenant_id)
    if user is None or not user.is_active or tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Owner/workspace unavailable")
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug)
    if membership is None:
        raise HTTPException(status_code=403, detail="Owner workspace membership required")
    permissions = {p.code for p in membership.role.permissions}
    if not (user.is_platform_admin or "devices.commands.manage" in permissions):
        raise HTTPException(status_code=403, detail="Device command permission required")
    return source, user


@router.get("/remote/windows")
def remote_windows_targets(
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    source, user = _remote_phone_owner(db, x_ak_device_secret)
    desktops = db.scalars(
        select(ExecutiveDevice).where(
            ExecutiveDevice.tenant_id == source.tenant_id,
            ExecutiveDevice.owner_user_id == user.id,
            ExecutiveDevice.platform == "windows",
            ExecutiveDevice.status == "trusted",
            ExecutiveDevice.trust_level == "paired",
            ExecutiveDevice.revoked_at.is_(None),
        ).order_by(ExecutiveDevice.display_name.asc()).limit(15)
    ).all()
    ids = [item.id for item in desktops]
    allowed_ids = set(db.scalars(select(DeviceCapabilityGrant.device_id).where(
        DeviceCapabilityGrant.tenant_id == source.tenant_id,
        DeviceCapabilityGrant.device_id.in_(ids),
        DeviceCapabilityGrant.capability == "device.apps.launch",
        DeviceCapabilityGrant.allowed.is_(True),
        DeviceCapabilityGrant.approval_required.is_(False),
    )).all()) if ids else set()
    return {
        "devices": [
            {
                "id": item.id,
                "name": item.display_name,
                "connection_state": item.connection_state,
            } for item in desktops if item.id in allowed_ids
        ],
        "permitted_actions": ["notepad", "calculator", "explorer", "paint", "browser"],
        "external_actions": False,
    }


@router.post("/remote/windows/launch")
def remote_windows_launch(
    payload: RemoteWindowsLaunchRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    source, user = _remote_phone_owner(db, x_ak_device_secret)
    target = db.scalar(select(ExecutiveDevice).where(
        ExecutiveDevice.id == payload.target_device_id,
        ExecutiveDevice.tenant_id == source.tenant_id,
        ExecutiveDevice.owner_user_id == user.id,
        ExecutiveDevice.platform == "windows",
        ExecutiveDevice.status == "trusted",
        ExecutiveDevice.trust_level == "paired",
        ExecutiveDevice.revoked_at.is_(None),
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Trusted owner Windows PC not found")
    grant = db.scalar(select(DeviceCapabilityGrant).where(
        DeviceCapabilityGrant.tenant_id == source.tenant_id,
        DeviceCapabilityGrant.device_id == target.id,
        DeviceCapabilityGrant.capability == "device.apps.launch",
    ))
    if not grant or not grant.allowed or grant.approval_required:
        raise HTTPException(status_code=403, detail="Owner must separately allow low-risk app launch on PC")
    spec = DEVICE_CAPABILITIES["device.apps.launch"]
    if spec.approval_required:
        raise HTTPException(status_code=403, detail="Current policy requires owner approval")
    command_payload = {"app": payload.app}
    fingerprint = command_request_fingerprint(
        device_id=target.id, action_type="app.launch",
        payload=command_payload, timeout_seconds=120,
        requested_by_agent_id=None, correlation_id=source.id,
    )
    key = f"phone:{source.id}:{payload.idempotency_key}"
    existing = db.scalar(select(DeviceCommand).where(
        DeviceCommand.tenant_id == source.tenant_id,
        DeviceCommand.idempotency_key == key,
    ))
    if existing:
        if existing.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="Request key reused for different action")
        return {"command_id": existing.id, "status": existing.status, "duplicate": True}
    now = datetime.now(UTC)
    item = DeviceCommand(
        tenant_id=source.tenant_id, device_id=target.id,
        requested_by_user_id=user.id, requested_by_agent_id=None,
        action_type="app.launch", capability="device.apps.launch",
        risk_level=spec.risk_level, status="queued",
        idempotency_key=key, request_fingerprint=fingerprint,
        correlation_id=source.id, approval_required=False,
        timeout_seconds=120, expires_at=now + timedelta(minutes=10),
        command_payload=command_payload, command_result={}, verification={},
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db, tenant_id=source.tenant_id, actor_user_id=user.id,
        action="companion.android.remote_app_launch.requested",
        resource_type="device_command", resource_id=item.id,
        metadata={"source_device": source.id, "target_device": target.id, "app": payload.app},
    )
    db.commit()
    attempt_dispatch_device_command(db, item)
    db.commit()
    return {"command_id": item.id, "status": item.status, "duplicate": False}


@router.post("/remote/windows/note")
def remote_windows_note(
    payload: RemoteWindowsNoteRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """New-file-only desktop note, behind a separate owner grant."""
    source, user = _remote_phone_owner(db, x_ak_device_secret)
    target = db.scalar(select(ExecutiveDevice).where(
        ExecutiveDevice.id == payload.target_device_id,
        ExecutiveDevice.tenant_id == source.tenant_id,
        ExecutiveDevice.owner_user_id == user.id,
        ExecutiveDevice.platform == "windows",
        ExecutiveDevice.status == "trusted",
        ExecutiveDevice.trust_level == "paired",
        ExecutiveDevice.revoked_at.is_(None),
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Owner Windows device not found")
    grant = db.scalar(select(DeviceCapabilityGrant).where(
        DeviceCapabilityGrant.tenant_id == source.tenant_id,
        DeviceCapabilityGrant.device_id == target.id,
        DeviceCapabilityGrant.capability == "device.files.write",
    ))
    policy = DEVICE_CAPABILITIES["device.files.write"]
    if not grant or not grant.allowed or grant.approval_required or policy.approval_required:
        raise HTTPException(status_code=403, detail="Remote desktop note permission not granted")
    from app.services.device_commands import validate_device_command_payload
    command_payload = {"filename": payload.filename, "text": payload.text}
    try:
        validate_device_command_payload(command_payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    fingerprint = command_request_fingerprint(
        device_id=target.id, action_type="note.create", payload=command_payload,
        timeout_seconds=120, requested_by_agent_id=None, correlation_id=source.id,
    )
    key = f"phone:{source.id}:{payload.idempotency_key}"
    existing = db.scalar(select(DeviceCommand).where(
        DeviceCommand.tenant_id == source.tenant_id,
        DeviceCommand.idempotency_key == key,
    ))
    if existing:
        if existing.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="Request key reused for different note")
        return {"command_id": existing.id, "status": existing.status, "duplicate": True}
    item = DeviceCommand(
        tenant_id=source.tenant_id, device_id=target.id,
        requested_by_user_id=user.id, requested_by_agent_id=None,
        action_type="note.create", capability="device.files.write",
        risk_level=policy.risk_level, status="queued",
        idempotency_key=key, request_fingerprint=fingerprint,
        correlation_id=source.id, approval_required=False,
        timeout_seconds=120, expires_at=datetime.now(UTC) + timedelta(minutes=10),
        command_payload=command_payload, command_result={}, verification={},
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db, tenant_id=source.tenant_id, actor_user_id=user.id,
        action="companion.android.desktop_note.requested",
        resource_type="device_command", resource_id=item.id,
        metadata={"source_device": source.id, "target_device": target.id, "filename": payload.filename},
    )
    db.commit()
    attempt_dispatch_device_command(db, item)
    db.commit()
    return {"command_id": item.id, "status": item.status, "duplicate": False}


@router.get("/remote/windows/history")
def remote_windows_history(
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Last 20 owner-issued remote actions, scoped to this paired phone only."""
    source, _ = _remote_phone_owner(db, x_ak_device_secret)
    commands = db.scalars(
        select(DeviceCommand).where(
            DeviceCommand.tenant_id == source.tenant_id,
            DeviceCommand.correlation_id == source.id,
            DeviceCommand.action_type.in_(["app.launch", "note.create"]),
        ).order_by(DeviceCommand.created_at.desc()).limit(20)
    ).all()
    return {"commands": [
        {
            "command_id": item.id,
            "action": item.action_type,
            "status": item.status,
            "verified": item.status == "completed"
                and (item.verification or {}).get("verified") is True,
            # Don't leak note contents or arbitrary on-device command output.
            "target_device_id": item.device_id,
            "created_at": item.created_at.isoformat() if item.created_at else None,
            "can_cancel": item.status in {"queued", "waiting_approval"},
        } for item in commands
    ]}


@router.post("/remote/windows/commands/{command_id}/cancel")
def cancel_remote_windows_command(
    command_id: str,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    source, user = _remote_phone_owner(db, x_ak_device_secret)
    item = db.scalar(select(DeviceCommand).where(
        DeviceCommand.id == command_id,
        DeviceCommand.tenant_id == source.tenant_id,
        DeviceCommand.correlation_id == source.id,
        DeviceCommand.action_type.in_(["app.launch", "note.create"]),
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="Remote command not found")
    if item.status in {"dispatched", "acknowledged"}:
        raise HTTPException(status_code=409, detail="Command already dispatched; cannot safely cancel")
    try:
        cancel_device_command(db, item, actor_user_id=user.id,
                              note="Owner cancelled phone request before dispatch")
    except ValueError:
        raise HTTPException(status_code=409, detail="Command no longer safely cancellable")
    db.commit()
    return {"command_id": item.id, "status": item.status}


@router.get("/remote/windows/commands/{command_id}")
def remote_windows_command_status(
    command_id: str,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    source, _ = _remote_phone_owner(db, x_ak_device_secret)
    item = db.scalar(select(DeviceCommand).where(
        DeviceCommand.id == command_id,
        DeviceCommand.tenant_id == source.tenant_id,
        DeviceCommand.correlation_id == source.id,
        DeviceCommand.action_type.in_(["app.launch", "note.create"]),
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="Remote request not found")
    if expire_device_command(db, item):
        db.commit()
    return {
        "command_id": item.id,
        "status": item.status,
        "verified": item.status == "completed" and (item.verification or {}).get("verified") is True,
        "error": (item.error_message or "")[:160] if item.status in {"failed", "blocked", "expired", "verification_failed"} else "",
    }


@router.get("/workforce")
def verified_workforce(
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Verified tenant-bound AI employees and job records; read-only."""
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    user = db.get(User, device.owner_user_id)
    tenant = db.get(Tenant, device.tenant_id)
    if user is None or not user.is_active or tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Owner/workspace unavailable")
    membership = get_membership_for_workspace(
        db, user_id=user.id, workspace_slug=tenant.slug,
    )
    if membership is None:
        raise HTTPException(status_code=403, detail="Workspace access revoked")
    permissions = {p.code for p in membership.role.permissions}
    if not (user.is_platform_admin or "agents.view" in permissions):
        raise HTTPException(status_code=403, detail="Agent viewing permission required")
    if not (user.is_platform_admin or "jobs.view" in permissions):
        raise HTTPException(status_code=403, detail="Job viewing permission required")

    agents = db.scalars(
        select(AIEmployee).where(AIEmployee.tenant_id == device.tenant_id)
        .order_by(AIEmployee.display_name.asc()).limit(40)
    ).all()
    jobs = db.scalars(
        select(JobRun).where(JobRun.tenant_id == device.tenant_id)
        .order_by(JobRun.created_at.desc()).limit(30)
    ).all()
    # Display only low-risk numeric evidence. Never leak arbitrary job output
    # or another job handler's potentially private payload into Agent Town.
    safe_fields = frozenset({
        "ai_employees", "human_employees", "departments", "projects",
        "tasks", "brain_sources", "audit_events", "pending_approvals",
        "active_jobs", "revenue_signals", "leads", "accounts",
        "opportunities", "followups", "conversations",
        "upcoming_calendar_events",
    })

    def summary_of(job: JobRun) -> dict[str, int] | None:
        if job.status != "completed":
            return None
        record = dict(job.result or {})
        if job.handler_key == "internal.system_snapshot":
            raw = record.get("snapshot")
        elif job.handler_key == "internal.workflow_evidence_review":
            raw = record.get("evidence")
        else:
            return None
        if not isinstance(raw, dict):
            return None
        return {
            key: int(value)
            for key, value in raw.items()
            if key in safe_fields and type(value) is int and value >= 0
        }

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "source": "verified_tenant_database",
        "agents": [
            {
                "id": item.id, "name": item.display_name,
                "role": item.role_title, "status": item.status,
                "current_work": (item.current_work or "")[:240],
                "active": bool(item.is_active),
            }
            for item in agents
        ],
        "jobs": [
            {
                "id": item.id, "name": item.name, "status": item.status,
                "progress": int(item.progress or 0),
                "requires_approval": bool(item.requires_approval),
                "owner_type": item.owner_type, "owner_id": item.owner_id,
                "result_summary": summary_of(item),
            }
            for item in jobs
        ],
        "read_only": True,
        "external_actions": False,
    }


@router.post("/workforce/jobs")
def launch_verified_internal_job(
    payload: DeviceWorkRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    """Owner-clicked, tenant-scoped internal evidence task. No external action."""
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    user = db.get(User, device.owner_user_id)
    tenant = db.get(Tenant, device.tenant_id)
    if user is None or not user.is_active or tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Owner/workspace unavailable")
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug)
    if membership is None:
        raise HTTPException(status_code=403, detail="Workspace access revoked")
    permission_codes = {permission.code for permission in membership.role.permissions}
    if not (user.is_platform_admin or "jobs.manage" in permission_codes):
        raise HTTPException(status_code=403, detail="Job management permission required")
    if not user.is_platform_admin and not tenant_has_module(
        db, tenant_id=device.tenant_id, module_key="workflows",
    ):
        raise HTTPException(status_code=403, detail="Workflow entitlement required")

    handler_key = {
        "system_snapshot": "internal.system_snapshot",
        "evidence_review": "internal.workflow_evidence_review",
    }[payload.task]
    focus = payload.focus if payload.task == "evidence_review" else "operations"
    key = f"companion:{payload.idempotency_key}"
    existing = db.scalar(
        select(JobRun).where(
            JobRun.tenant_id == device.tenant_id,
            JobRun.idempotency_key == key,
        )
    )
    if existing is not None:
        if (
            existing.owner_type != "user"
            or existing.owner_id != user.id
            or existing.handler_key != handler_key
            or (existing.run_metadata or {}).get("focus", "operations") != focus
        ):
            raise HTTPException(status_code=409, detail="Idempotency key already in use")
        return {"id": existing.id, "status": existing.status, "duplicate": True}

    job = JobRun(
        tenant_id=device.tenant_id,
        job_key=f"companion_{payload.task}",
        handler_key=handler_key,
        name="Executive Companion system snapshot" if payload.task == "system_snapshot"
            else f"Executive Companion {focus} evidence review",
        status="queued",
        progress=0,
        owner_type="user",
        owner_id=user.id,
        queue_name="default",
        idempotency_key=key,
        requires_approval=False,
        max_attempts=2,
        run_metadata={
            "focus": focus,
            "surface": "executive-companion",
            "external_execution": False,
            "outbound_enabled": False,
            "requested_from_device": device.id,
        },
    )
    db.add(job)
    db.flush()
    append_job_event(
        db, job, event_type="created",
        message="Owner explicitly queued a governed internal evidence task.",
        evidence={"handler_key": handler_key, "external_execution": False},
    )
    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=user.id,
        action="companion.job.queued",
        resource_type="job_run",
        resource_id=job.id,
        metadata={"handler_key": handler_key, "external_actions": False},
    )
    db.commit()
    return {"id": job.id, "status": job.status, "duplicate": False}


@router.get("/briefing")
def startup_briefing(
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    profile = _profile(device)
    now = datetime.now(UTC)
    horizon = now + timedelta(hours=24)

    meetings = db.scalars(
        select(CalendarEventMirror)
        .where(
            CalendarEventMirror.tenant_id == device.tenant_id,
            CalendarEventMirror.start_at >= now,
            CalendarEventMirror.start_at <= horizon,
            CalendarEventMirror.provider_status != "cancelled",
        )
        .order_by(CalendarEventMirror.start_at.asc())
        .limit(8)
    ).all()

    unread = db.scalars(
        select(CustomerConversation)
        .where(
            CustomerConversation.tenant_id == device.tenant_id,
            CustomerConversation.unread_count > 0,
        )
        .order_by(CustomerConversation.last_message_at.desc())
        .limit(6)
    ).all()

    pending_jobs = db.scalars(
        select(JobRun)
        .where(
            JobRun.tenant_id == device.tenant_id,
            JobRun.status.in_(
                ["queued", "scheduled", "running", "waiting_approval", "retry_wait"]
            ),
        )
        .order_by(JobRun.created_at.desc())
        .limit(10)
    ).all()

    approvals = db.scalars(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.tenant_id == device.tenant_id,
            ApprovalRequest.status == "pending",
        )
        .order_by(ApprovalRequest.created_at.desc())
        .limit(10)
    ).all()

    meeting_rows = [
        {
            "title": item.title,
            "start_at": item.start_at.isoformat(),
            "end_at": item.end_at.isoformat(),
            "location": item.location,
            "meeting_url": item.meeting_url,
        }
        for item in meetings
    ]
    unread_rows = [
        {
            "subject": item.subject,
            "unread_count": int(item.unread_count or 0),
            "priority": item.priority,
            "last_message_at": item.last_message_at.isoformat() if item.last_message_at else None,
        }
        for item in unread
    ]
    job_rows = [
        {
            "id": item.id,
            "name": item.name,
            "status": item.status,
            "progress": int(item.progress or 0),
            "requires_approval": bool(item.requires_approval),
        }
        for item in pending_jobs
    ]
    approval_rows = [
        {
            "id": item.id,
            "title": item.title,
            "summary": item.summary[:300],
            "risk_level": item.risk_level,
            "created_at": item.created_at.isoformat(),
        }
        for item in approvals
    ]

    greeting = _greeting_text(profile)
    parts = [greeting]
    if meeting_rows:
        parts.append(f"You have {len(meeting_rows)} meeting or calendar item(s) in the next 24 hours.")
    else:
        parts.append("There are no mirrored meetings in the next 24 hours.")
    if unread_rows:
        unread_total = sum(row["unread_count"] for row in unread_rows)
        parts.append(f"There are {unread_total} unread mirrored conversation item(s) needing attention.")
    if job_rows:
        parts.append(f"There are {len(job_rows)} active or pending job(s).")
    if approval_rows:
        parts.append(f"{len(approval_rows)} approval request(s) are waiting for you.")

    text = " ".join(parts)
    text, leaked = _sanitize_companion_output(text)
    if leaked or not text:
        text = greeting

    record_audit_event(
        db,
        tenant_id=device.tenant_id,
        actor_user_id=device.owner_user_id,
        action="device.voice.briefing.read",
        resource_type="executive_device",
        resource_id=device.id,
        metadata={
            "meetings": len(meeting_rows),
            "unread_threads": len(unread_rows),
            "pending_jobs": len(job_rows),
            "pending_approvals": len(approval_rows),
            "external_actions": False,
        },
    )
    db.commit()

    return {
        "generated_at": now.isoformat(),
        "greeting": greeting,
        "text": text,
        "meetings": meeting_rows,
        "unread": unread_rows,
        "jobs": job_rows,
        "approvals": approval_rows,
        "external_actions": False,
    }


@router.post("/turn")
def voice_turn(
    payload: VoiceTurnRequest,
    db: DbSession,
    x_ak_device_secret: str | None = Header(default=None),
) -> dict[str, Any]:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)

    user = db.get(User, device.owner_user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Device owner is unavailable")

    tenant = db.get(Tenant, device.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=409, detail="Device workspace is unavailable")

    membership = get_membership_for_workspace(
        db,
        user_id=user.id,
        workspace_slug=tenant.slug,
    )
    if membership is None:
        raise HTTPException(
            status_code=403,
            detail="Device owner no longer has workspace access",
        )

    permissions = {p.code for p in membership.role.permissions}
    if not user.is_platform_admin and "ai.execute" not in permissions:
        raise HTTPException(
            status_code=403,
            detail="Device owner cannot execute AI turns",
        )

    use_brain = bool(
        payload.use_company_brain
        and (user.is_platform_admin or "brain.retrieve" in permissions)
    )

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
            metadata={
                "surface": "executive-companion",
                "device_id": device.id,
                "voice": True,
                "preferred_language": payload.preferred_language,
                "assistant_name": profile.get("assistant_name"),
                "personality_style": profile.get("personality_style"),
            },
        )

        profile["conversation_id"] = conversation.id
        _save_profile(device, profile)
        db.add(device)
        db.commit()

    conversation_meta = dict(conversation.conversation_metadata or {})
    conversation_meta.update(
        {
            "preferred_language": payload.preferred_language,
            "assistant_name": profile.get("assistant_name"),
            "personality_style": profile.get("personality_style"),
            "surface": "executive-companion",
        }
    )
    conversation.conversation_metadata = conversation_meta
    db.add(conversation)
    db.flush()

    actor = RetrievalActor(
        user_id=user.id,
        role_code=membership.role.code,
        permission_codes=frozenset(permissions),
        is_platform_admin=user.is_platform_admin,
    )

    content = payload.content.strip()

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
                "assistant_name": profile.get("assistant_name"),
                "personality_style": profile.get("personality_style"),
                "external_actions": False,
            },
        )
    except ResearchIntelligenceError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=503,
            detail="AI response is temporarily unavailable; transcription remains available.",
        ) from exc

    raw_response = str(assistant_message.content or "").strip()
    response_text, internal_leak_detected = _sanitize_companion_output(raw_response)

    if internal_leak_detected:
        record_audit_event(
            db,
            tenant_id=device.tenant_id,
            actor_user_id=user.id,
            action="device.voice.output_firewall_triggered",
            resource_type="ai_workspace_conversation",
            resource_id=conversation.id,
            metadata={
                "device_id": device.id,
                "execution_id": execution.id,
                "raw_chars": len(raw_response),
                "sanitized_chars": len(response_text),
                "tts_blocked_for_raw_output": True,
                "external_actions": False,
            },
        )

    if not response_text:
        response_text = _safe_fallback(payload.preferred_language)

    audio_base64 = ""
    tts_available = False

    if payload.include_audio:
        try:
            speech = _relay(
                "/tts",
                _tts_payload(
                    text=response_text[:4000],
                    language=payload.preferred_language,
                    profile=profile,
                ),
            )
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
            "internal_output_firewall_triggered": internal_leak_detected,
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
        "internal_output_firewall_triggered": internal_leak_detected,
        "external_actions": False,
    }



def _require_speech_owner(db, device) -> None:
    user = db.get(User, device.owner_user_id)
    tenant = db.get(Tenant, device.tenant_id)
    if (device.trust_level != "paired" or device.revoked_at is not None or
            user is None or not user.is_active or tenant is None or tenant.status != "active"):
        raise HTTPException(status_code=403, detail="Speech owner/device authorization revoked")
    if get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug) is None:
        raise HTTPException(status_code=403, detail="Speech workspace membership revoked")


_active_speech_devices: set[str] = set()


@router.get("/capabilities")
def speech_capabilities(db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    _require_speech_owner(db, device)
    grant = db.scalar(select(DeviceCapabilityGrant).where(
        DeviceCapabilityGrant.tenant_id == device.tenant_id,
        DeviceCapabilityGrant.device_id == device.id,
        DeviceCapabilityGrant.capability == "device.microphone.use",
    ))
    enabled = streaming_enabled()
    microphone = bool(grant is not None and grant.allowed and
                      device.platform.lower() in {"windows", "android"})
    return {"streaming_enabled": enabled, "microphone_granted": microphone,
            "streaming_asr": enabled and microphone, "streaming_tts": enabled, "pcm_rate": 16000,
            "phonetic_alignment": bool(os.getenv("SPEECH_RHUBARB_BIN") and os.getenv("SPEECH_FFMPEG_BIN"))}


@router.websocket("/stream")
async def speech_stream(websocket: WebSocket) -> None:
    secret = websocket.headers.get("x-ak-device-secret")
    device_id = None
    owns_stream = False

    def authorize_sync() -> str:
        with SessionLocal() as db:
            device, _ = _authenticate_device(db, device_secret=secret)
            _require_speech_owner(db, device)
            grant = db.scalar(select(DeviceCapabilityGrant).where(
                DeviceCapabilityGrant.tenant_id == device.tenant_id,
                DeviceCapabilityGrant.device_id == device.id,
                DeviceCapabilityGrant.capability == "device.microphone.use",
            ))
            if device.platform.lower() not in {"windows", "android"} or grant is None or not grant.allowed:
                raise HTTPException(status_code=403, detail="Streaming microphone permission required")
            return device.id

    async def authorize() -> None:
        await asyncio.to_thread(authorize_sync)

    try:
        device_id = await asyncio.to_thread(authorize_sync)
        if not streaming_enabled():
            await websocket.close(code=1013, reason="Streaming speech is not enabled")
            return
        if device_id in _active_speech_devices or len(_active_speech_devices) >= 32:
            await websocket.close(code=4429, reason="Streaming speech capacity reached")
            device_id = None
            return
        _active_speech_devices.add(device_id)
        owns_stream = True
        with SessionLocal() as db:
            device, _ = _authenticate_device(db, device_secret=secret)
            record_audit_event(db, tenant_id=device.tenant_id, actor_user_id=device.owner_user_id,
                               action="device.voice.streaming.started", resource_type="executive_device",
                               resource_id=device.id, metadata={"raw_audio_persisted": False, "max_seconds": 16})
            db.commit()
        await websocket.accept()
        async with asyncio.timeout(24):
            await recognize(websocket, websocket.query_params.get("language", "ur-IN"), authorize)
        await websocket.close(code=1000)
    except HTTPException:
        await websocket.close(code=4403, reason="Device microphone authorization rejected")
    except Exception:
        # Do not expose credentials or provider diagnostics to spoken output.
        await websocket.close(code=1011, reason="Streaming speech unavailable")
    finally:
        if owns_stream and device_id is not None:
            _active_speech_devices.discard(device_id)


class GUIWorkflowRequest(BaseModel):
    steps: list[dict[str, Any]] = Field(min_length=1, max_length=20)
    idempotency_key: str = Field(min_length=8, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")
    target_device_id: str | None = Field(default=None, max_length=120)


def _gui_owner_access(db, source):
    from app.core.dependencies import WorkspaceAccess

    user = db.get(User, source.owner_user_id)
    tenant = db.get(Tenant, source.tenant_id)
    if user is None or not user.is_active or tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="Owner/workspace unavailable")
    membership = get_membership_for_workspace(db, user_id=user.id, workspace_slug=tenant.slug)
    if membership is None:
        raise HTTPException(status_code=403, detail="Owner membership revoked")
    access = WorkspaceAccess(user=user, membership=membership)
    if not (user.is_platform_admin or "devices.commands.manage" in access.permission_codes):
        raise HTTPException(status_code=403, detail="Device command management permission required")
    return access


@router.post("/gui/workflows")
def request_gui_workflow(payload: GUIWorkflowRequest, db: DbSession,
                         x_ak_device_secret: str | None = Header(default=None)):
    from fastapi import Response
    from app.api.routes.device_commands import create_device_command
    from app.schemas.devices import DeviceCommandCreate

    source, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    if source.platform not in {"windows", "android"} or source.trust_level != "paired":
        raise HTTPException(status_code=403, detail="Paired Companion required")
    access = _gui_owner_access(db, source)
    target = db.scalar(select(ExecutiveDevice).where(
        ExecutiveDevice.id == (payload.target_device_id or source.id),
        ExecutiveDevice.tenant_id == source.tenant_id,
        ExecutiveDevice.owner_user_id == source.owner_user_id,
        ExecutiveDevice.platform == "windows",
    ))
    if target is None:
        raise HTTPException(status_code=404, detail="Owner Windows target unavailable")
    # Reuse the existing approval, idempotency, audit and dispatch architecture.
    return create_device_command(target.id, DeviceCommandCreate(
        action_type="gui.workflow", payload={"steps": payload.steps}, timeout_seconds=30,
        idempotency_key=f"gui:{source.id}:{payload.idempotency_key}", correlation_id=source.id,
    ), Response(), db, access)


class GUILeaseRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=120)


@router.post("/gui/{command_id}/lease")
def revalidate_gui_lease(command_id: str, payload: GUILeaseRequest, db: DbSession,
                         x_ak_device_secret: str | None = Header(default=None)) -> dict:
    from app.services.gui_workflow import validate_gui_plan

    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    _gui_owner_access(db, device)
    item = db.scalar(select(DeviceCommand).where(
        DeviceCommand.id == command_id, DeviceCommand.tenant_id == device.tenant_id,
        DeviceCommand.device_id == device.id, DeviceCommand.action_type == "gui.workflow",
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="GUI lease unavailable")
    if expire_device_command(db, item):
        db.commit()
    approval = db.get(ApprovalRequest, item.approval_request_id) if item.approval_request_id else None
    allowed = (item.status == "acknowledged" and item.execution_session_id == payload.session_id and
               approval is not None and approval.status == "approved")
    for capability in validate_gui_plan(item.command_payload):
        grant = db.scalar(select(DeviceCapabilityGrant).where(
            DeviceCapabilityGrant.tenant_id == device.tenant_id,
            DeviceCapabilityGrant.device_id == device.id,
            DeviceCapabilityGrant.capability == capability,
        ))
        allowed = allowed and grant is not None and grant.allowed
    return {"allowed": bool(allowed), "command_id": item.id}


@router.get("/gui/permissions")
def gui_permissions(db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict:
    device, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    _gui_owner_access(db, device)
    grant = db.scalar(select(DeviceCapabilityGrant).where(
        DeviceCapabilityGrant.device_id == device.id,
        DeviceCapabilityGrant.tenant_id == device.tenant_id,
        DeviceCapabilityGrant.capability == "device.screen.read",
    ))
    return {"window_discovery": device.platform == "windows" and grant is not None and grant.allowed}


@router.get("/gui/workflows")
def gui_workflow_history(db: DbSession, x_ak_device_secret: str | None = Header(default=None)) -> dict:
    source, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    _gui_owner_access(db, source)
    commands = db.scalars(select(DeviceCommand).where(
        DeviceCommand.tenant_id == source.tenant_id,
        DeviceCommand.requested_by_user_id == source.owner_user_id,
        DeviceCommand.action_type == "gui.workflow",
        DeviceCommand.correlation_id == source.id,
    ).order_by(DeviceCommand.created_at.desc()).limit(20)).all()
    for item in commands:
        expire_device_command(db, item)
    db.commit()
    return {"commands": [{"id": item.id, "status": item.status,
                          "approval_request_id": item.approval_request_id,
                          "result": item.command_result, "verification": item.verification,
                          "error_message": item.error_message} for item in commands]}


_active_tts_devices: set[str] = set()


@router.websocket("/synthesize/stream")
async def streaming_synthesize(websocket: WebSocket) -> None:
    from app.services.streaming_tts import synthesize_stream

    secret = websocket.headers.get("x-ak-device-secret")
    owns_stream = False
    device_id = None

    def context():
        with SessionLocal() as db:
            device, _ = _authenticate_device(db, device_secret=secret)
            _require_speech_owner(db, device)
            return device.id, _profile(device)

    async def authorize():
        await asyncio.to_thread(context)

    try:
        device_id, profile = await asyncio.to_thread(context)
        if not streaming_enabled():
            await websocket.close(code=1013, reason="Streaming synthesis is not enabled")
            return
        if device_id in _active_tts_devices or len(_active_tts_devices) >= 32:
            await websocket.close(code=4429, reason="Synthesis stream capacity reached")
            return
        _active_tts_devices.add(device_id)
        owns_stream = True
        await websocket.accept()
        async with asyncio.timeout(120):
            request = VoiceTextRequest.model_validate(await asyncio.wait_for(websocket.receive_json(), timeout=5))
            text, leaked = _sanitize_companion_output(request.text)
            if leaked or not text or len(text) > 3900:
                raise ValueError("Unsafe or oversized synthesis text")
            payload = _tts_payload(text=text, language=request.preferred_language, profile=profile)
            with SessionLocal() as db:
                device, _ = _authenticate_device(db, device_secret=secret)
                record_audit_event(db, tenant_id=device.tenant_id, actor_user_id=device.owner_user_id,
                                   action="device.voice.streaming.synthesis", resource_type="executive_device",
                                   resource_id=device.id, metadata={"raw_audio_persisted": False, "text_chars": len(text)})
                db.commit()
            await synthesize_stream(websocket, payload, authorize)
        await websocket.close(code=1000)
    except HTTPException:
        await websocket.close(code=4403, reason="Device synthesis authorization rejected")
    except Exception:
        await websocket.close(code=1011, reason="Streaming synthesis unavailable")
    finally:
        if owns_stream and device_id is not None:
            _active_tts_devices.discard(device_id)

# Static website source proposals are separate from speech and device execution.
from app.services.companion_project import ProjectRequest, execute_project_proposal


def _project_permissions(db, source):
    access = _gui_owner_access(db, source)
    if source.platform != "windows" or source.trust_level != "paired":
        raise HTTPException(status_code=403, detail="Paired Windows Companion required")
    grants = db.scalars(select(DeviceCapabilityGrant).where(
        DeviceCapabilityGrant.device_id == source.id,
        DeviceCapabilityGrant.tenant_id == source.tenant_id,
        DeviceCapabilityGrant.allowed.is_(True))).all()
    codes = {g.capability for g in grants}
    return access, {"read": "device.files.read" in codes,
        "write": "device.files.write" in codes, "browser": "device.browser.control" in codes}


@router.get("/projects/permissions")
def project_permissions(db: DbSession, x_ak_device_secret: str | None = Header(default=None)):
    source, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    _, permissions = _project_permissions(db, source)
    return permissions


@router.post("/projects/propose")
def propose_static_project(payload: ProjectRequest, db: DbSession,
                           x_ak_device_secret: str | None = Header(default=None)):
    source, _ = _authenticate_device(db, device_secret=x_ak_device_secret)
    if source.platform != "windows" or source.trust_level != "paired":
        raise HTTPException(status_code=403, detail="Paired owner Windows Companion required")
    access, permissions = _project_permissions(db, source)
    if not permissions["read"]:
        raise HTTPException(status_code=403, detail="Owner file-read permission required")
    if not (access.user.is_platform_admin or "ai.execute" in access.permission_codes):
        raise HTTPException(status_code=403, detail="AI execution permission required")
    try:
        return execute_project_proposal(db, tenant_id=source.tenant_id,
            user_id=source.owner_user_id, device_id=source.id, request=payload)
    except Exception:
        db.rollback()
        # Upstream errors may include account details. Keep them out of the renderer.
        raise HTTPException(status_code=409,
            detail="Project proposal unavailable or refused by validation/spend controls. No local files changed.") from None
