from __future__ import annotations

import base64
import io
import json
import logging
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from PIL import Image, ImageDraw, ImageFont, ImageOps
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AstraAttachment
from app.services.brain_storage import BrainStorageError, get_brain_storage, normalize_key


logger = logging.getLogger(__name__)


class AstraImageGenerationError(RuntimeError):
    pass


@dataclass(frozen=True)
class GeneratedPoster:
    attachment: AstraAttachment
    model: str
    width: int
    height: int
    estimated_cost_microusd: int

    def public_metadata(self) -> dict[str, Any]:
        return {
            "id": self.attachment.id,
            "filename": self.attachment.original_filename,
            "content_type": self.attachment.content_type,
            "width": self.width,
            "height": self.height,
            "model": self.model,
            "preview_path": f"generated-assets/{self.attachment.id}",
            "download_path": f"generated-assets/{self.attachment.id}?download=1",
            "expires_at": self.attachment.expires_at.isoformat(),
        }


def utc_now() -> datetime:
    return datetime.now(UTC)


_IMAGE_REQUEST_PATTERNS = (
    r"\b(create|generate|make|design|draw|render|show|give)\b.{0,70}\b(poster|banner|flyer|thumbnail|graphic|social post|social media post|image|picture|pic|photo|photograph)\b",
    r"\b(poster|banner|flyer|thumbnail|graphic|social post|social media post|image|picture|pic|photo|photograph)\b.{0,70}\b(create|generate|make|design|draw|render|show|give)\b",
    r"\b(poster|banner|flyer|thumbnail|graphic|image|picture|pic|photo|tasveer|tasvir|tasweer)\b.{0,25}\b(banao|bana do|bana ke do|bana k do|banado|bnado|bana dein|bana den|tayyar karo|generate karo|design karo|de do|dedo)\b",
    r"\b(banao|bana do|bana ke do|bana k do|banado|bnado|bana dein|tayyar karo|generate karo|design karo|de do|dedo)\b.{0,70}\b(poster|banner|flyer|thumbnail|graphic|image|picture|pic|photo|tasveer|tasvir|tasweer)\b",
    r"(پوسٹر|بینر|فلائر|تھمب نیل|تصویر|فوٹو).{0,30}(بناؤ|بنائیں|تیار|جنریٹ|ڈیزائن|دے دو)",
    r"(पोस्टर|बैनर|फ्लायर|थंबनेल|इमेज|तस्वीर|फोटो).{0,30}(बनाओ|बना दो|तैयार|जनरेट|डिज़ाइन|दे दो)",
)


def is_explicit_image_generation_request(text: str) -> bool:
    value = " ".join((text or "").strip().lower().split())
    if not value:
        return False
    if re.search(r"\b(html|css|svg|code|template|brief|prompt)\b", value) and re.search(
        r"\b(give|provide|write|generate|banao|do|dein)\b", value
    ):
        # Explicit code/brief requests remain coding or text tasks.
        if re.search(r"\b(html|css|svg)\s+(code|file|template)\b|\bdesign brief\b|\bimage prompt\b", value):
            return False
    return any(re.search(pattern, value, re.IGNORECASE) for pattern in _IMAGE_REQUEST_PATTERNS)


def poster_planner_instruction(language: str) -> str:
    language_hint = {
        "roman_ur": "Keep the visible poster copy in Roman Urdu unless the user explicitly requested another language.",
        "ur": "Keep the visible poster copy in Urdu unless the user explicitly requested another language.",
        "hi": "Keep the visible poster copy in Hindi unless the user explicitly requested another language.",
    }.get(language, "Keep the visible poster copy in the language requested by the user.")
    return (
        "You are preparing copy for an actual poster renderer. Return JSON only, without markdown or commentary. "
        "Required keys: headline, subheadline, bullets, cta, footer, background_prompt, accent_hex, dark_hex. "
        "bullets must be an array with at most 3 short strings. Keep headline under 42 characters, "
        "subheadline under 110 characters, CTA under 28 characters and footer under 70 characters. "
        "Do not invent phone numbers, addresses, prices, names, qualifications or claims. "
        "Only use factual details explicitly supplied by the user or safe generic wording. "
        "background_prompt must describe a premium professional visual with no words, no letters, no logos and clear negative space for copy. "
        + language_hint
    )


