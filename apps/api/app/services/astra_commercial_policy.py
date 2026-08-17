from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AIExecution, AIProvider, AIUsageLedger, AIWorkspaceMessage, User
from app.services.astra_attachments import current_plan_code
from app.services.astra_final_core import mode_family

UsageCategory = Literal["text", "website", "file", "image"]


class AstraPlanLimitError(RuntimeError):
    def __init__(self, *, code: str, message: str, reset_at: datetime, snapshot: "AstraUsageSnapshot") -> None:
        self.code = code
        self.message = message
        self.reset_at = reset_at
        self.snapshot = snapshot
        super().__init__(message)


@dataclass(frozen=True)
class AstraUsageSnapshot:
    plan_code: str
    window_started_at: datetime
    reset_at: datetime
    text_used: int
    text_limit: int | None
    text_full_quality_limit: int | None
    website_used: int
    website_limit: int | None
    file_used: int
    file_limit: int | None
    image_used: int
    image_limit: int | None
    category_reset_at: dict[str, datetime] = field(default_factory=dict)

    def remaining(self, category: UsageCategory) -> int | None:
        used = int(getattr(self, f"{category}_used"))
        limit = getattr(self, f"{category}_limit")
        return None if limit is None else max(0, int(limit) - used)

    def reset_for(self, category: UsageCategory) -> datetime:
        return self.category_reset_at.get(category, self.reset_at)

    @property
    def full_quality_remaining(self) -> int | None:
        if self.text_full_quality_limit is None:
            return None
        return max(0, int(self.text_full_quality_limit) - self.text_used)

    @property
    def lite_active(self) -> bool:
        return bool(
            self.plan_code == "astra_free"
            and self.text_full_quality_limit is not None
            and self.text_used >= self.text_full_quality_limit
            and self.text_limit is not None
            and self.text_used < self.text_limit
        )

    def public_dict(self) -> dict[str, Any]:
        return {
            "plan_code": self.plan_code,
            "window_started_at": self.window_started_at.isoformat(),
            "reset_at": self.reset_at.isoformat(),
            "category_reset_at": {
                key: value.isoformat()
                for key, value in self.category_reset_at.items()
            },
            "text_used": self.text_used,
            "text_limit": self.text_limit,
            "text_remaining": self.remaining("text"),
            "text_full_quality_limit": self.text_full_quality_limit,
            "text_full_quality_remaining": self.full_quality_remaining,
            "lite_active": self.lite_active,
            "website_used": self.website_used,
            "website_limit": self.website_limit,
            "website_remaining": self.remaining("website"),
            "file_used": self.file_used,
            "file_limit": self.file_limit,
            "file_remaining": self.remaining("file"),
            "image_used": self.image_used,
            "image_limit": self.image_limit,
            "image_remaining": self.remaining("image"),
        }


def utc_now() -> datetime:
    return datetime.now(UTC)


