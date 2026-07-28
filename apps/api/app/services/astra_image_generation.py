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


_IMAGE_NOUN_RE = re.compile(
    r"\b(?:poster|banner|flyer|thumbnail|graphic|social post|social media post|image|picture|pic|photo|photograph|png|jpe?g|tasveer|tasvir|tasweer)\b",
    re.IGNORECASE,
)
_IMAGE_REQUEST_PATTERNS = (
    r"\b(create|generate|make|design|draw|render|show|give)\b.{0,80}\b(poster|banner|flyer|thumbnail|graphic|social post|social media post|image|picture|pic|photo|photograph|png|jpe?g)\b",
    r"\b(poster|banner|flyer|thumbnail|graphic|social post|social media post|image|picture|pic|photo|photograph|png|jpe?g)\b.{0,80}\b(create|generate|make|design|draw|render|show|give|need|want)\b",
    r"\b(poster|banner|flyer|thumbnail|graphic|image|picture|pic|photo|png|jpe?g|tasveer|tasvir|tasweer)\b.{0,45}\b(banao|bnao|bna|bnana|bana do|bna do|bana ke do|bana k do|banado|bnado|bana dein|bana den|tayyar karo|generate karo|generate krna|design karo|de do|dedo|chahiye|chaey|chaye)\b",
    r"\b(banao|bnao|bna|bnana|bana do|bna do|bana ke do|bana k do|banado|bnado|bana dein|tayyar karo|generate karo|generate krna|design karo|de do|dedo|chahiye|chaey|chaye)\b.{0,80}\b(poster|banner|flyer|thumbnail|graphic|image|picture|pic|photo|png|jpe?g|tasveer|tasvir|tasweer)\b",
    r"\b(?:code\s+(?:nahi|nai|ni)\s+(?:chahiye|chaey|chaye)|code\s+q\s+dy|code\s+kyun\s+de).{0,90}\b(?:png|image|picture|poster|photo|tasveer)\b",
    r"\b(?:png|jpe?g)\b.{0,80}\b(?:image|picture|poster|photo|tasveer|generate|banao|bnao|chahiye|chaey|chaye)\b",
    r"(پوسٹر|بینر|فلائر|تھمب نیل|تصویر|فوٹو).{0,40}(بناؤ|بنائیں|تیار|جنریٹ|ڈیزائن|دے دو|چاہیے)",
    r"(पोस्टर|बैनर|फ्लायर|थंबनेल|इमेज|तस्वीर|फोटो).{0,40}(बनाओ|बना दो|तैयार|जनरेट|डिज़ाइन|दे दो|चाहिए)",
)

_POSTER_META_COPY_RE = re.compile(
    r"\b(?:mean\s+k|matlab|free\s+(?:main|mein).{0,25}access\s+(?:nai|nahi|ni)|"
    r"code\s+q|code\s+kyun|exact\s+jawab|sawal\s+ka\s+exact|q\s+nai\s+dy|"
    r"kyun\s+nai\s+de|pasand\s+(?:nai|nahi|ni)|paid\s+plan\s+ko|"
    r"mujh(?:e)?\s+(?:png|image|poster)\s+(?:chahiye|chaey|chaye))\b",
    re.IGNORECASE,
)


def is_explicit_image_generation_request(text: str) -> bool:
    value = " ".join((text or "").strip().lower().split())
    if not value:
        return False

    # A short visual noun inside an active conversation means the user wants the asset,
    # not a lecture about it. Pure informational requests remain text tasks.
    tokens = re.findall(r"[a-z0-9]+", value)
    if len(tokens) <= 3 and _IMAGE_NOUN_RE.search(value):
        return not re.search(r"\b(?:kya\s+hai|what\s+is|meaning|matlab\s+kya|bare\s+mein\s+bata)\b", value)

    # "No code, give me PNG" is an explicit asset request even though code is mentioned.
    if re.search(r"\bcode\b.{0,35}\b(?:nahi|nai|ni|q|kyun)\b", value) and _IMAGE_NOUN_RE.search(value):
        return True

    if re.search(r"\b(html|css|svg|code|template|brief|prompt)\b", value) and re.search(
        r"\b(give|provide|write|generate|banao|do|dein)\b", value
    ):
        if re.search(r"\b(html|css|svg)\s+(code|file|template)\b|\bdesign brief\b|\bimage prompt\b", value):
            return False
    return any(re.search(pattern, value, re.IGNORECASE) for pattern in _IMAGE_REQUEST_PATTERNS)


def poster_copy_is_meta_conversation(value: str) -> bool:
    return bool(_POSTER_META_COPY_RE.search(" ".join((value or "").split())))