def _strip_code_fence(value: str) -> str:
    text = (value or "").strip()
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    return (match.group(1) if match else text).strip()


def _clean_text(value: Any, *, maximum: int, fallback: str = "") -> str:
    text = " ".join(str(value or "").split()).strip()
    return (text or fallback)[:maximum].strip()


def parse_poster_plan(raw: str, request: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    candidate = _strip_code_fence(raw)
    try:
        loaded = json.loads(candidate)
        if isinstance(loaded, dict):
            data = loaded
    except (json.JSONDecodeError, TypeError, ValueError):
        match = re.search(r"\{[\s\S]*\}", candidate)
        if match:
            try:
                loaded = json.loads(match.group(0))
                if isinstance(loaded, dict):
                    data = loaded
            except (json.JSONDecodeError, TypeError, ValueError):
                data = {}

    request_text = " ".join((request or "").split()).strip()
    fallback_headline = request_text[:42].rstrip(" ,.;:-") or "Professional Poster"
    fallback_body = request_text[42:152].strip(" ,.;:-") or "Clear, premium and professionally presented."

    bullets_value = data.get("bullets")
    bullets = []
    if isinstance(bullets_value, list):
        bullets = [_clean_text(item, maximum=44) for item in bullets_value[:3]]
        bullets = [item for item in bullets if item]

    colour = re.compile(r"^#[0-9A-Fa-f]{6}$")
    accent = str(data.get("accent_hex") or "#FF7A00").strip()
    dark = str(data.get("dark_hex") or "#071A3D").strip()
    if not colour.match(accent):
        accent = "#FF7A00"
    if not colour.match(dark):
        dark = "#071A3D"

    return {
        "headline": _clean_text(data.get("headline"), maximum=42, fallback=fallback_headline),
        "subheadline": _clean_text(data.get("subheadline"), maximum=110, fallback=fallback_body),
        "bullets": bullets,
        "cta": _clean_text(data.get("cta"), maximum=28, fallback="Learn More"),
        "footer": _clean_text(data.get("footer"), maximum=70),
        "background_prompt": _clean_text(
            data.get("background_prompt"),
            maximum=650,
            fallback=(
                "Premium professional corporate social media poster background, realistic editorial quality, "
                "clean composition, strong depth, subtle lighting, no words, no letters, no typography, no logos, "
                "clear negative space on the left for headline and call to action"
            ),
        ),
        "accent_hex": accent,
        "dark_hex": dark,
    }


def _cloudflare_image_bytes(*, prompt: str, model: str) -> bytes:
    settings = get_settings()
    if not settings.astra_image_generation_enabled:
        raise AstraImageGenerationError("Image generation is temporarily unavailable")
    if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
        raise AstraImageGenerationError("Image generation credentials are not configured")

    base = settings.cloudflare_api_base_url.rstrip("/")
    url = f"{base}/{settings.cloudflare_account_id}/ai/run/{model}"
    headers = {
        "Authorization": f"Bearer {settings.cloudflare_api_token}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "prompt": prompt,
    }
    if model.endswith("flux-1-schnell"):
        payload["steps"] = 4
    elif model.endswith("lucid-origin"):
        payload.update(
            {
                "width": 1024,
                "height": 1024,
                "num_steps": 20,
                "guidance": 4.5,
            }
        )

    try:
        with httpx.Client(timeout=settings.astra_image_request_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        logger.warning(
            "Astra image provider request failed before response model=%s error=%s",
            model,
            type(exc).__name__,
        )
        raise AstraImageGenerationError("The creative provider could not be reached") from exc

    if response.status_code >= 400:
        request_id = response.headers.get("cf-ray") or response.headers.get("x-request-id") or "unavailable"
        safe_detail = " ".join(response.text[:300].split())
        logger.warning(
            "Astra image provider rejected request status=%s model=%s request_id=%s detail=%s",
            response.status_code,
            model,
            request_id,
            safe_detail,
        )
        raise AstraImageGenerationError("The creative provider could not complete this poster")

    content_type = response.headers.get("content-type", "").lower()
    if content_type.startswith("image/"):
        data = response.content
    else:
        try:
            body = response.json()
        except ValueError as exc:
            raise AstraImageGenerationError("The creative provider returned an unreadable image") from exc
        result = body.get("result") if isinstance(body, dict) else None
        encoded = result.get("image") if isinstance(result, dict) else None
        if not encoded and isinstance(result, str):
            encoded = result
        if not encoded and isinstance(body, dict):
            encoded = body.get("image")
        if not isinstance(encoded, str) or not encoded.strip():
            raise AstraImageGenerationError("The creative provider did not return an image")
        if encoded.startswith("data:") and "," in encoded:
            encoded = encoded.split(",", 1)[1]
        try:
            data = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise AstraImageGenerationError("The creative provider returned an invalid image") from exc

    if len(data) < 1024 or len(data) > 15 * 1024 * 1024:
        raise AstraImageGenerationError("The generated image size was invalid")
    return data


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size=size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _fit_background(data: bytes, size: tuple[int, int]) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data)) as image:
            return ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS)
    except Exception as exc:
        raise AstraImageGenerationError("The generated background could not be rendered") from exc