def detect_language(text: str) -> str:
    """Return a routing hint, not a hard translation instruction.

    Known Urdu/Hindi/Roman-Urdu inputs keep their optimized localized paths.
    Everything else uses ``auto`` so the model mirrors the user's actual language
    instead of incorrectly forcing English for Spanish, Arabic, French, etc.
    """
    value = (text or "").strip().lower()

    roman_words = {
        "acha", "achha", "ap", "aap", "ab", "agar", "aj", "aaj", "apka", "apki",
        "bat", "baat", "bata", "batao", "bataho", "batay", "bataye", "chahiye", "chahye", "chye",
        "dain", "dein", "dena", "ham", "hum", "hamara", "hamari", "hai", "hain", "hy", "ho",
        "hoga", "hogi", "hua", "hui", "iska", "iske", "isko", "ka", "kar", "karein", "karna",
        "karo", "krdo", "kro", "kaise", "kese", "kesy", "kahan", "kia", "kiya", "kya", "lekin",
        "main", "mein", "mera", "meri", "meje", "mje", "mjhy", "mujhe", "na", "nahi", "nai", "ne", "ni",
        "ny", "par", "pe", "per", "phir", "pocha", "poocha", "rha", "rhe", "rhi", "rhy", "roman",
        "samajh", "smjh", "sahi", "sath", "se", "sunu", "sunao", "theek", "tha", "thi", "thay",
        "to", "tu", "urdu", "wala", "wali", "wo", "woh", "ye", "yeh", "yar", "yaar", "yrr",
        "zara", "zyada", "kam", "konsa", "kon", "chahta", "chahti", "chahte", "banani", "banao",
        "banvani", "banwani", "banwana", "bnana", "bnani", "bnwani", "bnwana", "bnao", "websit",
    }
    tokens = re.findall(r"[a-z]+", value)
    matches = sum(1 for token in tokens if token in roman_words)
    density = matches / max(1, len(tokens))
    if matches >= 2 or (matches >= 1 and len(tokens) <= 5) or (matches >= 3 and density >= 0.18):
        return "roman_ur"

    # Preserve strong explicit/localized paths without misclassifying every
    # Arabic-script or Devanagari language as Urdu/Hindi.
    if re.search(r"[\u0600-\u06ff]", value) and re.search(
        r"(?:\b(?:urdu|aap|hai)\b|اردو|آپ|ہے|ہیں|کیا|میں|مجھے|اچھی|ویب|سائٹ|آئیڈیا|دو|بناؤ|بنانی|کاروبار|کمپنی)",
        value,
        re.I,
    ):
        return "ur"
    if re.search(r"[\u0900-\u097f]", value) and re.search(r"(?:हिंदी|आप|है|हैं|क्या|मुझे|मैं)", value):
        return "hi"

    english_markers = {
        "the", "and", "you", "your", "i", "we", "is", "are", "can", "could", "please", "help",
        "hello", "hi", "thanks", "thank", "what", "how", "why", "when", "where", "make", "create",
        "build", "website", "business", "code", "research", "explain", "tell", "give", "write", "proposal",
    }
    english_matches = sum(1 for token in tokens if token in english_markers)
    if english_matches >= 2 or (english_matches >= 1 and len(tokens) <= 3):
        return "en"

    # Let the intelligence layer mirror any other world language automatically.
    return "auto"


