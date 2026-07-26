from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AIExecution, AIProvider, AIUsageLedger, User
from app.services.astra_attachments import current_plan_code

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
    website_used: int
    website_limit: int | None
    file_used: int
    file_limit: int | None
    image_used: int
    image_limit: int | None

    def remaining(self, category: UsageCategory) -> int | None:
        used = int(getattr(self, f"{category}_used"))
        limit = getattr(self, f"{category}_limit")
        return None if limit is None else max(0, int(limit) - used)

    def public_dict(self) -> dict[str, Any]:
        return {
            "plan_code": self.plan_code,
            "window_started_at": self.window_started_at.isoformat(),
            "reset_at": self.reset_at.isoformat(),
            "text_used": self.text_used,
            "text_limit": self.text_limit,
            "text_remaining": self.remaining("text"),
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
    value = (text or "").strip().lower()
    if re.search(r"[\u0600-\u06ff]", value):
        return "ur"
    if re.search(r"[\u0900-\u097f]", value):
        return "hi"

    # Roman Urdu is intentionally broad because real users write it with
    # inconsistent spelling, shortened words and English technical terms.
    # The detector only needs to select the response language; it does not
    # make entitlement, safety or identity decisions.
    roman_words = {
        "acha", "achha", "ap", "aap", "ab", "agar", "aj", "aaj", "answer", "apka", "apki",
        "bat", "baat", "bata", "batao", "batay", "bataye", "chahiye", "dain", "dein", "dena",
        "ham", "hum", "hamara", "hamari", "hai", "hain", "ho", "hoga", "hogi", "hua", "hui",
        "iska", "iske", "isko", "ka", "kar", "karein", "karna", "karo", "kaise", "kahan", "kia",
        "kiya", "kya", "krna", "kro", "lekin", "main", "mein", "mera", "meri", "mujhe", "na",
        "nahi", "nai", "ne", "ni", "ny", "par", "pe", "per", "phir", "pocha", "poocha", "rha",
        "rhe", "rhi", "rhy", "roman", "samajh", "sahi", "sath", "se", "sunu", "sunao", "theek",
        "tha", "thi", "thay", "to", "tu", "urdu", "wala", "wali", "wo", "woh", "ye", "yeh",
        "zara", "zyada", "kam", "konsa", "kon", "kese", "kesy", "chahta", "chahti", "chahte",
        "banani", "banao", "bnana", "free",
    }
    tokens = re.findall(r"[a-z]+", value)
    matches = sum(1 for token in tokens if token in roman_words)
    density = matches / max(1, len(tokens))
    if matches >= 2 or (matches >= 1 and len(tokens) <= 5) or (matches >= 3 and density >= 0.18):
        return "roman_ur"
    return "en"


def localized_message(language: str, key: str, *, reset_at: datetime, remaining: int | None = None) -> str:
    reset_label = reset_at.strftime("%H:%M UTC")
    messages: dict[str, dict[str, str]] = {
        "en": {
            "capacity_unavailable": "Free AI capacity is temporarily busy. Please retry shortly, or upgrade for priority access and powerful premium models.",
            "daily_limit": f"Your Free AI allowance is complete. Upgrade now for uninterrupted access, or continue free after your rolling allowance resets around {reset_label}.",
            "website_limit": "Your free website-analysis allowance is complete. Upgrade for additional websites, deeper crawling and premium research.",
            "file_limit": "Your free file-analysis allowance is complete. Upgrade for larger files, more pages and advanced document analysis.",
            "image_limit": "Your free image/poster allowance is complete. Upgrade for more high-quality generations and premium creative models.",
            "first_nudge": "Enjoying Astra? Premium Power unlocks stronger models, larger projects, advanced tools and complete professional builds while your Free Plan remains available for high-quality everyday work.",
            "soft_nudge": f"You have {remaining} free requests left in this allowance. Premium Power unlocks stronger models, larger projects and advanced agents.",
            "strong_nudge": f"Only {remaining} free requests remain. Upgrade for uninterrupted access and premium Power models.",
            "heavy_blueprint": "This is a substantial project. Astra can complete it with premium models and agents; on Free, I will give you a useful smart blueprint instead of pretending to execute the full build.",
        },
        "roman_ur": {
            "capacity_unavailable": "Free AI capacity is waqt busy hai. Thori dair baad dobara try karein, ya priority access aur powerful premium models ke liye plan upgrade karein.",
            "daily_limit": f"Aapki Free AI allowance complete ho gayi hai. Abhi upgrade karke bina rukawat jari rakhein, ya rolling allowance taqreeban {reset_label} par reset hone ke baad Free dobara use karein.",
            "website_limit": "Aapki free website-analysis allowance complete ho gayi hai. Mazeed websites, deep crawling aur premium research ke liye plan upgrade karein.",
            "file_limit": "Aapki free file-analysis allowance complete ho gayi hai. Bari files, zyada pages aur advanced document analysis ke liye plan upgrade karein.",
            "image_limit": "Aapki free image/poster allowance complete ho gayi hai. Mazeed high-quality generations aur premium creative models ke liye plan upgrade karein.",
            "first_nudge": "Astra ka experience pasand aa raha hai? Premium Power se stronger models, large projects, advanced tools aur complete professional builds unlock hote hain, jabke Free Plan rozmarra ke high-quality kaam ke liye available rehta hai.",
            "soft_nudge": f"Aapki Free allowance mein {remaining} requests baqi hain. Premium Power se stronger models, large projects aur advanced agents unlock hote hain.",
            "strong_nudge": f"Sirf {remaining} free requests baqi hain. Bina rukawat aur premium Power models ke liye plan upgrade karein.",
            "heavy_blueprint": "Yeh ek heavy project hai. Astra premium models aur agents ke saath isay complete kar sakta hai; Free Plan mein main fake execution ke bajaye iska useful smart blueprint dunga.",
        },
        "ur": {
            "capacity_unavailable": "فری اے آئی کی گنجائش اس وقت مصروف ہے۔ کچھ دیر بعد دوبارہ کوشش کریں، یا ترجیحی رسائی اور طاقتور پریمیم ماڈلز کے لیے پلان اپ گریڈ کریں۔",
            "daily_limit": f"آپ کی فری اے آئی حد مکمل ہو گئی ہے۔ ابھی اپ گریڈ کر کے بلا رکاوٹ جاری رکھیں، یا رولنگ حد تقریباً {reset_label} پر ری سیٹ ہونے کے بعد دوبارہ فری استعمال کریں۔",
            "website_limit": "آپ کی فری ویب سائٹ اینالیسس حد مکمل ہو گئی ہے۔ مزید ویب سائٹس، ڈیپ کرالنگ اور پریمیم ریسرچ کے لیے پلان اپ گریڈ کریں۔",
            "file_limit": "آپ کی فری فائل اینالیسس حد مکمل ہو گئی ہے۔ بڑی فائلوں، زیادہ صفحات اور ایڈوانسڈ ڈاکیومنٹ اینالیسس کے لیے پلان اپ گریڈ کریں۔",
            "image_limit": "آپ کی فری امیج/پوسٹر حد مکمل ہو گئی ہے۔ مزید ہائی کوالٹی جنریشنز اور پریمیم کری ایٹو ماڈلز کے لیے پلان اپ گریڈ کریں۔",
            "first_nudge": "آسٹرا کا تجربہ پسند آ رہا ہے؟ پریمیم پاور سے طاقتور ماڈلز، بڑے پراجیکٹس، ایڈوانسڈ ٹولز اور مکمل پروفیشنل بلڈز ان لاک ہوتے ہیں، جبکہ فری پلان روزمرہ کے اعلیٰ معیار کے کام کے لیے دستیاب رہتا ہے۔",
            "soft_nudge": f"آپ کی فری حد میں {remaining} ریکویسٹس باقی ہیں۔ پریمیم پاور سے طاقتور ماڈلز، بڑے پراجیکٹس اور ایڈوانسڈ ایجنٹس ملتے ہیں۔",
            "strong_nudge": f"صرف {remaining} فری ریکویسٹس باقی ہیں۔ بلا رکاوٹ استعمال کے لیے پلان اپ گریڈ کریں۔",
            "heavy_blueprint": "یہ ایک ہیوی پراجیکٹ ہے۔ آسٹرا پریمیم ماڈلز اور ایجنٹس کے ساتھ اسے مکمل کر سکتا ہے؛ فری پلان میں میں مکمل بلڈ کا دعویٰ کرنے کے بجائے ایک مفید اسمارٹ بلیوپرنٹ دوں گا۔",
        },
        "hi": {
            "capacity_unavailable": "फ्री AI क्षमता अभी व्यस्त है। थोड़ी देर बाद दोबारा प्रयास करें, या प्राथमिकता और शक्तिशाली प्रीमियम मॉडल्स के लिए प्लान अपग्रेड करें।",
            "daily_limit": f"आपकी Free AI सीमा पूरी हो गई है। अभी अपग्रेड करके बिना रुकावट जारी रखें, या रोलिंग सीमा लगभग {reset_label} पर रीसेट होने के बाद फिर Free उपयोग करें।",
            "website_limit": "आपकी फ्री वेबसाइट-विश्लेषण सीमा पूरी हो गई है। अधिक वेबसाइट, डीप क्रॉलिंग और प्रीमियम रिसर्च के लिए प्लान अपग्रेड करें।",
            "file_limit": "आपकी फ्री फाइल-विश्लेषण सीमा पूरी हो गई है। बड़ी फाइल, अधिक पेज और एडवांस्ड डॉक्यूमेंट विश्लेषण के लिए प्लान अपग्रेड करें।",
            "image_limit": "आपकी फ्री इमेज/पोस्टर सीमा पूरी हो गई है। अधिक हाई-क्वालिटी जनरेशन और प्रीमियम क्रिएटिव मॉडल्स के लिए प्लान अपग्रेड करें।",
            "first_nudge": "Astra का अनुभव पसंद आ रहा है? Premium Power से शक्तिशाली मॉडल, बड़े प्रोजेक्ट, एडवांस्ड टूल और पूर्ण प्रोफेशनल बिल्ड अनलॉक होते हैं, जबकि Free Plan रोज़मर्रा के हाई-क्वालिटी काम के लिए उपलब्ध रहता है।",
            "soft_nudge": f"आपकी Free सीमा में {remaining} अनुरोध बाकी हैं। Premium Power से शक्तिशाली मॉडल, बड़े प्रोजेक्ट और एडवांस्ड एजेंट मिलते हैं।",
            "strong_nudge": f"केवल {remaining} फ्री अनुरोध बाकी हैं। बिना रुकावट के लिए प्लान अपग्रेड करें।",
            "heavy_blueprint": "यह एक भारी प्रोजेक्ट है। Astra प्रीमियम मॉडल्स और एजेंट्स के साथ इसे पूरा कर सकता है; Free Plan में मैं पूरा बिल्ड करने का झूठा दावा करने के बजाय उपयोगी स्मार्ट ब्लूप्रिंट दूँगा।",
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
    research_without_direct_url = mode == "research" and not re.search(r"https?://", content or "", re.IGNORECASE)
    return bool(
        research_without_direct_url
        or attachment_count > 1
        or use_company_brain
        or len(content or "") > 3500
        or any(re.search(pattern, value, re.IGNORECASE) for pattern in patterns)
    )


def _recent_root_executions(db: Session, *, tenant_id: str, user_id: str, since: datetime) -> list[AIExecution]:
    rows = list(db.scalars(
        select(AIExecution).where(
            AIExecution.tenant_id == tenant_id,
            AIExecution.requested_by_user_id == user_id,
            AIExecution.created_at >= since,
            AIExecution.status.in_(("running", "completed")),
        ).order_by(AIExecution.created_at.asc())
    ).all())
    return [
        item for item in rows
        if str((item.execution_metadata or {}).get("surface") or "") == "astra-ai"
        and not bool((item.execution_metadata or {}).get("internal_continuation"))
        and not bool((item.execution_metadata or {}).get("internal_quality_retry"))
        and not bool((item.execution_metadata or {}).get("internal_quality_review"))
    ]


def usage_snapshot(db: Session, *, tenant_id: str, user_id: str) -> AstraUsageSnapshot:
    settings = get_settings()
    now = utc_now()
    since = now - timedelta(hours=24)
    plan_code = current_plan_code(db, tenant_id)
    rows = _recent_root_executions(db, tenant_id=tenant_id, user_id=user_id, since=since)
    counts = {"text": 0, "website": 0, "file": 0, "image": 0}
    for item in rows:
        category = str((item.execution_metadata or {}).get("astra_usage_category") or "text")
        if category not in counts:
            category = "text"
        counts[category] += 1
    if plan_code == "astra_free":
        limits = {
            "text": settings.astra_free_daily_text_requests,
            "website": settings.astra_free_daily_website_analyses,
            "file": settings.astra_free_daily_file_analyses,
            "image": settings.astra_free_daily_image_generations,
        }
    else:
        limits = {"text": None, "website": None, "file": None, "image": None}
    oldest = rows[0].created_at if rows else now
    reset_at = max(now, oldest + timedelta(hours=24)) if rows else now + timedelta(hours=24)
    return AstraUsageSnapshot(
        plan_code=plan_code,
        window_started_at=since,
        reset_at=reset_at,
        text_used=counts["text"],
        text_limit=limits["text"],
        website_used=counts["website"],
        website_limit=limits["website"],
        file_used=counts["file"],
        file_limit=limits["file"],
        image_used=counts["image"],
        image_limit=limits["image"],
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
    # Serialize parallel requests for the same user so the daily allowance cannot be bypassed by concurrency.
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    snapshot = usage_snapshot(db, tenant_id=tenant_id, user_id=user_id)
    if snapshot.text_limit is not None and snapshot.text_used >= snapshot.text_limit:
        raise AstraPlanLimitError(
            code="ASTRA_FREE_DAILY_LIMIT",
            message=localized_message(language, "daily_limit", reset_at=snapshot.reset_at),
            reset_at=snapshot.reset_at,
            snapshot=snapshot,
        )
    category_limit = getattr(snapshot, f"{category}_limit")
    category_used = getattr(snapshot, f"{category}_used")
    if category_limit is not None and category_used >= category_limit:
        key = {"website": "website_limit", "file": "file_limit", "image": "image_limit"}.get(category, "daily_limit")
        raise AstraPlanLimitError(
            code=f"ASTRA_FREE_{category.upper()}_LIMIT",
            message=localized_message(language, key, reset_at=snapshot.reset_at),
            reset_at=snapshot.reset_at,
            snapshot=snapshot,
        )
    return snapshot


def upgrade_nudge(*, language: str, snapshot: AstraUsageSnapshot) -> str | None:
    settings = get_settings()
    remaining = snapshot.remaining("text")
    if snapshot.plan_code != "astra_free" or remaining is None:
        return None
    used = snapshot.text_used
    if used == 1:
        return localized_message(language, "first_nudge", reset_at=snapshot.reset_at, remaining=remaining)
    if used >= settings.astra_free_strong_upgrade_after:
        return localized_message(language, "strong_nudge", reset_at=snapshot.reset_at, remaining=remaining)
    if used >= settings.astra_free_soft_upgrade_after:
        return localized_message(language, "soft_nudge", reset_at=snapshot.reset_at, remaining=remaining)
    return None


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