def poster_planner_instruction(language: str) -> str:
    language_hint = {
        "roman_ur": "Keep the visible poster copy in Roman Urdu unless the user explicitly requested another language.",
        "ur": "Keep the visible poster copy in Urdu unless the user explicitly requested another language.",
        "hi": "Keep the visible poster copy in Hindi unless the user explicitly requested another language.",
    }.get(language, "Keep the visible poster copy in the language requested by the user.")
    return (
        "You are preparing copy for an actual poster renderer. Return JSON only, without markdown or commentary. "
        "Required keys: headline, eyebrow, subheadline, bullets, cta, footer, background_prompt, accent_hex, dark_hex. "
        "bullets must be an array with at most 3 short strings. Keep headline under 42 characters, eyebrow under 24 characters, "
        "subheadline under 105 characters, CTA under 28 characters and footer under 70 characters. "
        "Do not invent phone numbers, addresses, prices, names, qualifications or claims. "
        "Only use factual details explicitly supplied by the user or safe generic wording. "
        "background_prompt must describe a premium advertising key visual with realistic depth, polished lighting, a strong subject on the right, no words, no letters, no logos and clear negative space for copy. "
        "Prefer an editorial Photoshop/Illustrator-style commercial composition, premium brand photography or a realistic product/dashboard mockup instead of a plain gradient. "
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
    if poster_copy_is_meta_conversation(request_text):
        fallback_headline = "Professional Social Media Poster"
        fallback_body = "Premium, clear and customer-ready visual communication."
    elif re.search(r"\bastra(?:\s+ai|ai\.pro)?\b", request_text, re.IGNORECASE):
        fallback_headline = "Astra AI for Smarter Work"
        fallback_body = "Create images, videos and intelligent business workflows with one AI platform."
    else:
        fallback_headline = request_text[:42].rstrip(" ,.;:-") or "Professional Social Media Poster"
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

    headline = _clean_text(data.get("headline"), maximum=42, fallback=fallback_headline)
    subheadline = _clean_text(data.get("subheadline"), maximum=105, fallback=fallback_body)
    cta = _clean_text(data.get("cta"), maximum=28, fallback="Learn More")
    footer = _clean_text(data.get("footer"), maximum=70)

    # Never turn the user's frustration, access question or meta-conversation into poster copy.
    if poster_copy_is_meta_conversation(headline):
        headline = fallback_headline
    if poster_copy_is_meta_conversation(subheadline):
        subheadline = fallback_body
    bullets = [item for item in bullets if not poster_copy_is_meta_conversation(item)]
    if poster_copy_is_meta_conversation(cta):
        cta = "Learn More"
    if poster_copy_is_meta_conversation(footer):
        footer = "Professional design • Ready to download"

    return {
        "headline": headline,
        "eyebrow": _clean_text(data.get("eyebrow"), maximum=24, fallback="PREMIUM SERVICE"),
        "subheadline": subheadline,
        "bullets": bullets,
        "cta": cta,
        "footer": footer,
        "background_prompt": _clean_text(
            data.get("background_prompt"),
            maximum=650,
            fallback=(
                "Premium commercial advertising key visual, realistic editorial quality, polished Photoshop-style art direction, "
                "strong depth and lighting, a relevant subject or product/dashboard mockup on the right, deep royal blue and bright orange accents, "
                "no words, no letters, no typography, no logos, clear negative space on the left for headline and call to action"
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


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def _linear_gradient(size: tuple[int, int], start: tuple[int, int, int], end: tuple[int, int, int], *, horizontal: bool = False) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size, start)
    pixels = image.load()
    length = max(1, width - 1 if horizontal else height - 1)
    for x in range(width):
        for y in range(height):
            pos = x if horizontal else y
            ratio = pos / length
            pixels[x, y] = tuple(int(start[i] + (end[i] - start[i]) * ratio) for i in range(3))
    return image


def _compose_poster(background: bytes, plan: dict[str, Any]) -> bytes:
    width = 1080
    height = 1350
    navy = (7, 26, 61)
    deep_blue = (11, 42, 92)
    canvas = _linear_gradient((width, height), navy, deep_blue).convert("RGBA")
    draw = ImageDraw.Draw(canvas)

    accent = plan["accent_hex"]
    white = "#FFFFFF"
    soft = "#DDE8F6"
    muted = "#AFC3DD"

    # Premium editorial image card on the right.
    visual_box = (545, 92, 1022, 1020)
    visual_size = (visual_box[2] - visual_box[0], visual_box[3] - visual_box[1])
    visual = _fit_background(background, visual_size).convert("RGBA")
    visual_overlay = Image.new("RGBA", visual_size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(visual_overlay)
    for y in range(visual_size[1]):
        alpha = int(35 + 120 * (y / max(1, visual_size[1] - 1)))
        overlay_draw.line((0, y, visual_size[0], y), fill=(5, 18, 45, alpha))
    visual = Image.alpha_composite(visual, visual_overlay)
    mask = _rounded_mask(visual_size, 38)
    canvas.paste(visual, (visual_box[0], visual_box[1]), mask)
    draw.rounded_rectangle(visual_box, radius=38, outline=(255, 255, 255, 65), width=2)

    # Decorative premium shapes.
    draw.ellipse((820, -130, 1220, 270), fill=(255, 122, 0, 38))
    draw.ellipse((-180, 1030, 340, 1550), fill=(38, 145, 255, 34))
    for offset in range(5):
        x = 72 + offset * 18
        draw.ellipse((x, 86, x + 6, 92), fill=(255, 255, 255, 95))

    eyebrow_font = _font(24, bold=True)
    headline_font = _font(72, bold=True)
    sub_font = _font(29)
    bullet_font = _font(24, bold=True)
    cta_font = _font(27, bold=True)
    footer_font = _font(20)
    small_font = _font(18, bold=True)

    # Eyebrow pill.
    eyebrow = str(plan.get("eyebrow") or "PREMIUM SERVICE").upper()
    eyebrow_width = min(420, draw.textbbox((0, 0), eyebrow, font=eyebrow_font)[2] + 56)
    draw.rounded_rectangle((66, 86, 66 + eyebrow_width, 134), radius=24, fill=(255, 122, 0, 235))
    draw.text((94, 98), eyebrow, font=eyebrow_font, fill=white)

    x = 66
    y = 184
    copy_width = 445
    headline_lines = _wrap(draw, plan["headline"], headline_font, copy_width)[:4]
    for line in headline_lines:
        draw.text((x, y), line, font=headline_font, fill=white)
        y += 82

    y += 18
    draw.rounded_rectangle((x, y, x + 92, y + 9), radius=5, fill=accent)
    y += 34

    for line in _wrap(draw, plan["subheadline"], sub_font, copy_width)[:4]:
        draw.text((x, y), line, font=sub_font, fill=soft)
        y += 40

    # Service/value cards create visual hierarchy instead of plain bullets.
    bullets = plan.get("bullets") or []
    if bullets:
        y += 26
    for index, bullet in enumerate(bullets[:3], start=1):
        card_y = y
        draw.rounded_rectangle((x, card_y, x + copy_width, card_y + 74), radius=18, fill=(255, 255, 255, 24), outline=(255, 255, 255, 35), width=1)
        draw.ellipse((x + 18, card_y + 20, x + 52, card_y + 54), fill=accent)
        number = str(index)
        number_box = draw.textbbox((0, 0), number, font=small_font)
        draw.text((x + 35 - (number_box[2] - number_box[0]) / 2, card_y + 26), number, font=small_font, fill=white)
        lines = _wrap(draw, bullet, bullet_font, copy_width - 90)[:2]
        for line_index, line in enumerate(lines):
            draw.text((x + 70, card_y + 18 + line_index * 29), line, font=bullet_font, fill=white)
        y += 88

    # CTA sits in a strong bottom conversion card.
    bottom_top = 1080
    draw.rounded_rectangle((48, bottom_top, 1032, 1292), radius=34, fill=(255, 255, 255, 245))
    draw.rounded_rectangle((72, bottom_top + 32, 278, bottom_top + 72), radius=20, fill=(7, 26, 61, 245))
    draw.text((96, bottom_top + 43), "TAKE THE NEXT STEP", font=small_font, fill=white)

    cta = plan["cta"]
    cta_width = min(470, max(250, draw.textbbox((0, 0), cta, font=cta_font)[2] + 78))
    draw.rounded_rectangle((72, bottom_top + 100, 72 + cta_width, bottom_top + 166), radius=18, fill=accent)
    draw.text((108, bottom_top + 117), cta, font=cta_font, fill=white)

    footer = plan.get("footer") or "Professional design • Ready to download"
    footer_lines = _wrap(draw, footer, footer_font, 420)[:2]
    footer_y = bottom_top + 108
    for line in footer_lines:
        draw.text((570, footer_y), line, font=footer_font, fill="#213B62")
        footer_y += 28

    draw.text((570, bottom_top + 174), "ASTRA CREATIVE", font=small_font, fill="#617895")

    output = io.BytesIO()
    canvas.convert("RGB").save(output, format="PNG", optimize=True, quality=95)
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
        "Vertical 4:5 premium social media advertising key visual, realistic commercial photography or polished 3D editorial art, "
        "strong subject on the right, deep royal blue and bright orange lighting accents, sophisticated depth, no words, no letters, "
        "no typography, no logos, no watermark, clean negative space on the left. Avoid plain gradients and generic template backgrounds."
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
    cost = _estimate_cost_microusd(model, width=1080, height=1350)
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
            "width": 1080,
            "height": 1350,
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
        width=1080,
        height=1350,
        estimated_cost_microusd=cost,
    )