def localized_message(language: str, key: str, *, reset_at: datetime, remaining: int | None = None) -> str:
    del reset_at
    messages: dict[str, dict[str, str]] = {
        "en": {
            "capacity_unavailable": "Astra could not complete this response right now. No Free allowance was used; please retry in a moment.",
            "daily_limit": "Your Free chat allowance is complete for now. You can continue after the rolling allowance resets, or view plans for uninterrupted access.",
            "website_limit": "Today’s Free website analysis has been used. Normal text chat is still available.",
            "file_limit": "Today’s Free file analysis has been used. Normal text chat is still available.",
            "image_limit": "Today’s 2 Free poster/image generations have been used. Normal text chat is still available.",
            "soft_nudge": "Your full-quality Free allowance is getting close to its daily transition. Astra Lite will continue automatically afterwards.",
            "strong_nudge": "Astra Lite will start soon so your conversation can continue without a sudden stop.",
            "lite_active": "Astra Lite is now active. Full-quality Free access returns when your rolling allowance resets.",
            "heavy_blueprint": "Astra can complete this project. On Free, I will first give you a useful preview, structure and execution approach so you can judge the quality; complete editable files, advanced tools and downloadable deliverables unlock on a paid plan.",
        },
        "roman_ur": {
            "capacity_unavailable": "Astra is waqt yeh response complete nahi kar saka. Aapki Free allowance use nahi hui; thori dair baad dobara try karein.",
            "daily_limit": "Aapki Free chat allowance filhal complete hai. Rolling allowance reset hone ke baad dobara jari rakhein, ya bina rukawat access ke liye plans dekhein.",
            "website_limit": "Aaj ki Free website analysis use ho chuki hai. Normal text chat abhi bhi available hai.",
            "file_limit": "Aaj ki Free file analysis use ho chuki hai. Normal text chat abhi bhi available hai.",
            "image_limit": "Aaj ki 2 Free poster/image generations use ho chuki hain. Normal text chat abhi bhi available hai.",
            "soft_nudge": "Aapki full-quality Free allowance transition ke qareeb hai. Iske baad Astra Lite automatically conversation jari rakhega.",
            "strong_nudge": "Astra Lite jald active hoga taake conversation achanak band na ho.",
            "lite_active": "Astra Lite ab active hai. Rolling allowance reset hone par full-quality Free access wapas aa jayega.",
            "heavy_blueprint": "Yeh kaam Astra complete kar sakta hai. Free Plan mein main pehle useful preview, structure aur execution approach dunga taake aap quality dekh saken; complete editable files, advanced tools aur downloadable deliverables paid plan mein unlock hoti hain.",
        },
        "ur": {
            "capacity_unavailable": "آسٹرا اس وقت یہ جواب مکمل نہیں کر سکا۔ آپ کی فری حد استعمال نہیں ہوئی؛ کچھ دیر بعد دوبارہ کوشش کریں۔",
            "daily_limit": "آپ کی فری چیٹ حد فی الحال مکمل ہے۔ رولنگ حد ری سیٹ ہونے کے بعد دوبارہ جاری رکھیں، یا بلا رکاوٹ رسائی کے لیے پلانز دیکھیں۔",
            "website_limit": "آج کی فری ویب سائٹ اینالیسس استعمال ہو چکی ہے۔ عام ٹیکسٹ چیٹ اب بھی دستیاب ہے۔",
            "file_limit": "آج کی فری فائل اینالیسس استعمال ہو چکی ہے۔ عام ٹیکسٹ چیٹ اب بھی دستیاب ہے۔",
            "image_limit": "آج کی فری پوسٹر/امیج جنریشن استعمال ہو چکی ہے۔ عام ٹیکسٹ چیٹ اب بھی دستیاب ہے۔",
            "soft_nudge": "آپ کی فل کوالٹی فری حد منتقلی کے قریب ہے۔ اس کے بعد آسٹرا لائٹ خودکار طور پر بات چیت جاری رکھے گا۔",
            "strong_nudge": "آسٹرا لائٹ جلد فعال ہو گا تاکہ بات چیت اچانک بند نہ ہو۔",
            "lite_active": "آسٹرا لائٹ اب فعال ہے۔ رولنگ حد ری سیٹ ہونے پر فل کوالٹی فری رسائی واپس آ جائے گی۔",
            "heavy_blueprint": "آسٹرا یہ کام مکمل کر سکتا ہے۔ فری پلان میں پہلے مفید پری ویو، اسٹرکچر اور عمل کا طریقہ دیا جائے گا تاکہ آپ معیار دیکھ سکیں؛ مکمل قابلِ ترمیم فائلیں، ایڈوانسڈ ٹولز اور ڈاؤن لوڈ ایبل نتائج پیڈ پلان میں ملتے ہیں۔",
        },
        "hi": {
            "capacity_unavailable": "Astra अभी यह उत्तर पूरा नहीं कर सका। आपकी Free सीमा उपयोग नहीं हुई; थोड़ी देर बाद दोबारा प्रयास करें।",
            "daily_limit": "आपकी Free chat सीमा फिलहाल पूरी है। रोलिंग सीमा रीसेट होने के बाद जारी रखें, या बिना रुकावट के लिए प्लान देखें।",
            "website_limit": "आज का Free वेबसाइट विश्लेषण उपयोग हो चुका है। सामान्य टेक्स्ट चैट अभी भी उपलब्ध है।",
            "file_limit": "आज का Free फाइल विश्लेषण उपयोग हो चुका है। सामान्य टेक्स्ट चैट अभी भी उपलब्ध है।",
            "image_limit": "आज का Free पोस्टर/इमेज जनरेशन उपयोग हो चुका है। सामान्य टेक्स्ट चैट अभी भी उपलब्ध है।",
            "soft_nudge": "आपकी full-quality Free सीमा बदलाव के करीब है। इसके बाद Astra Lite अपने आप बातचीत जारी रखेगा।",
            "strong_nudge": "Astra Lite जल्द सक्रिय होगा ताकि बातचीत अचानक बंद न हो।",
            "lite_active": "Astra Lite अब सक्रिय है। रोलिंग सीमा रीसेट होने पर full-quality Free access वापस आएगा।",
            "heavy_blueprint": "Astra यह काम पूरा कर सकता है। Free Plan में पहले उपयोगी preview, structure और execution approach मिलेगा ताकि आप quality देख सकें; complete editable files, advanced tools और downloadable deliverables paid plan में unlock होते हैं।",
        },
    }
    return messages.get(language, messages["en"])[key]