def _compose_poster(background: bytes, plan: dict[str, Any]) -> bytes:
    width = 1024
    height = 1024
    base = _fit_background(background, (width, height)).convert("RGBA")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pixels = overlay.load()
    dark = tuple(int(plan["dark_hex"][index:index + 2], 16) for index in (1, 3, 5))
    for x in range(width):
        left_alpha = int(238 * max(0.0, 1.0 - (x / 720.0)))
        bottom_alpha = int(80 * (x / width))
        alpha = max(left_alpha, bottom_alpha)
        for y in range(height):
            pixels[x, y] = (*dark, alpha)
    base = Image.alpha_composite(base, overlay)
    draw = ImageDraw.Draw(base)

    accent = plan["accent_hex"]
    white = "#FFFFFF"
    soft = "#E9EEF7"

    draw.rounded_rectangle((64, 62, 184, 72), radius=5, fill=accent)

    headline_font = _font(76, bold=True)
    sub_font = _font(30)
    bullet_font = _font(27, bold=True)
    cta_font = _font(28, bold=True)
    footer_font = _font(22)

    x = 66
    y = 108
    max_width = 590
    headline_lines = _wrap(draw, plan["headline"], headline_font, max_width)[:4]
    for line in headline_lines:
        draw.text((x, y), line, font=headline_font, fill=white, stroke_width=1, stroke_fill=dark)
        y += 86

    y += 14
    for line in _wrap(draw, plan["subheadline"], sub_font, max_width)[:4]:
        draw.text((x, y), line, font=sub_font, fill=soft)
        y += 42

    bullets = plan.get("bullets") or []
    if bullets:
        y += 20
    for bullet in bullets[:3]:
        draw.ellipse((x, y + 8, x + 14, y + 22), fill=accent)
        for line_index, line in enumerate(_wrap(draw, bullet, bullet_font, max_width - 34)[:2]):
            draw.text((x + 30, y + line_index * 36), line, font=bullet_font, fill=white)
        y += 58

    cta = plan["cta"]
    cta_width = min(420, max(210, draw.textbbox((0, 0), cta, font=cta_font)[2] + 70))
    cta_y = min(850, max(y + 30, 730))
    draw.rounded_rectangle((x, cta_y, x + cta_width, cta_y + 68), radius=18, fill=accent)
    draw.text((x + 34, cta_y + 17), cta, font=cta_font, fill=white)

    footer = plan.get("footer") or ""
    if footer:
        footer_lines = _wrap(draw, footer, footer_font, 880)[:2]
        footer_y = 930 - (len(footer_lines) - 1) * 28
        for line in footer_lines:
            draw.text((x, footer_y), line, font=footer_font, fill=soft)
            footer_y += 28

    output = io.BytesIO()
    base.convert("RGB").save(output, format="PNG", optimize=True)
    return output.getvalue()


