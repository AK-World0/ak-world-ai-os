from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PromptTemplate, Tenant


BUILTIN_PROMPT_TEMPLATES: list[dict[str, object]] = [
    {"template_key": "seo-blog", "title": "SEO Blog Post Writer", "description": "Generate structured, search-aware blog drafts from approved topics and evidence.", "category": "Text", "industry": "Marketing", "difficulty": "Intermediate", "variables": ["topic", "target_keywords", "audience"], "prompt": "Write an SEO blog post about {{topic}} for {{audience}} using {{target_keywords}}. Do not invent claims.", "access_tier": "Plan 2+"},
    {"template_key": "social-visual", "title": "Social Media Visual Content", "description": "Prepare brand-aligned visual direction and production prompts for social campaigns.", "category": "Image", "industry": "Social Media", "difficulty": "Beginner", "variables": ["platform", "brand_colors", "campaign_theme"], "prompt": "Create a visual brief for {{platform}} using {{brand_colors}} and the campaign theme {{campaign_theme}}.", "access_tier": "Plan 2+"},
    {"template_key": "product-demo", "title": "Product Demo Video Generator", "description": "Create a concise demo-video script and shot plan from verified product information.", "category": "Video", "industry": "Technology", "difficulty": "Intermediate", "variables": ["product_name", "key_features", "video_length"], "prompt": "Build a {{video_length}} demo script for {{product_name}} covering {{key_features}} with accurate claims only.", "access_tier": "Plan 3+"},
    {"template_key": "sound-effects", "title": "Interface Sound Effects Brief", "description": "Define clean sound-effect requirements for app interactions and system notifications.", "category": "Voice", "industry": "Technology", "difficulty": "Advanced", "variables": ["interaction", "duration", "tone"], "prompt": "Prepare a sound-effect brief for {{interaction}}, duration {{duration}}, with a {{tone}} tone.", "access_tier": "Plan 4+"},
    {"template_key": "ivr-response", "title": "Customer Support Voice Response", "description": "Write natural voice-response scripts for IVR and governed support automation.", "category": "Voice", "industry": "Service", "difficulty": "Beginner", "variables": ["business_name", "request_type", "next_step"], "prompt": "Write a friendly IVR response for {{business_name}} about {{request_type}} and clearly state {{next_step}}.", "access_tier": "Plan 2+"},
    {"template_key": "press-release", "title": "Product Launch Press Release", "description": "Prepare a professional press-release draft with verified facts and review boundaries.", "category": "Text", "industry": "Marketing", "difficulty": "Advanced", "variables": ["product", "audience", "approved_facts"], "prompt": "Draft a press release for {{product}} aimed at {{audience}} using only {{approved_facts}}.", "access_tier": "Plan 3+"},
]


def ensure_prompt_template_catalog(db: Session, tenant: Tenant) -> None:
    for spec in BUILTIN_PROMPT_TEMPLATES:
        key = str(spec["template_key"])
        item = db.scalar(select(PromptTemplate).where(PromptTemplate.tenant_id == tenant.id, PromptTemplate.template_key == key))
        if item is None:
            db.add(PromptTemplate(tenant_id=tenant.id, is_builtin=True, is_active=True, prompt_metadata={"source": "ak-world-built-in"}, **spec))
    db.flush()