def classify_usage_category(*, content: str, attachment_ids: list[str], image_requested: bool = False) -> UsageCategory:
    if image_requested:
        return "image"
    if attachment_ids:
        return "file"
    if re.search(r"https?://", content or "", re.IGNORECASE):
        return "website"
    return "text"


def is_heavy_free_request(*, content: str, mode: str, attachment_count: int, use_company_brain: bool) -> bool:
    value = (content or "").lower()
    patterns = (
        r"\bcomplete (website|web app|application|software|system|project)\b",
        r"\bfull (website|app|software|system|codebase|project)\b",
        r"\bbuild (me )?(a |an )?(complete|full|production)\b",
        r"\b(zip|repository|deploy|deployment|multi-agent|deep research|crawl the whole|entire website)\b",
        r"\bpoori (website|app|application|software|system|project)\b",
        r"\bcomplete bana(o|do|kar)\b",
        r"\bsaara code\b",
    )
    research_without_direct_url = mode_family(mode) == "research" and not re.search(r"https?://", content or "", re.IGNORECASE)
    return bool(
        research_without_direct_url
        or attachment_count > 1
        or use_company_brain
        or len(content or "") > 3500
        or any(re.search(pattern, value, re.IGNORECASE) for pattern in patterns)
    )


def _successful_customer_turns(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    since: datetime,
) -> list[tuple[AIWorkspaceMessage, AIExecution]]:
    rows = list(
        db.execute(
            select(AIWorkspaceMessage, AIExecution)
            .join(AIExecution, AIExecution.id == AIWorkspaceMessage.execution_id)
            .where(
                AIWorkspaceMessage.tenant_id == tenant_id,
                AIWorkspaceMessage.role == "assistant",
                AIWorkspaceMessage.created_at >= since,
                AIExecution.tenant_id == tenant_id,
                AIExecution.requested_by_user_id == user_id,
                AIExecution.status == "completed",
            )
            .order_by(AIWorkspaceMessage.created_at.asc(), AIWorkspaceMessage.id.asc())
        ).all()
    )
    return [
        (message, execution)
        for message, execution in rows
        if str((execution.execution_metadata or {}).get("surface") or "") == "astra-ai"
        and not bool((message.message_metadata or {}).get("internal_continuation"))
        and not bool((message.message_metadata or {}).get("ui_hidden"))
    ]


def usage_snapshot(db: Session, *, tenant_id: str, user_id: str) -> AstraUsageSnapshot:
    settings = get_settings()
    now = utc_now()
    since = now - timedelta(hours=24)
    plan_code = current_plan_code(db, tenant_id)
    rows = _successful_customer_turns(db, tenant_id=tenant_id, user_id=user_id, since=since)
    counts = {"text": 0, "website": 0, "file": 0, "image": 0}
    category_times: dict[str, list[datetime]] = {
        "text": [],
        "website": [],
        "file": [],
        "image": [],
    }
    for message, execution in rows:
        message_metadata = dict(message.message_metadata or {})
        execution_metadata = dict(execution.execution_metadata or {})
        category = str(
            message_metadata.get("astra_usage_category")
            or execution_metadata.get("astra_usage_category")
            or "text"
        )
        if category not in counts:
            category = "text"
        counts[category] += 1
        category_times[category].append(message.created_at)

    if plan_code == "astra_free":
        # Free text chat is intentionally not capped by a fixed daily message count.
        # Heavy/high-value work is governed contextually by is_heavy_free_request(),
        # while scarce tools such as website/file/image analysis retain separate limits.
        limits = {
            "text": None,
            "text_full_quality": None,
            "website": settings.astra_free_daily_website_analyses,
            "file": settings.astra_free_daily_file_analyses,
            "image": settings.astra_free_daily_image_generations,
        }
    else:
        limits = {
            "text": None,
            "text_full_quality": None,
            "website": None,
            "file": None,
            "image": None,
        }

    category_reset_at = {
        category: max(now, values[0] + timedelta(hours=24))
        if values
        else now + timedelta(hours=24)
        for category, values in category_times.items()
    }
    reset_at = category_reset_at["text"]
    return AstraUsageSnapshot(
        plan_code=plan_code,
        window_started_at=since,
        reset_at=reset_at,
        text_used=counts["text"],
        text_limit=limits["text"],
        text_full_quality_limit=limits["text_full_quality"],
        website_used=counts["website"],
        website_limit=limits["website"],
        file_used=counts["file"],
        file_limit=limits["file"],
        image_used=counts["image"],
        image_limit=limits["image"],
        category_reset_at=category_reset_at,
    )