def _estimate_cost_microusd(model: str, *, width: int = 1024, height: int = 1024) -> int:
    tiles = max(1, math.ceil(width / 512) * math.ceil(height / 512))
    if model.endswith("flux-1-schnell"):
        return int(round((0.0000528 * tiles + 0.0001056 * 4) * 1_000_000))
    if model.endswith("lucid-origin"):
        return int(round((0.006996 * tiles + 0.000132 * 20) * 1_000_000))
    return 0


def generate_poster_asset(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    plan_code: str,
    plan: dict[str, Any],
) -> GeneratedPoster:
    settings = get_settings()
    model = settings.astra_image_free_model if plan_code == "astra_free" else settings.astra_image_paid_model
    prompt = (
        f"{plan['background_prompt']}. "
        "Square 1:1 social media canvas, premium commercial art direction, no words, no letters, "
        "no typography, no logos, no watermark, leave clear readable negative space on the left."
    )
    candidate_models = [model]
    if settings.astra_image_free_model not in candidate_models:
        candidate_models.append(settings.astra_image_free_model)
    resilient_fallback = "@cf/bytedance/stable-diffusion-xl-lightning"
    if resilient_fallback not in candidate_models:
        candidate_models.append(resilient_fallback)

    background = b""
    last_error: AstraImageGenerationError | None = None
    for candidate in candidate_models:
        try:
            background = _cloudflare_image_bytes(prompt=prompt, model=candidate)
        except AstraImageGenerationError as exc:
            last_error = exc
            logger.warning("Astra image model fallback activated failed_model=%s", candidate)
            continue
        model = candidate
        break
    if not background:
        raise last_error or AstraImageGenerationError("The creative provider did not return an image")

    png = _compose_poster(background, plan)

    attachment_id = str(uuid4())
    filename = f"astra-poster-{attachment_id[:8]}.png"
    object_key = normalize_key(
        f"tenants/{tenant_id}/astra-generated/{user_id}/{attachment_id}/{filename}"
    )
    try:
        stored = get_brain_storage().put_bytes(object_key, png, content_type="image/png")
    except BrainStorageError as exc:
        raise AstraImageGenerationError("The generated poster could not be stored safely") from exc

    ttl_hours = (
        settings.astra_generated_asset_ttl_hours_free
        if plan_code == "astra_free"
        else settings.astra_generated_asset_ttl_hours_paid
    )
    cost = _estimate_cost_microusd(model)
    item = AstraAttachment(
        id=attachment_id,
        tenant_id=tenant_id,
        user_id=user_id,
        conversation_id=conversation_id,
        original_filename=filename,
        content_type="image/png",
        attachment_kind="image",
        byte_size=len(png),
        checksum=__import__("hashlib").sha256(png).hexdigest(),
        storage_backend=stored.backend,
        object_key=stored.key,
        status="generated",
        extracted_text="",
        attachment_metadata={
            "generated_by_astra": True,
            "provider": "cloudflare-workers-ai",
            "model": model,
            "width": 1024,
            "height": 1024,
            "estimated_cost_microusd": cost,
            "temporary_binary": True,
        },
        expires_at=utc_now() + timedelta(hours=ttl_hours),
    )
    db.add(item)
    db.flush()
    return GeneratedPoster(
        attachment=item,
        model=model,
        width=1024,
        height=1024,
        estimated_cost_microusd=cost,
    )