def ensure_request_available(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    category: UsageCategory,
    language: str,
) -> AstraUsageSnapshot:
    plan_code = current_plan_code(db, tenant_id)
    if plan_code != "astra_free":
        return usage_snapshot(db, tenant_id=tenant_id, user_id=user_id)

    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    snapshot = usage_snapshot(db, tenant_id=tenant_id, user_id=user_id)

    if category == "text" and snapshot.text_limit is not None and snapshot.text_used >= snapshot.text_limit:
        raise AstraPlanLimitError(
            code="ASTRA_FREE_DAILY_LIMIT",
            message=localized_message(language, "daily_limit", reset_at=snapshot.reset_at),
            reset_at=snapshot.reset_for("text"),
            snapshot=snapshot,
        )

    category_limit = getattr(snapshot, f"{category}_limit")
    category_used = getattr(snapshot, f"{category}_used")
    if category_limit is not None and category_used >= category_limit:
        key = {
            "website": "website_limit",
            "file": "file_limit",
            "image": "image_limit",
        }.get(category, "daily_limit")
        raise AstraPlanLimitError(
            code=f"ASTRA_FREE_{category.upper()}_LIMIT",
            message=localized_message(language, key, reset_at=snapshot.reset_for(category)),
            reset_at=snapshot.reset_for(category),
            snapshot=snapshot,
        )
    return snapshot


def upgrade_nudge(*, language: str, snapshot: AstraUsageSnapshot) -> str | None:
    del language
    # Count-based upgrade nudges are retired. Product surfaces may still show a
    # lightweight first-success prompt and contextual heavy-project upgrade guidance.
    return None if snapshot.plan_code == "astra_free" else None


def free_service_tier(snapshot: AstraUsageSnapshot) -> Literal["full", "lite"]:
    del snapshot
    return "full"


def _openai_cost_rows(db: Session, *, user_id: str | None, since: datetime) -> list[int]:
    query = (
        select(AIUsageLedger.cost_microusd, AIExecution.execution_metadata)
        .join(AIExecution, AIExecution.id == AIUsageLedger.execution_id)
        .join(AIProvider, AIProvider.id == AIUsageLedger.provider_id)
        .where(
            AIProvider.provider_key == "openai-free-adapter",
            AIUsageLedger.occurred_at >= since,
            AIExecution.status.in_(("completed", "failed")),
        )
    )
    if user_id is not None:
        query = query.where(AIExecution.requested_by_user_id == user_id)
    values: list[int] = []
    for cost, metadata in db.execute(query).all():
        record = metadata or {}
        if str(record.get("surface") or "") != "astra-ai":
            continue
        if str(record.get("response_plan_code") or "") != "astra_free":
            continue
        values.append(int(cost or 0))
    return values


def openai_emergency_budget_available(db: Session, *, user_id: str | None) -> tuple[bool, str | None]:
    settings = get_settings()
    if not settings.astra_free_openai_emergency_enabled:
        return False, "OpenAI emergency fallback is disabled"
    now = utc_now()
    user_cost = sum(_openai_cost_rows(db, user_id=user_id, since=now - timedelta(days=30))) if user_id else 0
    global_daily = sum(_openai_cost_rows(db, user_id=None, since=now - timedelta(days=1)))
    global_monthly = sum(_openai_cost_rows(db, user_id=None, since=now - timedelta(days=30)))
    if user_id and user_cost >= settings.astra_free_openai_user_monthly_budget_microusd:
        return False, "Free OpenAI emergency allowance is exhausted for this user"
    if global_daily >= settings.astra_free_openai_global_daily_budget_microusd:
        return False, "Free OpenAI emergency daily budget is exhausted"
    if global_monthly >= settings.astra_free_openai_global_monthly_budget_microusd:
        return False, "Free OpenAI emergency monthly budget is exhausted"
    return True, None
