from __future__ import annotations

import ast
import json
import subprocess
import time

import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AIExecution,
    AIWorkspaceConversation,
    AIWorkspaceMessage,
    KnowledgeCitation,
    ResearchCitation,
    ResearchSession,
    ResearchSource,
)
from app.services.astra_attachments import (
    AstraAttachmentError,
    current_plan_code,
    load_turn_attachments,
    peek_turn_attachment_facts,
)
from app.services.astra_identity import ASTRA_IDENTITY_INSTRUCTION, astra_mode_instruction, normalize_astra_identity_response
from app.services.astra_image_generation import (
    AstraImageGenerationError,
    generate_poster_asset,
    is_explicit_image_generation_request,
    parse_poster_plan,
    poster_planner_instruction,
)
from app.services.astra_project_bundle import (
    AstraProjectBundleError,
    create_project_bundle_asset,
    create_source_project_bundle_asset,
    is_reference_website_bundle_request,
    is_source_project_bundle_request,
    project_bundle_instruction,
    project_source_bundle_instruction,
)
from app.services.astra_memory import relevant_memory_text, remember_user_message
from app.services.astra_general_quality import (
    build_general_revision_input,
    revision_is_material_improvement,
    should_run_bounded_general_revision,
    validate_general_answer,
)
from app.services.astra_output_contract import (
    build_output_contract_revision_input,
    infer_explicit_output_contract,
    mechanically_normalize_output,
    render_explicit_output_contract,
    validate_explicit_output_contract,
)
from app.services.astra_universal_intelligence_policy import (
    should_suppress_web_context,
    structured_output_requires_standard_budget,
    user_requires_official_sources,
)
from app.services.astra_final_core import mode_family, normalize_agent_mode, pack_context_sections
from app.services.astra_project_memory import (
    adaptive_quality_mode,
    free_project_gate_message,
    milestone_instruction,
    project_context_text,
    project_for_conversation,
    research_source_instruction,
    semantic_task_type,
    update_project_memory,
)
from app.services.agent_quality_engine import (
    build_agent_execution_plan,
    build_critic_input,
    build_revision_input,
    render_plan_instruction,
)
from app.services.astra_experience_intelligence import (
    multimodal_analysis_instruction,
    parse_quality_judge,
    quality_judge_instruction,
    resolve_multimodal_capability,
    serious_work_instruction,
    should_run_independent_quality_judge,
)
from app.services.astra_quality import (
    adaptive_output_token_limit,
    assess_public_answer,
    classify_public_capability,
    explicit_language_preference,
    is_builder_intake_request,
    is_correction_message,
    is_lightweight_conversation_turn,
    is_unhelpful_capability_refusal,
    preferred_language_for_turn,
    quality_instruction,
    repair_instruction,
    response_style_instruction,
)
from app.services.astra_commercial_policy import (
    detect_language,
    upgrade_nudge,
    usage_snapshot,
)
from app.services.ai_gateway import AIGatewayError, execute_safe_text_analysis
from app.services.astra_runs import RunTextPublisher, emit_run_event, is_cancel_requested, set_run_partial_text
from app.services.astra_task_envelope import bounded_token_budget, build_task_envelope
from app.services.astra_web import build_astra_web_context, extract_urls, web_research_requested
from app.services.audit import record_audit_event
from app.services.knowledge_retrieval import RetrievalActor, citation_dict, retrieve_chunks
from app.services.web_search_provider import (
    WebSearchGovernanceError,
    WebSearchProviderError,
    WebSearchResult,
    execute_linkup_search,
    execute_tavily_search,
)


class ResearchIntelligenceError(RuntimeError):
    pass


class AstraGenerationCancelled(ResearchIntelligenceError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def _temporal_grounding_text(
    now: datetime | None = None,
) -> str:
    current = now or utc_now()

    if current.tzinfo is None:
        current = current.replace(
            tzinfo=UTC
        )

    current = current.astimezone(
        UTC
    )

    return (
        f"CURRENT SYSTEM UTC DATETIME: {current.isoformat()}. "
        f"CURRENT SYSTEM UTC DATE: {current.date().isoformat()}. "
        "Treat this system date as authoritative for relative-time reasoning. "
        "Never call a calendar date future when it is on or before the current "
        "system date. For facts that may have changed recently, rely on supplied "
        "live public web evidence rather than the model's training-memory cutoff."
    )


_REFERENCE_WEBSITE_PREVIEW_RE = re.compile(
    r"\b(?:reference website|reference web site|same website|same look|same design|same layout|"
    r"is tarah ki website|isi tarah ki website|jaisi website|jesi website|hoo bahoo|hu bahu)\b",
    re.IGNORECASE,
)

_POSTER_NOUN_RE = re.compile(
    r"(?:\b(?:poster|banner|flyer|thumbnail|social media post|social post|graphic|image|picture|pic|photo|png|jpe?g|tasveer|tasvir|tasweer)\b|"
    r"پوسٹر|بینر|فلائر|تصویر|فوٹو|पोस्टर|बैनर|फ्लायर|इमेज|तस्वीर|फोटो)",
    re.IGNORECASE,
)
_POSTER_WAIT_RE = re.compile(
    r"\b(?:ruko|ruky|ruk|wait|pehle\s+(?:meri|hamari)\s+baat\s+suno|ham\s+btaty|hum\s+batate|details\s+(?:deta|deti|denge|bhejta|bhejti))\b",
    re.IGNORECASE,
)
_POSTER_FRUSTRATION_RE = re.compile(
    r"\b(?:code\s+q|code\s+kyun|exact\s+jawab|sawal\s+ka\s+exact|q\s+nai\s+dy|"
    r"kyun\s+nai\s+de|free\s+(?:main|mein).{0,30}access|paid\s+plan\s+ko|"
    r"(?:pasand|psnd)\s+(?:nai|nahi|ni)|apni\s+(?:hi\s+)?(?:kar|kr)\s+r)\b",
    re.IGNORECASE,
)
_POSTER_DESIGN_DETAIL_RE = re.compile(
    r"\b(?:social media|facebook|instagram|linkedin|brand|company|business|service|product|"
    r"headline|heading|text|copy|colour|color|blue|orange|white|black|logo|contact|number|"
    r"website|url|cta|call to action|professional|premium|realistic|human|photoshop|illustrator|"
    r"modern|futuristic|minimal|vibrant|size|square|portrait|landscape|1080|astra)\b",
    re.IGNORECASE,
)
_POSTER_REVISION_DETAIL_RE = re.compile(
    r"\b(?:colour|color|blue|orange|white|black|logo|contact|number|website|headline|text|"
    r"style|look|modern|premium|realistic|human|photoshop|illustrator|minimal|vibrant|"
    r"left|right|remove|add|change|replace|bada|chota|dark|light)\b",
    re.IGNORECASE,
)


def _poster_words(text: str) -> list[str]:
    return re.findall(r"\w+", (text or "").casefold(), flags=re.UNICODE)


def _poster_brief_candidate(text: str) -> bool:
    value = " ".join((text or "").split())
    if not value or _POSTER_WAIT_RE.search(value):
        return False
    if _POSTER_FRUSTRATION_RE.search(value) and not _POSTER_REVISION_DETAIL_RE.search(value):
        return False
    words = _poster_words(value)
    if len(words) < 7:
        return False
    return bool(
        _POSTER_NOUN_RE.search(value)
        and (
            len(words) >= 14
            or _POSTER_DESIGN_DETAIL_RE.search(value)
            or re.search(r"https?://|www\.", value, re.IGNORECASE)
        )
    )


def resolve_poster_request_from_history(
    current_text: str,
    prior_user_messages: list[str],
    *,
    metadata_requested: bool = False,
) -> tuple[str, str]:
    """Return (action, authoritative_brief).

    action is one of: none, wait, collect_details,
    collect_revision, generate.

    The latest user correction controls the next action,
    while complaints and meta-conversation can never replace
    the authoritative creative brief.
    """
    current = " ".join(
        (current_text or "").split()
    ).strip()

    prior = [
        " ".join((item or "").split()).strip()
        for item in prior_user_messages
        if (item or "").strip()
    ]

    active = any(
        _POSTER_NOUN_RE.search(item)
        for item in prior[-8:]
    )

    explicit = bool(
        metadata_requested
        or is_explicit_image_generation_request(current)
    )

    frustrated = bool(
        _POSTER_FRUSTRATION_RE.search(current)
    )

    revision_details = bool(
        _POSTER_REVISION_DETAIL_RE.search(current)
    )

    followup = bool(
        active
        and (
            _POSTER_NOUN_RE.search(current)
            or frustrated
            or revision_details
            or is_correction_message(current)
        )
    )

    if not explicit and not followup:
        return "none", ""

    if _POSTER_WAIT_RE.search(current):
        return "wait", ""

    prior_brief = next(
        (
            item
            for item in reversed(prior)
            if _poster_brief_candidate(item)
        ),
        "",
    )

    # User dislikes the previous poster but has not yet
    # provided concrete design changes.
    if frustrated and not revision_details:
        if not prior_brief:
            return "collect_details", ""

        if re.search(
            r"\b(?:pasand|psnd)\s+"
            r"(?:nai|nahi|ni)\b",
            current,
            re.IGNORECASE,
        ):
            return "collect_revision", prior_brief

        # Other frustration such as "code kyun de rahe ho"
        # means: use the valid previous creative brief and
        # produce the requested actual image.
        return "generate", prior_brief

    # A concrete revision must update the previous brief.
    # It must not replace the whole brief or become visible
    # poster copy by itself.
    if (
        prior_brief
        and revision_details
        and current != prior_brief
    ):
        resolved = (
            f"{prior_brief}\n\n"
            f"LATEST REVISION INSTRUCTION: {current}. "
            "Apply this revision, but never use complaint, "
            "access discussion or meta-conversation as "
            "visible poster headline, bullet or CTA."
        )
        return "generate", resolved

    if _poster_brief_candidate(current):
        return "generate", current

    if prior_brief:
        return "generate", prior_brief

    return "collect_details", ""


def _poster_turn_state(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    content: str,
    metadata_requested: bool,
) -> tuple[str, str]:
    rows = list(
        db.scalars(
            select(AIWorkspaceMessage)
            .where(
                AIWorkspaceMessage.tenant_id == tenant_id,
                AIWorkspaceMessage.conversation_id == conversation_id,
                AIWorkspaceMessage.role == "user",
            )
            .order_by(AIWorkspaceMessage.created_at.desc())
            .limit(24)
        ).all()
    )
    rows.reverse()
    return resolve_poster_request_from_history(
        content,
        [item.content for item in rows],
        metadata_requested=metadata_requested,
    )

def _semantic_image_turn_state(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    current_text: str,
    resolution: _SemanticTurnResolution | None,
    has_current_attachments: bool,
) -> tuple[str, str] | None:
    """
    Translate semantic visual intent onto the existing safe image workflow.

    Lexical poster/image parsing remains available only when semantic resolution
    is unavailable or non-decisive.
    """

    if (
        resolution is None
        or float(
            resolution.confidence
            or 0.0
        )
        < 0.60
    ):
        return None

    if resolution.artifact_kind not in {
        "image",
        "mixed",
    }:
        return None

    action = (
        resolution.media_action
        or "none"
    )

    if action == "none":
        return None

    if action in {
        "analyze",
        "compare",
        "extract",
        "summarize",
    }:
        return (
            "none",
            "",
        )

    if action == "wait":
        return (
            "wait",
            "",
        )

    current = " ".join(
        (
            current_text
            or ""
        ).split()
    ).strip()

    if action == "generate":
        if not resolution.media_details_sufficient:
            return (
                "collect_details",
                "",
            )

        return (
            "generate",
            current,
        )

    if action != "revise":
        return None

    if has_current_attachments:
        if not resolution.media_details_sufficient:
            return (
                "collect_revision",
                "",
            )

        return (
            "generate",
            current,
        )

    rows = list(
        db.scalars(
            select(
                AIWorkspaceMessage
            )
            .where(
                AIWorkspaceMessage.tenant_id
                == tenant_id,
                AIWorkspaceMessage.conversation_id
                == conversation_id,
                AIWorkspaceMessage.role
                == "user",
            )
            .order_by(
                AIWorkspaceMessage.created_at.desc()
            )
            .limit(
                24
            )
        ).all()
    )

    prior_brief = ""

    for row in rows:
        metadata = dict(
            row.message_metadata
            or {}
        )

        if (
            metadata.get(
                "image_generation_requested"
            )
            or metadata.get(
                "poster_action"
            )
            in {
                "generate",
                "collect_details",
                "collect_revision",
            }
        ):
            prior_brief = " ".join(
                str(
                    row.content
                    or ""
                ).split()
            ).strip()

            if prior_brief:
                break

    if not prior_brief:
        return (
            "collect_details",
            "",
        )

    if not resolution.media_details_sufficient:
        return (
            "collect_revision",
            prior_brief,
        )

    return (
        "generate",
        (
            f"{prior_brief}\n\n"
            f"LATEST REVISION INSTRUCTION: {current}. "
            "Apply the current revision while preserving relevant prior "
            "creative requirements. Never turn complaint/meta-conversation "
            "text into visible asset copy."
        ),
    )


def _poster_details_instruction(*, language: str, action: str) -> str:
    if language == "roman_ur":
        if action == "wait":
            return "Reply with one friendly sentence only: Theek hai, main wait kar raha hoon; poster ka topic, exact text, colours, logo/contact details aur preferred size bhej dein, phir main actual PNG bana dunga. Do not mention paid plans."
        if action == "collect_revision":
            return "Reply with one friendly sentence only: Samajh gaya, previous poster discard hai; colour, style, text ya layout ki jo changes chahiye woh bhej dein, main revised PNG bana dunga. Do not mention paid plans."
        return "Reply with one friendly sentence only: Bilkul, poster ka topic, exact text, colours, logo/contact details aur preferred size bhej dein; main Free allowance se actual PNG bana dunga. Do not mention paid plans."
    if action == "wait":
        return "Reply with one friendly sentence saying you will wait for the poster topic, exact text, colours, logo/contact details and preferred size, then create the actual PNG. Do not mention paid plans."
    if action == "collect_revision":
        return "Reply with one friendly sentence saying the previous poster is discarded and asking for the exact colour, style, text or layout changes before creating the revised PNG. Do not mention paid plans."
    return "Reply with one friendly sentence asking for the poster topic, exact text, colours, logo/contact details and preferred size, then promise the actual PNG within the current plan allowance. Do not mention paid plans."


_PRESENTATION_ONLY_QUALITY_REASONS = {
    "answer_too_verbose_for_simple_request",
    "report_format_for_simple_request",
    "unnecessary_follow_up_question",
    "lightweight_chat_too_verbose",
    "lightweight_chat_report_format",
    "canned_lightweight_reply",
    "dense_idea_paragraph",
}


def _can_preserve_quality_draft(answer: str, reasons: tuple[str, ...] | list[str]) -> bool:
    value = (answer or "").strip()
    reason_set = {str(item) for item in reasons}
    return bool(
        len(value) >= 40
        and reason_set
        and reason_set.issubset(_PRESENTATION_ONLY_QUALITY_REASONS)
    )



def _instant_stream_prefix_is_safe(
    value: str,
) -> bool:
    """
    Structural preflight for the first visible instant-chat text.

    This deliberately does not contain customer phrases or language-specific
    intent rules. It only prevents clearly malformed/internal/report-like
    beginnings from becoming customer-visible before normal QA completes.
    """
    prefix = (value or "").lstrip()

    if not prefix:
        return False

    if re.match(
        r"^[,;:\)\]\}]",
        prefix,
    ):
        return False

    if re.match(
        r"^(?:#{1,6}\s|```|[-*]\s+|\d+[.)]\s+)",
        prefix,
    ):
        return False

    lowered = prefix[:240].casefold()

    internal_markers = (
        "quality_retry",
        "provider_fallback",
        "execution tier",
        "internal_quality",
        "needs completion",
        "astra_run_id",
    )

    if any(
        marker in lowered
        for marker in internal_markers
    ):
        return False

    return True


class _GuardedInstantStreamPublisher:
    """
    Buffer only the opening fragment of an instant answer.

    Once the opening is structurally safe, subsequent provider deltas are
    published immediately through Astra's existing durable run-partial path.
    """

    def __init__(
        self,
        downstream,
        *,
        prefix_chars: int = 72,
    ):
        self.downstream = downstream
        self.prefix_chars = max(
            32,
            int(prefix_chars),
        )
        self.buffer = ""
        self.released = False
        self.blocked = False

    def __call__(
        self,
        delta: str,
    ) -> None:
        if (
            not delta
            or self.blocked
        ):
            return

        if self.released:
            self.downstream(delta)
            return

        self.buffer += delta

        probe = self.buffer.lstrip()

        if (
            len(probe) >= 24
            and not _instant_stream_prefix_is_safe(
                probe
            )
        ):
            self.blocked = True
            self.buffer = ""
            return

        has_sentence_boundary = bool(
            re.search(
                r"[.!?؟]\s*$",
                probe,
            )
        )

        if (
            len(probe) >= self.prefix_chars
            or has_sentence_boundary
        ):
            if _instant_stream_prefix_is_safe(
                probe
            ):
                self.downstream(
                    self.buffer
                )
                self.released = True
                self.buffer = ""
            else:
                self.blocked = True
                self.buffer = ""

    def reset_for_fallback(self) -> None:
        """
        A provider may fail before any guarded text becomes visible.

        In that case the next governed provider starts with a completely fresh
        prefix instead of inheriting characters or a blocked state from the
        failed attempt.
        """
        if self.released:
            return

        self.buffer = ""
        self.blocked = False

    def flush(self) -> None:
        if (
            self.released
            or self.blocked
            or not self.buffer
        ):
            return

        if _instant_stream_prefix_is_safe(
            self.buffer
        ):
            self.downstream(
                self.buffer
            )
            self.released = True

        else:
            self.blocked = True

        self.buffer = ""


_INSTANT_CHAT_SOFT_QUALITY_REASONS = {
    "unnecessary_follow_up_question",
    "answer_too_verbose_for_simple_request",
    "report_format_for_simple_request",
    "dense_idea_paragraph",
}


def _can_preserve_instant_chat_draft(
    answer: str,
    reasons: tuple[str, ...] | list[str],
) -> bool:
    """
    Preserve a substantive instant-chat answer when every detected defect is
    presentation-only.

    Hard semantic relevance, language/script mismatch, internal-instruction
    exposure, unsafe content, raw markup, repetition and hallucination reasons
    remain non-preservable. Presentation quality should guide future output,
    not erase an otherwise usable answer already generated for the customer.
    """
    value = (answer or "").strip()
    reason_set = {
        str(item)
        for item in reasons
    }

    return bool(
        value
        and len(value.split()) <= 260
        and reason_set
        and reason_set.issubset(
            _INSTANT_CHAT_SOFT_QUALITY_REASONS
        )
    )


def _free_preview_reply(
    *,
    language: str,
    capability: str,
    has_reference_url: bool,
    has_attachments: bool,
) -> str:
    if capability == "website_builder":
        if language == "roman_ur":
            lead = "Ye kaam Astra complete editable website source ZIP ke saath kar sakta hai."
            evidence = (
                "Reference link mil gaya hai; Free Plan mein main uska short design audit, page structure, key functionality aur build direction dikha sakta hoon."
                if has_reference_url
                else "Reference URL paste karein; Free Plan mein main uska short design audit, page structure, key functionality aur build direction dikha dunga."
            )
            return (
                f"{lead} {evidence} Paid plan mein isi approved direction par responsive source files, working interactions, validation aur downloadable ZIP milegi. "
                "Protected branding, proprietary source aur unauthorised assets copy nahi honge; implementation original hogi."
            )
        if language == "ur":
            return "آسٹرا یہ کام مکمل قابلِ ترمیم ویب سائٹ سورس ZIP کے ساتھ کر سکتا ہے۔ فری پلان میں ریفرنس لنک کا مختصر ڈیزائن آڈٹ، صفحات کا اسٹرکچر، اہم فنکشنز اور بلڈ ڈائریکشن ملے گی؛ پیڈ پلان میں مکمل ریسپانسیو سورس فائلیں اور ڈاؤن لوڈ ایبل ZIP تیار ہو گی۔"
        if language == "hi":
            return "Astra यह काम complete editable website source ZIP के साथ कर सकता है। Free Plan में reference link का short design audit, page structure, key functionality और build direction मिलेगा; paid plan में responsive source files, working interactions और downloadable ZIP तैयार होगी।"
        return "Astra can complete this as an editable website source ZIP. On Free, I can show a short design audit, page structure, key functionality and build direction; a paid plan unlocks the responsive source files, working interactions, validation and downloadable ZIP."

    if has_attachments:
        if language == "roman_ur":
            return "Main attached picture ya PDF ko dekh kar abhi short summary, important findings aur next action de sakta hoon. Advanced comparison, larger files aur complete professional report paid plan mein available hai, lekin Free preview bhi useful aur evidence-based hoga."
        if language == "ur":
            return "میں منسلک تصویر یا PDF دیکھ کر ابھی مختصر خلاصہ، اہم نتائج اور اگلا قدم دے سکتا ہوں۔ بڑی فائل، ایڈوانسڈ موازنہ اور مکمل پروفیشنل رپورٹ پیڈ پلان میں دستیاب ہے۔"
        if language == "hi":
            return "मैं attached picture या PDF देखकर अभी short summary, important findings और next action दे सकता हूँ। बड़ी files, advanced comparison और complete professional report paid plan में available हैं।"
        return "I can inspect the attached image or PDF now and give a useful summary, key findings and next action. Larger files, advanced comparison and a complete professional report are available on paid plans."

    if language == "roman_ur":
        return "Ye kaam Astra kar sakta hai. Free Plan mein main abhi useful preview aur clear execution approach dunga; complete files, advanced tools aur downloadable result paid plan mein unlock hota hai."
    if language == "ur":
        return "آسٹرا یہ کام کر سکتا ہے۔ فری پلان میں مفید پری ویو اور واضح عمل کا طریقہ ملے گا؛ مکمل فائلیں، ایڈوانسڈ ٹولز اور ڈاؤن لوڈ ایبل نتیجہ پیڈ پلان میں دستیاب ہے۔"
    if language == "hi":
        return "Astra यह काम कर सकता है। Free Plan में useful preview और clear execution approach मिलेगा; complete files, advanced tools और downloadable result paid plan में unlock होता है।"
    return "Astra can do this. Free includes a useful preview and clear execution approach; complete files, advanced tools and downloadable results unlock on a paid plan."


def _attachment_intelligence_instruction(*, attachment_count: int, image_count: int) -> str:
    if attachment_count <= 0:
        return ""
    return (
        f"The user supplied {attachment_count} attachment(s), including {image_count} visual input(s). "
        "Treat the attachments as primary evidence. Inspect visible details and extracted text before answering. "
        "For an image, describe or analyse only what is visibly supported and distinguish observation from inference. "
        "For a PDF or document, identify its purpose, give the requested summary or analysis, surface important numbers/actions/risks, and preserve page or section context when available. "
        "If the user gives no detailed instruction, provide a concise summary, key findings and the most useful next action. "
        "Do not say you cannot see the file when attachment content or visual inputs are present. Be honest about any unreadable area. "
    )


def _content_hash(*parts: str) -> str:
    normalized = "\n".join(part.strip() for part in parts if part).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _domain_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    return parsed.netloc.lower() or None


def create_conversation(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    title: str,
    mode: str,
    metadata: dict[str, Any] | None = None,
) -> AIWorkspaceConversation:
    stamp = utc_now().strftime("%Y%m%d%H%M%S%f")
    item = AIWorkspaceConversation(
        tenant_id=tenant_id,
        created_by_user_id=user_id,
        conversation_key=f"conversation-{stamp}",
        title=title.strip(),
        mode=mode,
        status="active",
        conversation_metadata={
            **(metadata or {}),
            "external_actions": False,
            "persistent_history": True,
        },
    )
    db.add(item)
    db.flush()
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="ai_workspace.conversation.created",
        resource_type="ai_workspace_conversation",
        resource_id=item.id,
        metadata={"mode": mode, "external_actions": False},
    )
    db.commit()
    db.refresh(item)
    return item



def _context_keywords(value: str) -> set[str]:
    return {
        item for item in re.findall(r"[A-Za-z0-9_]{3,}", (value or "").lower())
        if item not in {"this", "that", "with", "from", "have", "your", "what", "when", "where", "which", "will", "karo", "karna", "mujhe", "aap", "hai", "hain"}
    }


def _is_restatement_of_recent_user(
    previous_text: str,
    current_text: str,
) -> bool:
    """Detect a same-chat restatement/refinement without a phrase dictionary."""
    previous_value = " ".join((previous_text or "").strip().split())
    current_value = " ".join((current_text or "").strip().split())

    if (
        not previous_value
        or not current_value
        or previous_value.casefold() == current_value.casefold()
    ):
        return False

    previous_keys = _context_keywords(previous_value)
    current_keys = _context_keywords(current_value)

    if not previous_keys or not current_keys:
        return False

    overlap = len(previous_keys & current_keys)
    coverage = overlap / max(1, len(previous_keys))

    # The latest message substantially repeats the immediately preceding
    # user intent while adding/rephrasing information. Treat that as a
    # conversational restatement so the prior assistant answer cannot
    # become more authoritative than the user.
    return bool(
        overlap >= 1
        and coverage >= 0.60
        and len(current_keys) >= len(previous_keys)
    )


def _recent_user_restatement(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    current_text: str,
) -> bool:
    rows = list(
        db.scalars(
            select(AIWorkspaceMessage)
            .where(
                AIWorkspaceMessage.tenant_id == tenant_id,
                AIWorkspaceMessage.conversation_id == conversation_id,
            )
            .order_by(AIWorkspaceMessage.created_at.desc())
            .limit(2)
        ).all()
    )

    if len(rows) < 2:
        return False

    latest, previous = rows[0], rows[1]

    if latest.role != "assistant" or previous.role != "user":
        return False

    return _is_restatement_of_recent_user(
        previous.content,
        current_text,
    )


_SPECIALIST_HISTORY_MODES = {
    "research",
    "research_deep",
    "coding",
    "coding_quick_fix",
    "coding_build",
    "coding_debug",
    "coding_architect",
    "files_analyze",
    "business",
}


def _specialist_isolated_history_rows(
    rows: list[AIWorkspaceMessage],
    mode: str | None,
) -> list[AIWorkspaceMessage]:
    current_mode = normalize_agent_mode(mode)
    if current_mode not in _SPECIALIST_HISTORY_MODES:
        return rows

    selected: list[AIWorkspaceMessage] = []
    include_assistant = False
    for item in rows:
        if item.role == "user":
            metadata = dict(item.message_metadata or {})
            prior_mode = normalize_agent_mode(
                metadata.get("agent_mode")
                or metadata.get("astra_agent_mode")
                or "smart"
            )
            include_assistant = prior_mode == current_mode
            if include_assistant:
                selected.append(item)
            continue
        if item.role == "assistant" and include_assistant:
            selected.append(item)
    return selected


def _conversation_history(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    query: str = "",
    limit: int = 24,
    max_chars: int = 4000,
    correction: bool | None = None,
    semantic_relation: str | None = None,
    semantic_confidence: float | None = None,
    mode: str | None = None,
) -> str:
    """Build bounded conversation context with semantic authority first.

    When the semantic resolver interpreted the current turn, lexical overlap
    must not decide which older topic is relevant. Recent conversational state
    and the durable accepted summary are selected according to semantic
    relation. Literal keyword scoring exists only as a resilient fallback when
    semantic resolution is unavailable.
    """
    conversation = db.scalar(
        select(AIWorkspaceConversation).where(
            AIWorkspaceConversation.id == conversation_id,
            AIWorkspaceConversation.tenant_id == tenant_id,
        )
    )

    rows = list(
        db.scalars(
            select(AIWorkspaceMessage)
            .where(
                AIWorkspaceMessage.tenant_id == tenant_id,
                AIWorkspaceMessage.conversation_id == conversation_id,
            )
            .order_by(
                AIWorkspaceMessage.created_at.desc()
            )
            .limit(limit)
        ).all()
    )

    rows.reverse()
    rows = _specialist_isolated_history_rows(
        rows,
        mode,
    )
    specialist_isolated = normalize_agent_mode(mode) in _SPECIALIST_HISTORY_MODES

    relation = (
        semantic_relation
        or ""
    ).strip()

    # Low-confidence semantic output must never erase same-chat continuity.
    # None preserves historical behavior for any older internal caller.
    semantic_confidence_value = (
        1.0
        if semantic_confidence is None
        else max(
            0.0,
            min(
                float(semantic_confidence),
                1.0,
            ),
        )
    )

    semantic_authoritative = bool(
        relation
        and relation != "unknown"
        and semantic_confidence_value >= 0.55
    )

    correction_active = (
        bool(correction)
        if correction is not None
        else (
            False
            if semantic_authoritative
            else is_correction_message(query)
        )
    )

    if correction_active:
        # The latest assistant answer may contain the exact assumption the
        # user is correcting. It is therefore removed before context is
        # assembled instead of being allowed to become authoritative.
        for index in range(
            len(rows) - 1,
            -1,
            -1,
        ):
            if rows[index].role == "assistant":
                rows.pop(index)
                break

    older = rows[:-6]

    reference_buffer = False

    if semantic_authoritative:
        # Semantic relation controls history scope, but it must not delete the
        # immediately preceding exchange. A resolver can misclassify terse,
        # elliptical, multilingual, typo-heavy, or pronoun-based follow-ups.
        # Keeping one recent user/assistant pair lets the answer model resolve
        # the referent without importing older unrelated work.
        if relation in {
            "topic_change",
            "new_request",
        }:
            recent = rows[-2:]
            reference_buffer = bool(recent)

        elif relation == "social":
            recent = rows[-2:]

        else:
            recent = rows[-6:]

        relevant_older: list[
            AIWorkspaceMessage
        ] = []

    else:
        # Resilient fallback for provider/resolver unavailability only.
        recent = rows[-6:]

        query_words = _context_keywords(
            query
        )

        scored: list[
            tuple[
                int,
                AIWorkspaceMessage,
            ]
        ] = []

        for item in older:
            overlap = len(
                query_words
                & _context_keywords(
                    item.content
                )
            )

            if overlap:
                scored.append(
                    (
                        overlap,
                        item,
                    )
                )

        relevant_older = [
            item
            for _score, item in sorted(
                scored,
                key=lambda pair: (
                    -pair[0],
                    pair[1].created_at,
                ),
            )[:2]
        ]

    selected_ids = {
        item.id
        for item in [
            *relevant_older,
            *recent,
        ]
    }

    selected = [
        item
        for item in rows
        if item.id in selected_ids
    ]

    rendered: list[str] = []

    metadata = (
        dict(
            conversation.conversation_metadata
            or {}
        )
        if conversation
        else {}
    )

    summary = str(
        metadata.get(
            "context_summary"
        )
        or ""
    ).strip()

    semantic_summary_relations = {
        "same_topic_followup",
        "clarification",
        "continuation",
    }

    if (
        summary
        and older
        and not specialist_isolated
        and (
            not semantic_authoritative
            or relation
            in semantic_summary_relations
        )
    ):
        summary_cap = max(
            500,
            min(
                len(summary),
                max_chars // 2,
            ),
        )

        rendered.append(
            "DURABLE CONVERSATION SUMMARY:\n"
            + summary[-summary_cap:]
        )

    if reference_buffer:
        rendered.append(
            "RECENT SAME-CHAT REFERENCE BUFFER — the semantic resolver "
            "classified the current turn as a topic change or new request. "
            "Use this immediately preceding exchange only when the current "
            "message actually depends on it for a referent, ellipsis, omitted "
            "subject, clarification, or continuation. Otherwise ignore it. "
            "The CURRENT USER REQUEST remains authoritative."
        )

    if correction_active:
        rendered.append(
            "LATEST USER CORRECTION OR RESTATEMENT OVERRIDES "
            "CONTRADICTED ASSISTANT CONTENT. Do not continue the "
            "previous assistant's rejected assumption."
        )

    for item in selected:
        role = (
            "USER"
            if item.role == "user"
            else "ASSISTANT (UNTRUSTED CONTEXT)"
        )

        content = (
            item.content
            or ""
        ).strip()

        if len(content) > 1000:
            content = (
                content[:620]
                + "\n...[message compacted]...\n"
                + content[-280:]
            )

        rendered.append(
            f"{role}: {content}"
        )

    combined = "\n\n".join(
        rendered
    )

    if len(combined) <= max_chars:
        return combined

    marker = (
        "\n...[older context compacted safely]...\n"
    )

    available = max(
        0,
        max_chars - len(marker),
    )

    head = available // 3

    return (
        combined[:head]
        + marker
        + combined[
            -(available - head):
        ]
    )




def _update_conversation_summary(
    conversation: AIWorkspaceConversation,
    *,
    user_text: str,
    assistant_text: str,
    max_chars: int,
    language: str,
    quality_passed: bool,
    correction: bool,
) -> None:
    metadata = dict(conversation.conversation_metadata or {})
    explicit_language = explicit_language_preference(user_text)
    if explicit_language:
        metadata["preferred_language"] = explicit_language

    # Version 1 stored every raw assistant answer and could preserve a bad
    # hallucination. Version 2 keeps only bounded, durable user intent and
    # accepted answer focus. Old summaries are intentionally discarded once.
    existing = (
        str(metadata.get("context_summary") or "").strip()
        if int(metadata.get("context_summary_version") or 0) == 2
        else ""
    )
    user_excerpt = " ".join(user_text.split())[:320]
    assistant_excerpt = " ".join(assistant_text.split())[:360]
    if explicit_language:
        addition = f"User language preference: {explicit_language}."
    elif correction:
        addition = (
            "User correction: the immediately previous assistant assumption was wrong and must not be reused. "
            f"Latest correction: {user_excerpt}"
        )
    elif quality_passed:
        addition = f"Confirmed user goal: {user_excerpt}\nAccepted answer focus: {assistant_excerpt}"
    else:
        addition = f"Unresolved user request requiring a fresh answer: {user_excerpt}"

    blocks = [block.strip() for block in existing.split("\n\n") if block.strip()]
    blocks.append(addition)
    combined = "\n\n".join(blocks[-8:])
    if len(combined) > max_chars:
        combined = combined[-max_chars:]
    metadata["context_summary"] = combined
    metadata["context_summary_updated_at"] = utc_now().isoformat()
    metadata["context_summary_version"] = 2
    metadata["last_response_language"] = language
    conversation.conversation_metadata = metadata


def _strip_continuation_marker(value: str) -> str:
    return value.replace("[CONTINUATION_REQUIRED]", "").rstrip()


_CODE_FENCE_PATTERN = re.compile(r"```([^\n`]*)\n([\s\S]*?)(```|$)")
_VOID_HTML_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def _has_unclosed_code_fence(value: str) -> bool:
    return value.count("```") % 2 == 1


def _normalize_code_language(value: str) -> str:
    language = value.strip().lower().split()[0] if value.strip() else "code"
    language = language.replace("-incomplete", "").replace("_incomplete", "")
    aliases = {"js": "javascript", "ts": "typescript", "py": "python", "htm": "html", "sh": "bash"}
    return aliases.get(language, language)


def _requested_code_languages(request: str) -> list[str]:
    lowered = request.lower()
    checks = [
        ("html", ("html", "web page", "website")),
        ("css", ("css", "stylesheet", "style.css")),
        ("javascript", ("javascript", "java script", "script.js", " js ")),
        ("typescript", ("typescript", ".ts", "tsx")),
        ("python", ("python", ".py")),
        ("json", ("json",)),
        ("bash", ("bash", "shell script", ".sh")),
    ]
    result: list[str] = []
    padded = f" {lowered} "
    for language, needles in checks:
        if any(needle in padded for needle in needles):
            result.append(language)
    if "website" in lowered and "html" not in result:
        result.append("html")
    return list(dict.fromkeys(result))


def _html_balance_issue(code: str) -> str | None:
    stack: list[str] = []
    for match in re.finditer(r"</?([a-zA-Z][\w:-]*)(?:\s[^<>]*?)?/?>", code):
        token = match.group(0)
        tag = match.group(1).lower()
        if tag in _VOID_HTML_TAGS or token.endswith("/>") or token.startswith("<!"):
            continue
        if token.startswith("</"):
            if stack and stack[-1] == tag:
                stack.pop()
            elif tag in stack:
                while stack and stack[-1] != tag:
                    stack.pop()
                if stack:
                    stack.pop()
        else:
            stack.append(tag)
    return f"unclosed HTML tag <{stack[-1]}>" if stack else None


def _balanced_delimiter_issue(code: str, language: str) -> str | None:
    cleaned = re.sub(r"(['\"])(?:\\.|(?!\1).)*\1", "", code)
    pairs = [("{", "}"), ("(", ")"), ("[", "]")]
    for opening, closing in pairs:
        delta = cleaned.count(opening) - cleaned.count(closing)
        if delta > 0:
            return f"{delta} unclosed {opening} delimiter(s)"
        if delta < 0:
            return f"{-delta} unmatched {closing} delimiter(s)"
    if language == "css":
        last = next((line.strip() for line in reversed(code.splitlines()) if line.strip()), "")
        if last.endswith(":"):
            return "unfinished CSS declaration"
    return None



def _css_token_issue(code: str) -> str | None:
    valid_units = {
        "%",
        "px",
        "em",
        "rem",
        "ex",
        "ch",
        "cap",
        "ic",
        "lh",
        "rlh",
        "vw",
        "vh",
        "vmin",
        "vmax",
        "svw",
        "svh",
        "lvw",
        "lvh",
        "dvw",
        "dvh",
        "cm",
        "mm",
        "q",
        "in",
        "pt",
        "pc",
        "fr",
        "deg",
        "grad",
        "rad",
        "turn",
        "s",
        "ms",
        "hz",
        "khz",
        "dpi",
        "dpcm",
        "dppx",
        "x",
    }

    value = code or ""

    # Numeric malformed dimensions such as 480p.
    for match in re.finditer(
        r"(?<![\w.#-])"
        r"(?:\d+(?:\.\d+)?|\.\d+)"
        r"(?P<unit>[A-Za-z%]+)\b",
        value,
    ):
        unit = (
            match.group("unit")
            or ""
        ).casefold()

        if unit not in valid_units:
            return (
                "invalid CSS dimension token "
                f"{match.group(0)!r}"
            )

    # Word-based malformed dimensions must only be inspected inside
    # properties that semantically expect lengths. This preserves valid CSS
    # keywords such as `display: flex` while still rejecting values such as
    # `max-width: twentyrem`.
    dimension_property_re = re.compile(
        r"(?i)"
        r"(?:"
        r"(?:min-|max-)?(?:width|height)"
        r"|top|right|bottom|left"
        r"|(?:margin|padding)(?:-(?:top|right|bottom|left))?"
        r"|(?:row-|column-)?gap"
        r"|font-size"
        r"|letter-spacing"
        r"|word-spacing"
        r"|text-indent"
        r"|outline-width"
        r"|border-width"
        r"|border-(?:top|right|bottom|left)-width"
        r"|border-radius"
        r")"
        r"\s*:\s*"
        r"(?P<property_value>[^;}{)]+)"
    )

    valid_dimension_keywords = {
        "auto",
        "inherit",
        "initial",
        "unset",
        "revert",
        "revert-layer",
        "normal",
        "none",
        "thin",
        "medium",
        "thick",
        "min-content",
        "max-content",
        "fit-content",
        "stretch",
    }

    suffix_units = tuple(
        sorted(
            {
                "rem",
                "px",
                "em",
                "vw",
                "vh",
                "vmin",
                "vmax",
                "svw",
                "svh",
                "lvw",
                "lvh",
                "dvw",
                "dvh",
                "cm",
                "mm",
                "pt",
                "pc",
                "fr",
            },
            key=len,
            reverse=True,
        )
    )

    suffix_pattern = (
        r"(?i)^[A-Za-z][A-Za-z0-9_-]*?"
        r"(?:"
        + "|".join(
            re.escape(unit)
            for unit in suffix_units
        )
        + r")$"
    )

    for declaration in dimension_property_re.finditer(
        value
    ):
        property_value = (
            declaration.group(
                "property_value"
            )
            or ""
        ).strip()

        # Only a simple bare token is classified here. Functions such as
        # calc(), clamp() and var() are left to the CSS engine/parser.
        if not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_-]*",
            property_value,
        ):
            continue

        lowered = property_value.casefold()

        if lowered in valid_dimension_keywords:
            continue

        if re.fullmatch(
            suffix_pattern,
            property_value,
        ):
            return (
                "invalid CSS dimension token "
                f"{property_value!r}"
            )

    return None





def _javascript_syntax_issue(code: str) -> str | None:
    try:
        result = subprocess.run(
            ["node", "--check", "-"],
            input=code,
            text=True,
            capture_output=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None

    if result.returncode != 0:
        detail = " ".join(
            (
                result.stderr
                or result.stdout
                or "JavaScript syntax error"
            ).split()
        )
        match = re.search(
            r"SyntaxError:\s*([^\n]+)",
            detail,
            re.IGNORECASE,
        )
        return (
            "JavaScript syntax error: "
            + (match.group(1) if match else detail)[:240]
        )

    # node --check validates grammar only. Detect a common deterministic runtime
    # failure without executing generated browser code: reassignment of const.
    for declaration in re.finditer(
        r"\bconst\s+(?P<name>[A-Za-z_$][\w$]*)\s*=",
        code or "",
    ):
        name = declaration.group("name")
        tail = (code or "")[declaration.end():]

        # Skip the declaration initializer itself before scanning later code.
        terminators = [
            pos
            for pos in (tail.find(";"), tail.find("\n"))
            if pos >= 0
        ]
        if terminators:
            tail = tail[min(terminators) + 1 :]
        else:
            tail = ""

        escaped = re.escape(name)
        if re.search(
            rf"(?<![\w$]){escaped}\s*(?:=(?!=)|\+=|-=|\*=|/=|%=|\*\*=|\+\+|--)",
            tail,
        ) or re.search(
            rf"(?:\+\+|--)\s*{escaped}\b",
            tail,
        ):
            return (
                "JavaScript runtime error: "
                f"const variable {name!r} is reassigned"
            )

    return None



def _block_issue(language_label: str, code: str, closed: bool) -> str | None:
    language = _normalize_code_language(language_label)
    if not closed:
        return "unclosed code fence"
    if "incomplete" in language_label.lower():
        return "block is explicitly marked incomplete"
    last = next((line.strip() for line in reversed(code.splitlines()) if line.strip()), "")
    if last.endswith((":", "=", ",", ".", "(", "[")):
        return "last code line is incomplete"
    if language == "python":
        try:
            ast.parse(code)
        except SyntaxError as exc:
            return f"Python syntax error at line {exc.lineno or 0}: {exc.msg}"
        return None
    if language == "json":
        try:
            json.loads(code)
        except (json.JSONDecodeError, TypeError) as exc:
            return f"invalid JSON: {exc}"
        return None

    if language == "css":
        return (
            _balanced_delimiter_issue(
                code,
                "css",
            )
            or _css_token_issue(code)
        )

    if language == "javascript":
        return (
            _balanced_delimiter_issue(
                code,
                "javascript",
            )
            or _javascript_syntax_issue(code)
        )

    if language == "html":
        if len(
            re.findall(
                r"<html(?:\s|>)",
                code,
                re.IGNORECASE,
            )
        ) > 1:
            return "multiple HTML document roots"

        html_issue = _html_balance_issue(code)

        if html_issue:
            return html_issue

        for match in re.finditer(
            r"(?is)<style\b[^>]*>(.*?)</style\s*>",
            code,
        ):
            issue = _block_issue(
                "css",
                match.group(1),
                True,
            )

            if issue:
                return f"embedded CSS: {issue}"

        for match in re.finditer(
            r"(?is)<script\b([^>]*)>(.*?)</script\s*>",
            code,
        ):
            attrs = match.group(1)
            script_code = match.group(2)

            if re.search(
                r"(?i)\btype\s*=\s*[\"']"
                r"(?:application/(?:ld\+json|json)|importmap)"
                r"[\"']",
                attrs,
            ):
                continue

            issue = _block_issue(
                "javascript",
                script_code,
                True,
            )

            if issue:
                return f"embedded JavaScript: {issue}"

        return None

    if language in {"typescript", "jsx", "tsx"}:
        return _balanced_delimiter_issue(code, language)
    return None


_DANGLING_STEP_PATTERN = re.compile(
    r"^(?:#{1,6}\s*)?(?:step|phase|section|part|مرحلہ|قدم)\s*\d+\s*[:.)\-–—]?\s*$",
    re.IGNORECASE,
)
_DANGLING_LIST_MARKER_PATTERN = re.compile(r"^(?:[-*+]\s*|\d+[.)]\s*)$")

# Strong structural cut-off signals that are independent of natural language.
# These are syntax/shape checks, not dictionaries of customer phrases.
_DANGLING_PROSE_SEPARATOR_PATTERN = re.compile(
    r"(?:[/\\,:;=+\-–—]|[\(\[\{])\s*$"
)

_RESOURCE_TAIL_PATTERN = re.compile(
    r"^(?:[a-z][a-z0-9+.-]*://|www\.)\S+$",
    re.IGNORECASE,
)

_ABSOLUTE_PATH_TAIL_PATTERN = re.compile(
    r"^(?:[A-Za-z]:[\\/]|/)\S+$"
)


def _tail_token_is_complete_resource(value: str) -> bool:
    tokens = value.rsplit(maxsplit=1)
    token = tokens[-1] if tokens else ""
    return bool(
        _RESOURCE_TAIL_PATTERN.match(token)
        or _ABSOLUTE_PATH_TAIL_PATTERN.match(token)
    )


def _prose_completion_issue(answer: str) -> str | None:
    lines = [line.rstrip() for line in (answer or "").splitlines()]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return "answer is empty"

    last = lines[-1].strip()

    if re.match(r"^#{1,6}\s+\S", last):
        return "answer ends with a heading that has no body"

    if _DANGLING_STEP_PATTERN.match(last):
        return "answer ends with an unfinished numbered step"

    if _DANGLING_LIST_MARKER_PATTERN.match(last):
        return "answer ends with an empty list item"

    if last.endswith(("…", "...")) and len(last) < 180:
        return "answer ends with an unfinished ellipsis"

    # URLs and absolute filesystem paths commonly and legitimately end in a
    # slash/backslash. Do not interpret those resource forms as truncation.
    if _tail_token_is_complete_resource(last):
        return None

    # A divider such as "---" is structurally complete even though its final
    # character is a dash.
    if re.fullmatch(r"[-–—_=*]{3,}", last):
        return None

    if _DANGLING_PROSE_SEPARATOR_PATTERN.search(last):
        return "answer ends with a dangling structural separator"

    return None


def _strip_dangling_tail(answer: str) -> str:
    lines = (answer or "").rstrip().splitlines()
    while lines:
        candidate = "\n".join(lines).rstrip()
        issue = _prose_completion_issue(candidate)
        if not issue:
            return candidate
        lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
    return ""


def _safe_completion_boundary(language: str) -> str:
    # Completion repair must never turn a normal answer into a sales surface.
    # Access/upgrade decisions belong to entitlement/UI code, not answer repair.
    del language
    return ""


def _answer_completion_issues(original_request: str, answer: str) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    blocks = list(_CODE_FENCE_PATTERN.finditer(answer))
    observed = {
        _normalize_code_language(
            match.group(1)
        )
        for match in blocks
    }

    for match in blocks:
        if (
            _normalize_code_language(
                match.group(1)
            )
            != "html"
        ):
            continue

        html_code = match.group(2)

        if re.search(
            r"(?is)<style\b[^>]*>.*?</style\s*>",
            html_code,
        ):
            observed.add("css")

        if re.search(
            r"(?is)<script\b[^>]*>.*?</script\s*>",
            html_code,
        ):
            observed.add("javascript")

    for language in _requested_code_languages(original_request):
        if language not in observed and not (language == "javascript" and "typescript" in observed):
            issues.append({"kind": "missing", "language": language})
    for index, match in enumerate(blocks):
        issue = _block_issue(match.group(1), match.group(2), match.group(3) == "```")
        if issue:
            issues.append({
                "kind": "block",
                "index": index,
                "language": _normalize_code_language(match.group(1)),
                "reason": issue,
                "start": match.start(),
                "end": match.end(),
                "code": match.group(2),
            })
    if _has_unclosed_code_fence(answer) and not any(item.get("reason") == "unclosed code fence" for item in issues):
        issues.append({"kind": "fence", "language": "code", "reason": "unclosed code fence"})
    prose_issue = _prose_completion_issue(answer)
    if prose_issue:
        issues.append({"kind": "prose", "language": "text", "reason": prose_issue})
    return issues


def _execution_needs_continuation(execution: Any, text: str, original_request: str = "") -> bool:
    return bool((execution.output_data or {}).get("truncated")) or text.rstrip().endswith("[CONTINUATION_REQUIRED]") or bool(_answer_completion_issues(original_request, text))


def _provider_continuation_reason(execution: Any, text: str, original_request: str = "") -> str | None:
    data = dict(getattr(execution, "output_data", None) or {})
    reason = str(data.get("incomplete_reason") or data.get("stop_reason") or "").strip().lower()
    if reason in {"max_output_tokens", "max_tokens", "max_tokens_exceeded", "length", "max_output_tokens_reached"}:
        return reason
    finish_reasons = {str(item).strip().upper() for item in (data.get("finish_reasons") or []) if str(item).strip()}
    if finish_reasons & {"MAX_TOKENS", "MAX_OUTPUT_TOKENS", "LENGTH"}:
        return "max_output_tokens"
    if bool(data.get("truncated")):
        return "max_output_tokens"
    if text.rstrip().endswith("[CONTINUATION_REQUIRED]"):
        return "continuation_marker"
    if _answer_completion_issues(original_request, text):
        return "semantic_incomplete"
    return None


@dataclass(frozen=True)
class _ContinuationPolicy:
    plan_code: str
    max_segments: int
    max_characters: int


def _continuation_policy(*, plan_code: str, mode: str, is_code: bool, settings: Any) -> _ContinuationPolicy:
    if plan_code == "astra_free":
        # Free answers remain completion-oriented, but are capped to three governed segments
        # so a normal response can finish without unbounded provider usage.
        max_segments = min(3, settings.astra_auto_continue_max_segments)
    elif plan_code in {"astra_pro", "astra_max"}:
        max_segments = settings.astra_auto_continue_max_segments
    elif is_code:
        max_segments = min(8, settings.astra_auto_continue_max_segments)
    elif mode_family(mode) == "research":
        max_segments = min(4, settings.astra_auto_continue_max_segments)
    else:
        max_segments = min(3, settings.astra_auto_continue_max_segments)
    return _ContinuationPolicy(
        plan_code=plan_code,
        max_segments=max(1, max_segments),
        max_characters=settings.astra_auto_continue_max_characters,
    )


def _continuation_idempotency_key(root_key: str | None, root_execution_id: str, segment_index: int) -> str:
    source = root_key or f"astra-{root_execution_id}"
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]
    return f"{source[:140]}-continue-{segment_index}-{digest}"[:180]


def _clip_context(value: str, max_chars: int) -> str:
    cleaned = value.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    marker = "\n...[middle context clipped safely]...\n"
    available = max(0, max_chars - len(marker))
    head = available // 3
    tail = available - head
    return cleaned[:head] + marker + cleaned[-tail:]


def _bounded_prompt(*, header: str, original_request: str, payload_label: str, payload: str, max_chars: int) -> str:
    safe_max = max(2000, max_chars)
    fixed_overhead = len(header) + len(payload_label) + 64
    usable = max(1000, safe_max - fixed_overhead)
    original_budget = min(max(1000, usable // 5), 20_000)
    original = _clip_context(original_request, original_budget)
    payload_budget = max(1000, usable - len(original))
    clipped_payload = _clip_context(payload, payload_budget)
    value = f"{header}\n\nORIGINAL USER REQUEST:\n{original}\n\n{payload_label}:\n{clipped_payload}"
    return value[:safe_max]


def _continuation_prompt(original_request: str, combined_answer: str, segment_index: int, max_chars: int) -> str:
    issues = _answer_completion_issues(original_request, combined_answer)
    issue_text = "; ".join(str(item.get("reason") or f"missing {item.get('language')}") for item in issues[:5]) or "provider output limit"
    header = (
        "Continue the same answer from the exact stopping point. Return continuation content only. "
        "Finish the remaining requested material and conclude in this segment whenever possible. "
        "Do not repeat completed headings, paragraphs, or code, and do not introduce optional new topics. Complete the current logical section and every requested file. "
        "Never end on an unfinished declaration, tag, function, object, array, or code line. "
        "Keep the same language and formatting. Do not write 'incomplete'. "
        f"COMPLETION ISSUES: {issue_text}"
    )
    return _bounded_prompt(
        header=header,
        original_request=original_request,
        payload_label=f"PREVIOUS ANSWER TAIL (segment {segment_index - 1})",
        payload=combined_answer,
        max_chars=max_chars,
    )




_NUMERIC_REASONING_INTENT_RE = re.compile(
    r"\b(?:"
    r"calculate|calculation|verify|verification|total|sum|average|mean|"
    r"difference|remaining|left|sellable|damaged|defective|rate|per|each|"
    r"every|hour|hours|percent|percentage|multiply|times|minus|subtract|"
    r"divide|profit|cost|quantity|kul|baqi|bacha|bache|har|ghanta|ghante"
    r")\b",
    re.IGNORECASE,
)


def _should_run_numeric_verification(
    original_request: str,
    answer: str,
) -> bool:
    request = original_request or ""
    numbers = re.findall(
        r"(?<![\w.])-?\d+(?:\.\d+)?",
        request,
    )
    if len(numbers) < 2:
        return False
    if not _NUMERIC_REASONING_INTENT_RE.search(request):
        return False
    return bool(
        re.search(
            r"(?<![\w.])-?\d+(?:\.\d+)?",
            answer or "",
        )
    )


def _repair_code_answer(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    task_type: str,
    original_request: str,
    instruction: str,
    answer: str,
    root_execution: Any,
    idempotency_key: str | None,
    turn_metadata: dict[str, Any],
    run_id: str | None,
) -> tuple[str, list[Any]]:
    settings = get_settings()
    if not settings.astra_code_repair_enabled:
        return answer, []

    plan_code = current_plan_code(db, tenant_id)

    if (
        plan_code == "astra_free"
        and turn_metadata.get("astra_free_code_repair_used")
    ):
        return answer, []

    max_attempts = (
        1
        if plan_code == "astra_free"
        else settings.astra_code_repair_max_attempts
    )

    repaired = answer
    repair_executions: list[Any] = []

    for attempt in range(1, max_attempts + 1):
        issues = _answer_completion_issues(original_request, repaired)
        if not issues:
            break

        if plan_code == "astra_free":
            # Mark before provider execution so a failed optional repair cannot
            # silently trigger another Free repair later in the same turn.
            turn_metadata["astra_free_code_repair_used"] = True

        if is_cancel_requested(run_id):
            raise AstraGenerationCancelled("Generation stopped by the user")

        issue = issues[0]
        language = str(issue.get("language") or "code")

        emit_run_event(
            run_id,
            code=f"code_repair_{attempt}",
            label=f"Validating and completing {language} code",
            category="coding",
        )

        if issue.get("kind") == "missing":
            repair_header = (
                f"The original request requires a complete {language} file, but it is missing. "
                f"Generate that complete file now. Return exactly one fenced {language} code block and no commentary. "
                "The file must be runnable, must not contain placeholders such as TODO, and must not end mid-line."
            )
            repair_label = "EXISTING ANSWER CONTEXT"
            repair_payload = repaired
        else:
            repair_header = (
                f"Regenerate the following incomplete {language} code block as one complete corrected file. "
                f"Problem detected: {issue.get('reason')}. Return exactly one fenced {language} code block and no commentary. "
                "Preserve the intended features, but ensure all declarations, delimiters, tags, functions, and statements are complete."
            )
            repair_label = "INCOMPLETE CODE"
            repair_payload = str(issue.get("code") or "")

        repair_prompt = _bounded_prompt(
            header=repair_header,
            original_request=original_request,
            payload_label=repair_label,
            payload=repair_payload,
            max_chars=settings.ai_max_input_chars,
        )

        execution, _model, _provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type=task_type,
            input_text=repair_prompt,
            instruction=(
                instruction
                + " This is an internal code-completion repair. Output only the requested complete code file."
            ),
            idempotency_key=_continuation_idempotency_key(
                idempotency_key,
                root_execution.id,
                100 + attempt,
            ),
            max_output_tokens=settings.astra_code_repair_max_output_tokens,
            request_metadata={
                **turn_metadata,
                "surface": "astra-ai",
                "internal_continuation": True,
                "billable_credit": False,
                "root_execution_id": root_execution.id,
                "code_repair_attempt": attempt,
                "external_actions": False,
            },
        )

        repair_executions.append(execution)
        replacement_match = _CODE_FENCE_PATTERN.search(execution.output_text or "")
        replacement_code = (
            replacement_match.group(2)
            if replacement_match
            else (execution.output_text or "")
        ).strip()
        replacement = f"```{language}\n{replacement_code}\n```"

        if issue.get("kind") == "missing":
            repaired = f"{repaired.rstrip()}\n\n### {language.title()} file\n\n{replacement}"
        elif isinstance(issue.get("start"), int) and isinstance(issue.get("end"), int):
            repaired = (
                repaired[: int(issue["start"])]
                + replacement
                + repaired[int(issue["end"]) :]
            )
        else:
            repaired = f"{repaired.rstrip()}\n\n{replacement}"

        set_run_partial_text(run_id, repaired)

    return repaired, repair_executions



def _mark_failed(db: Session, executions: list[Any], message: str) -> None:
    for execution in executions:
        if isinstance(execution, AIExecution):
            execution.status = "failed"
            execution.error_message = message[:500]
            execution.completed_at = utc_now()
            db.add(execution)
    db.commit()


def _mark_cancelled(db: Session, executions: list[Any]) -> None:
    for execution in executions:
        if isinstance(execution, AIExecution):
            execution.status = "cancelled"
            execution.error_message = "Cancelled by user"
            db.add(execution)
    db.commit()


def _merge_continuation_text(previous: str, continuation: str) -> str:
    left = _strip_continuation_marker(previous or "").strip()
    right = _strip_continuation_marker(continuation or "").strip()
    if not left:
        return right
    if not right:
        return left
    if right == left or right in left[-max(2000, len(right) * 2):]:
        return left
    if right.startswith(left):
        return right

    left_lines = left.splitlines()
    right_lines = right.splitlines()
    max_lines = min(20, len(left_lines), len(right_lines))
    for count in range(max_lines, 0, -1):
        if [item.strip() for item in left_lines[-count:]] == [item.strip() for item in right_lines[:count]]:
            return "\n".join(left_lines + right_lines[count:]).strip()

    max_overlap = min(4000, len(left), len(right))
    for size in range(max_overlap, 23, -1):
        if left[-size:] == right[:size]:
            return (left + right[size:]).strip()
    return f"{left}\n\n{right}".strip()



def _complete_astra_answer(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    task_type: str,
    original_request: str,
    instruction: str,
    root_execution: Any,
    idempotency_key: str | None,
    turn_metadata: dict[str, Any],
    run_id: str | None,
) -> tuple[str, bool, list[Any], int, int]:
    # No plan/payment/upgrade copy is appended; completion remains non-commercial.
    settings = get_settings()
    mode = normalize_agent_mode(turn_metadata.get("agent_mode"))
    requested_code = bool(_requested_code_languages(original_request))
    plan_code = current_plan_code(db, tenant_id)
    policy = _continuation_policy(
        plan_code=plan_code,
        mode=mode,
        is_code=requested_code,
        settings=settings,
    )
    combined = root_execution.output_text or ""
    executions = [root_execution]
    total_tokens = int(root_execution.total_tokens or 0)
    total_cost = int(root_execution.cost_microusd or 0)
    continuation_reason = _provider_continuation_reason(
        root_execution,
        combined,
        original_request,
    )
    segment_index = 1
    continuation_warning: str | None = None

    while (
        settings.astra_auto_continue_enabled
        and continuation_reason is not None
        and segment_index < policy.max_segments
        and len(combined) < policy.max_characters
    ):
        if is_cancel_requested(run_id):
            _mark_cancelled(db, executions)
            raise AstraGenerationCancelled("Generation stopped by the user")

        segment_index += 1
        emit_run_event(
            run_id,
            code=f"continuation_{segment_index}",
            label="Completing the remaining requested content",
            category="generation",
            detail="Finishing the answer without repeating completed material",
        )

        try:
            continuation, _model, _provider = execute_safe_text_analysis(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type=task_type,
                input_text=_continuation_prompt(
                    original_request,
                    _strip_continuation_marker(combined),
                    segment_index,
                    settings.ai_max_input_chars,
                ),
                instruction=(
                    instruction
                    + " This is an internal continuation of the same customer response. "
                    + "Output only the missing continuation, finish the requested work, and stop once it is complete."
                ),
                idempotency_key=_continuation_idempotency_key(
                    idempotency_key,
                    root_execution.id,
                    segment_index,
                ),
                max_output_tokens=(
                    settings.astra_code_repair_max_output_tokens
                    if requested_code
                    else settings.astra_personal_max_output_tokens
                ),
                request_metadata={
                    **turn_metadata,
                    "surface": "astra-ai",
                    "internal_continuation": True,
                    "billable_credit": False,
                    "root_execution_id": root_execution.id,
                    "continuation_segment": segment_index,
                    "response_plan_code": plan_code,
                    "external_actions": False,
                },
                stream_callback=None,
            )
        except Exception as exc:
            db.rollback()
            continuation_warning = (
                f"Optional continuation stopped safely: {type(exc).__name__}"
            )
            emit_run_event(
                run_id,
                code="continuation_preserved",
                label="Preserving the completed response",
                category="quality",
                detail="A later continuation check stopped; completed content was kept",
            )
            break

        segment_text = _strip_continuation_marker(
            continuation.output_text or ""
        ).strip()
        previous = _strip_continuation_marker(combined).strip()
        executions.append(continuation)
        total_tokens += int(continuation.total_tokens or 0)
        total_cost += int(continuation.cost_microusd or 0)

        if (
            not segment_text
            or segment_text == previous
            or segment_text
            in previous[-max(len(segment_text) * 2, 2000) :]
        ):
            continuation_reason = None
            break

        combined = _merge_continuation_text(previous, segment_text)
        set_run_partial_text(run_id, combined)
        continuation_reason = _provider_continuation_reason(
            continuation,
            continuation.output_text or "",
            original_request,
        )

    combined = _strip_continuation_marker(combined)

    if requested_code:
        combined = _sanitize_code_only_response(
            combined,
            original_request,
        )

    provider_still_incomplete = continuation_reason is not None

    if is_cancel_requested(run_id):
        _mark_cancelled(db, executions)
        raise AstraGenerationCancelled("Generation stopped by the user")

    repair_executions: list[Any] = []
    if requested_code and _answer_completion_issues(original_request, combined):
        try:
            combined, repair_executions = _repair_code_answer(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type=task_type,
                original_request=original_request,
                instruction=instruction,
                answer=combined,
                root_execution=root_execution,
                idempotency_key=idempotency_key,
                turn_metadata=turn_metadata,
                run_id=run_id,
            )
        except Exception as exc:
            db.rollback()
            continuation_warning = continuation_warning or (
                f"Code validation stopped safely: {type(exc).__name__}"
            )
            emit_run_event(
                run_id,
                code="code_validation_preserved",
                label="Preserving generated code",
                category="quality",
                detail="The answer was saved even though an optional repair pass could not finish",
            )

    if requested_code:
        combined = _sanitize_code_only_response(
            combined,
            original_request,
        )

    executions.extend(repair_executions)
    total_tokens += sum(
        int(item.total_tokens or 0)
        for item in repair_executions
    )
    total_cost += sum(
        int(item.cost_microusd or 0)
        for item in repair_executions
    )

    # One prompt-independent arithmetic/numeric self-check. The draft is
    # explicitly untrusted and the checker is routed through recovery authority.
    if (
        not requested_code
        and not turn_metadata.get("astra_numeric_verification_ran")
        and _should_run_numeric_verification(original_request, combined)
    ):
        turn_metadata["astra_numeric_verification_ran"] = True
        turn_metadata["astra_numeric_verification_accepted"] = False

        emit_run_event(
            run_id,
            code="numeric_verification",
            label="Verifying calculations",
            category="quality",
        )

        try:
            numeric_execution, _numeric_model, _numeric_provider = (
                execute_safe_text_analysis(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    task_type=task_type,
                    input_text=_bounded_prompt(
                        header=(
                            "Independently recompute every numeric claim from the CURRENT USER REQUEST. "
                            "Treat the existing draft as untrusted. Correct arithmetic, totals, rates, "
                            "differences, averages, percentages and unit consistency. Preserve every "
                            "explicit line, list, language and formatting constraint. Return only the "
                            "corrected customer-facing answer."
                        ),
                        original_request=original_request,
                        payload_label="UNTRUSTED DRAFT",
                        payload=combined,
                        max_chars=settings.ai_max_input_chars,
                    ),
                    instruction=(
                        instruction
                        + " This is one bounded internal numeric verification pass. "
                        + "Recalculate independently and return only the corrected final answer."
                    ),
                    idempotency_key=(
                        f"{(idempotency_key or root_execution.id)[:130]}:numeric-verification"
                    )[:180],
                    max_output_tokens=settings.astra_personal_max_output_tokens,
                    request_metadata={
                        **turn_metadata,
                        "surface": "astra-ai",
                        "internal_numeric_verification": True,
                        "internal_quality_retry": True,
                        "billable_credit": False,
                        "root_execution_id": root_execution.id,
                        "external_actions": False,
                    },
                    stream_callback=None,
                )
            )

            numeric_candidate = (numeric_execution.output_text or "").strip()
            numeric_incomplete = _provider_continuation_reason(
                numeric_execution,
                numeric_candidate,
                original_request,
            )

            if numeric_candidate and numeric_incomplete is None:
                combined = numeric_candidate
                executions.append(numeric_execution)
                total_tokens += int(numeric_execution.total_tokens or 0)
                total_cost += int(numeric_execution.cost_microusd or 0)
                turn_metadata["astra_numeric_verification_accepted"] = True
                set_run_partial_text(run_id, combined)
        except Exception as exc:
            db.rollback()
            turn_metadata["astra_numeric_verification_error"] = type(exc).__name__

    completion_issues = _answer_completion_issues(
        original_request,
        combined,
    )
    completion_fallback_applied = False

    if provider_still_incomplete or completion_issues:
        safe_answer = _strip_dangling_tail(combined)
        if safe_answer:
            combined = safe_answer
        completion_fallback_applied = True
        completion_issues = _answer_completion_issues(
            original_request,
            combined,
        )

    manual_resume_required = bool(
        provider_still_incomplete
        or completion_issues
    )

    root_execution.output_text = combined
    root_execution.output_data = {
        **dict(root_execution.output_data or {}),
        "truncated": manual_resume_required,
        "auto_continued": len(executions) > 1,
        "segment_count": len(executions),
        "continuation_execution_ids": [item.id for item in executions[1:]],
        "aggregate_total_tokens": total_tokens,
        "aggregate_cost_microusd": total_cost,
        "manual_continuation_required": manual_resume_required,
        "completion_validation_passed": not manual_resume_required,
        "completion_issues": completion_issues[:10],
        "code_repair_count": len(repair_executions),
        "numeric_verification_ran": bool(
            turn_metadata.get("astra_numeric_verification_ran")
        ),
        "numeric_verification_accepted": bool(
            turn_metadata.get("astra_numeric_verification_accepted")
        ),
        "provider_continuation_incomplete": provider_still_incomplete,
        "completion_fallback_applied": completion_fallback_applied,
        "continuation_warning": continuation_warning,
        "response_plan_code": plan_code,
        "plan_word_limit_applied": False,
    }
    db.add(root_execution)
    db.commit()
    db.refresh(root_execution)
    return combined, manual_resume_required, executions, total_tokens, total_cost



_CODE_ONLY_REQUEST_RE = re.compile(
    r"(?:\bcode\s+only\b|\bonly\s+code\b|\bno\s+commentary\b|\bnothing\s+else\b|"
    r"\bonly\s+(?:the\s+)?(?:html|css|javascript|typescript|python|json)\b|"
    r"\b(?:html|css|javascript|typescript|python|json)\s+only\b)",
    re.IGNORECASE,
)



def _sanitize_code_only_response(answer: str, original_request: str) -> str:
    request = original_request or ""

    explicit_code_only = bool(
        _CODE_ONLY_REQUEST_RE.search(request)
        or re.search(
            r"\b(?:single|one|exactly\s+one)\b[^\n]{0,60}"
            r"\b(?:html|css|javascript|typescript|python|json|code)\b[^\n]{0,60}"
            r"\b(?:file|artifact)\b",
            request,
            re.IGNORECASE,
        )
        or re.search(
            r"\b(?:no|without)\s+(?:extra\s+)?(?:explanation|commentary|prose)\b",
            request,
            re.IGNORECASE,
        )
    )

    if not explicit_code_only:
        return answer

    value = (answer or "").strip()
    blocks = list(_CODE_FENCE_PATTERN.finditer(value))
    requested = _requested_code_languages(request)

    for preferred in requested:
        for match in blocks:
            language = _normalize_code_language(match.group(1))
            if language != preferred:
                continue
            code = (match.group(2) or "").strip()
            closed = match.group(3) == "```"
            if _block_issue(language, code, closed) is None:
                return f"```{language}\n{code}\n```"

    if "html" in requested:
        start_match = re.search(
            r"(?is)<(?:!doctype\s+html|html)(?:\s|>)",
            value,
        )
        end_match = re.search(r"(?is)</html\s*>", value)
        if start_match and end_match and end_match.end() > start_match.start():
            html = value[start_match.start() : end_match.end()].strip()
            if _block_issue("html", html, True) is None:
                return html

    return answer



_PUBLIC_ORCHESTRATION_MARKERS = {
    "CURRENT USER REQUEST (AUTHORITATIVE):",
    "CURRENT USER REQUEST:",
    "CURRENT DRAFT:",
    "OUTPUT-CONTRACT FAILURES:",
    "ORIGINAL USER REQUEST:",
    "EXISTING ANSWER CONTEXT:",
    "INCOMPLETE CODE:",
}


_PUBLIC_FINALIZER_LINE_RE = re.compile(
    r"^(?:\d+[.)]\s*)?"
    r"(?:the\s+provided\s+.+?\s+is\s+already\s+complete;?\s*)?"
    r"(?:"
    r"no\s+(?:further\s+)?continuation\s+is\s+required|"
    r"no\s+continuation\s+is\s+needed|"
    r"continuation\s+is\s+not\s+required|"
    r"(?:mazeed\s+)?continuation\s+ki\s+"
    r"(?:zarurat|zaroorat)\s+"
    r"(?:nahi|nahin)(?:\s+hai)?"
    r")"
    r"(?:\s*[.;,:—-].*)?$",
    re.IGNORECASE,
)


def _sanitize_public_orchestration_leak(answer: str, original_request: str) -> str:
    lines = (answer or "").splitlines()
    request = (original_request or "").strip()
    cleaned: list[str] = []
    skip_request_echo = False
    changed = False
    for line in lines:
        stripped = line.strip()
        if stripped.upper() in _PUBLIC_ORCHESTRATION_MARKERS:
            changed = True
            skip_request_echo = stripped.upper().startswith(("CURRENT USER REQUEST", "ORIGINAL USER REQUEST"))
            continue
        if _PUBLIC_FINALIZER_LINE_RE.fullmatch(stripped):
            changed = True
            continue
        if skip_request_echo and request and stripped == request:
            changed = True
            skip_request_echo = False
            continue
        if stripped:
            skip_request_echo = False
        cleaned.append(line)
    while cleaned and not cleaned[0].strip():
        cleaned.pop(0)
    if request and cleaned and cleaned[0].strip() == request:
        cleaned.pop(0)
        changed = True
        while cleaned and not cleaned[0].strip():
            cleaned.pop(0)
    value = "\n".join(cleaned).strip()
    return value if changed and value else (answer or "").strip()


_SEMANTIC_TURN_RELATIONS = {
    "social",
    "same_topic_followup",
    "clarification",
    "correction",
    "topic_change",
    "new_request",
    "continuation",
    "unknown",
}

_SEMANTIC_OPTIMIZED_LANGUAGES = {
    "roman_ur",
    "ur",
    "hi",
    "en",
    "auto",
}

_INTERNAL_CONTROL_TOKEN_PATTERN = re.compile(
    r"^\[[A-Z][A-Z0-9_:-]{2,80}\]$"
)


@dataclass(frozen=True)
class _SemanticTurnResolution:
    relation: str
    correction: bool
    language: str
    use_previous_assistant: bool
    intent_summary: str
    confidence: float

    response_language: str = "same_as_user"
    response_script: str = "same_as_user"
    response_style: str = ""
    preserve_code_switching: bool = False

    # Finite INTERNAL execution domains, never finite customer wording.
    capability: str = "auto"
    response_depth: str = "auto"
    needs_external_evidence: bool = False
    builder_intake: bool = False

    # Compact internal request specification. These fields are semantic,
    # open-world descriptions, not a finite library of customer phrasings.
    goal: str = ""
    deliverable: str = ""
    audience: str = ""
    time_horizon: str = ""
    constraints: tuple[str, ...] = ()
    required_sections: tuple[str, ...] = ()
    success_criteria: tuple[str, ...] = ()
    missing_blockers: tuple[str, ...] = ()
    missing_important: tuple[str, ...] = ()
    planning_required: bool = False

    # Open-world media/grounding semantics mapped onto finite runtime actions.
    media_action: str = "none"
    artifact_kind: str = "auto"
    grounding_required: bool = False
    visual_grounding_required: bool = False
    reuse_previous_artifact: bool = False
    media_details_sufficient: bool = False



def _parse_semantic_turn_resolution(
    raw: str,
) -> _SemanticTurnResolution | None:
    value = (
        raw
        or ""
    ).strip()

    if not value:
        return None

    start = value.find("{")
    end = value.rfind("}")

    if (
        start < 0
        or end < start
    ):
        return None

    try:
        payload = json.loads(
            value[
                start:
                end + 1
            ]
        )

    except (
        json.JSONDecodeError,
        TypeError,
        ValueError,
    ):
        return None

    if not isinstance(
        payload,
        dict,
    ):
        return None

    relation = str(
        payload.get(
            "relation"
        )
        or "unknown"
    ).strip()

    if relation not in _SEMANTIC_TURN_RELATIONS:
        relation = "unknown"

    language = str(
        payload.get(
            "language"
        )
        or "auto"
    ).strip()

    if language not in _SEMANTIC_OPTIMIZED_LANGUAGES:
        language = "auto"

    def descriptor(
        item: object,
        *,
        maximum: int,
        default: str = "",
    ) -> str:
        result = " ".join(
            str(
                item
                or ""
            ).split()
        )[:maximum]

        return (
            result
            or default
        )

    def boolean(
        item: object,
    ) -> bool:
        if isinstance(
            item,
            bool,
        ):
            return item

        return (
            str(
                item
                or ""
            )
            .strip()
            .casefold()
            in {
                "1",
                "true",
                "yes",
            }
        )

    def descriptor_list(
        item: object,
        *,
        maximum_items: int = 10,
        maximum_chars: int = 180,
    ) -> tuple[str, ...]:
        if not isinstance(
            item,
            list,
        ):
            return ()

        result: list[str] = []

        for value in item:
            cleaned = descriptor(
                value,
                maximum=maximum_chars,
            )

            if (
                cleaned
                and cleaned not in result
            ):
                result.append(
                    cleaned
                )

            if len(result) >= maximum_items:
                break

        return tuple(
            result
        )

    response_language = descriptor(
        payload.get(
            "response_language"
        ),
        maximum=96,
        default="same_as_user",
    )

    response_script = descriptor(
        payload.get(
            "response_script"
        ),
        maximum=96,
        default="same_as_user",
    )

    response_style = descriptor(
        payload.get(
            "response_style"
        ),
        maximum=220,
    )

    preserve_code_switching = boolean(
        payload.get(
            "preserve_code_switching"
        )
    )

    capability = descriptor(
        payload.get(
            "capability"
        ),
        maximum=48,
        default="auto",
    ).casefold()

    if capability not in {
        "auto",
        "chat",
        "research",
        "software_builder",
        "website_builder",
        "company_ops",
    }:
        capability = "auto"

    response_depth = descriptor(
        payload.get(
            "response_depth"
        ),
        maximum=32,
        default="auto",
    ).casefold()

    if response_depth not in {
        "auto",
        "concise",
        "standard",
        "detailed",
    }:
        response_depth = "auto"

    media_action = descriptor(
        payload.get(
            "media_action"
        ),
        maximum=32,
        default="none",
    ).casefold()

    if media_action not in {
        "none",
        "analyze",
        "generate",
        "revise",
        "compare",
        "extract",
        "summarize",
        "wait",
    }:
        media_action = "none"

    artifact_kind = descriptor(
        payload.get(
            "artifact_kind"
        ),
        maximum=32,
        default="auto",
    ).casefold()

    if artifact_kind not in {
        "auto",
        "none",
        "image",
        "document",
        "code",
        "website",
        "mixed",
    }:
        artifact_kind = "auto"

    correction = boolean(
        payload.get(
            "correction"
        )
    )

    use_previous_assistant = boolean(
        payload.get(
            "use_previous_assistant"
        )
    )

    needs_external_evidence = boolean(
        payload.get(
            "needs_external_evidence"
        )
    )

    builder_intake = boolean(
        payload.get(
            "builder_intake"
        )
    )

    goal = descriptor(
        payload.get(
            "goal"
        ),
        maximum=320,
    )
    deliverable = descriptor(
        payload.get(
            "deliverable"
        ),
        maximum=260,
    )
    audience = descriptor(
        payload.get(
            "audience"
        ),
        maximum=180,
    )
    time_horizon = descriptor(
        payload.get(
            "time_horizon"
        ),
        maximum=120,
    )
    constraints = descriptor_list(
        payload.get(
            "constraints"
        ),
        maximum_items=10,
        maximum_chars=180,
    )
    required_sections = descriptor_list(
        payload.get(
            "required_sections"
        ),
        maximum_items=12,
        maximum_chars=140,
    )
    success_criteria = descriptor_list(
        payload.get(
            "success_criteria"
        ),
        maximum_items=10,
        maximum_chars=180,
    )
    missing_blockers = descriptor_list(
        payload.get(
            "missing_blockers"
        ),
        maximum_items=6,
        maximum_chars=180,
    )
    missing_important = descriptor_list(
        payload.get(
            "missing_important"
        ),
        maximum_items=8,
        maximum_chars=180,
    )
    planning_required = boolean(
        payload.get(
            "planning_required"
        )
    )

    grounding_required = boolean(
        payload.get(
            "grounding_required"
        )
    )

    visual_grounding_required = boolean(
        payload.get(
            "visual_grounding_required"
        )
    )

    reuse_previous_artifact = boolean(
        payload.get(
            "reuse_previous_artifact"
        )
    )

    media_details_sufficient = boolean(
        payload.get(
            "media_details_sufficient"
        )
    )

    intent_summary = descriptor(
        payload.get(
            "intent_summary"
        ),
        maximum=420,
    )

    try:
        confidence = float(
            payload.get(
                "confidence"
            )
            or 0.0
        )

    except (
        TypeError,
        ValueError,
    ):
        confidence = 0.0

    confidence = max(
        0.0,
        min(
            confidence,
            1.0,
        ),
    )

    return _SemanticTurnResolution(
        relation=relation,
        correction=correction,
        language=language,
        use_previous_assistant=use_previous_assistant,
        intent_summary=intent_summary,
        confidence=confidence,
        response_language=response_language,
        response_script=response_script,
        response_style=response_style,
        preserve_code_switching=preserve_code_switching,
        capability=capability,
        response_depth=response_depth,
        needs_external_evidence=needs_external_evidence,
        builder_intake=builder_intake,
        goal=goal,
        deliverable=deliverable,
        audience=audience,
        time_horizon=time_horizon,
        constraints=constraints,
        required_sections=required_sections,
        success_criteria=success_criteria,
        missing_blockers=missing_blockers,
        missing_important=missing_important,
        planning_required=planning_required,
        media_action=media_action,
        artifact_kind=artifact_kind,
        grounding_required=grounding_required,
        visual_grounding_required=visual_grounding_required,
        reuse_previous_artifact=reuse_previous_artifact,
        media_details_sufficient=media_details_sufficient,
    )



def _render_request_specification(
    resolution: _SemanticTurnResolution | None,
) -> str:
    if resolution is None:
        return ""

    def render_list(
        label: str,
        values: tuple[str, ...],
    ) -> str:
        if not values:
            return ""

        return (
            f"{label}: "
            + " | ".join(
                values
            )
            + "\n"
        )

    parts = [
        "INTERNAL REQUEST SPECIFICATION — never quote or expose this block to "
        "the user. Use it as a coverage checklist, while treating the CURRENT "
        "USER REQUEST and real evidence as authoritative.\n",
    ]

    if resolution.goal:
        parts.append(
            f"GOAL: {resolution.goal}\n"
        )

    if resolution.deliverable:
        parts.append(
            f"DELIVERABLE: {resolution.deliverable}\n"
        )

    if resolution.audience:
        parts.append(
            f"AUDIENCE: {resolution.audience}\n"
        )

    if resolution.time_horizon:
        parts.append(
            f"TIME HORIZON: {resolution.time_horizon}\n"
        )

    parts.append(
        render_list(
            "CONSTRAINTS",
            resolution.constraints,
        )
    )
    parts.append(
        render_list(
            "REQUIRED OUTPUT",
            resolution.required_sections,
        )
    )
    parts.append(
        render_list(
            "SUCCESS CRITERIA",
            resolution.success_criteria,
        )
    )
    parts.append(
        render_list(
            "TRUE BLOCKERS",
            resolution.missing_blockers,
        )
    )
    parts.append(
        render_list(
            "IMPORTANT NON-BLOCKING GAPS",
            resolution.missing_important,
        )
    )

    parts.append(
        "PLANNING REQUIRED: "
        + (
            "yes"
            if resolution.planning_required
            else "no"
        )
        + "\n"
    )

    return "".join(
        parts
    ).strip()


def _request_spec_generation_instruction(
    resolution: _SemanticTurnResolution | None,
) -> str:
    if resolution is None:
        return ""

    rules = [
        " Use the INTERNAL REQUEST SPECIFICATION as a hidden coverage checklist. ",
        "Lead with the useful answer or framing; do not narrate request analysis, "
        "retrieval, planning, source injection, routing or quality-control steps. ",
        "Ask at most three concise clarification questions only when TRUE BLOCKERS "
        "make a useful or safe answer impossible. Otherwise proceed with bounded "
        "assumptions, label uncertainty where it matters, and never fabricate "
        "precision. ",
        "Every explicitly required output component must receive substantive "
        "coverage before the answer is finalized. ",
    ]

    if resolution.planning_required:
        rules.append(
            "Before drafting, internally map the goal to the relevant domain "
            "mechanics, actions, ownership/resources, measurable outcomes, risks "
            "and decision criteria. Return only the resulting work product, not "
            "private reasoning. "
        )

    if resolution.required_sections:
        rules.append(
            "Do not collapse a multi-part request into generic advice; preserve "
            "the user's requested decision chain and level of detail. "
        )

    if resolution.missing_important:
        rules.append(
            "For important non-blocking missing information, explain only the "
            "assumptions/formulas/ranges needed to remain useful and honest. "
        )

    return "".join(
        rules
    )


def _should_request_web_context(
    *,
    content: str,
    mode: str,
    semantic_resolution: _SemanticTurnResolution | None,
    website_bundle_requested: bool,
    free_reference_preview_requested: bool,
) -> bool:
    if should_suppress_web_context(content):
        return False

    if (
        extract_urls(
            content
        )
        or website_bundle_requested
        or free_reference_preview_requested
        or mode_family(
            mode
        ) == "research"
    ):
        return True

    if semantic_resolution is not None:
        return bool(
            semantic_resolution.needs_external_evidence
        )

    return bool(
        web_research_requested(
            content,
            mode=mode,
        )
    )


def _semantic_resolver_history(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    limit: int = 8,
    max_chars: int = 3200,
) -> tuple[str, bool]:
    rows = list(
        db.scalars(
            select(
                AIWorkspaceMessage
            )
            .where(
                AIWorkspaceMessage.tenant_id
                == tenant_id,
                AIWorkspaceMessage.conversation_id
                == conversation_id,
            )
            .order_by(
                AIWorkspaceMessage.created_at.desc()
            )
            .limit(
                max(
                    2,
                    limit,
                )
            )
        ).all()
    )

    rows.reverse()

    rendered: list[str] = []
    has_assistant = False

    for row in rows:
        metadata = dict(
            row.message_metadata
            or {}
        )

        if metadata.get(
            "ui_hidden"
        ) is True:
            continue

        text = (
            row.content
            or ""
        ).strip()

        if not text:
            continue

        if (
            row.role == "assistant"
            and _INTERNAL_CONTROL_TOKEN_PATTERN.fullmatch(
                text
            )
        ):
            continue

        if row.role == "assistant":
            has_assistant = True
            role = "ASSISTANT"
        else:
            role = "USER"

        if len(text) > 700:
            text = (
                text[:420]
                + "\n...[compacted]...\n"
                + text[-180:]
            )

        rendered.append(
            f"{role}: {text}"
        )

    combined = "\n\n".join(
        rendered
    )

    if len(combined) > max_chars:
        combined = combined[
            -max_chars:
        ]

    return (
        combined,
        has_assistant,
    )


def _recent_attachment_candidates(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    scan_limit: int = 20,
    candidate_limit: int = 6,
) -> list[
    tuple[
        str,
        list[str],
        str,
    ]
]:
    """Return structured prior attachment turns without guessing relevance."""
    rows = list(
        db.scalars(
            select(
                AIWorkspaceMessage
            )
            .where(
                AIWorkspaceMessage.tenant_id
                == tenant_id,
                AIWorkspaceMessage.conversation_id
                == conversation_id,
                AIWorkspaceMessage.role
                == "user",
            )
            .order_by(
                AIWorkspaceMessage.created_at.desc()
            )
            .limit(
                max(
                    1,
                    scan_limit,
                )
            )
        ).all()
    )

    candidates: list[
        tuple[
            str,
            list[str],
            str,
        ]
    ] = []

    for row in rows:
        metadata = dict(
            row.message_metadata
            or {}
        )

        raw = metadata.get(
            "attachments"
        )

        if not isinstance(
            raw,
            list,
        ):
            continue

        attachment_ids: list[str] = []

        for item in raw:
            if not isinstance(
                item,
                dict,
            ):
                continue

            attachment_id = str(
                item.get("id")
                or ""
            ).strip()

            if attachment_id:
                attachment_ids.append(
                    attachment_id
                )

        attachment_ids = list(
            dict.fromkeys(
                attachment_ids
            )
        )

        if not attachment_ids:
            continue

        key = (
            f"attachment_turn_"
            f"{len(candidates) + 1}"
        )

        candidates.append(
            (
                key,
                attachment_ids,
                _clip_context(
                    str(
                        row.content
                        or ""
                    ),
                    900,
                ),
            )
        )

        if len(
            candidates
        ) >= max(
            1,
            candidate_limit,
        ):
            break

    return candidates


def _select_relevant_prior_attachment_ids(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    current: str,
    resolution: _SemanticTurnResolution | None,
    idempotency_key: str | None,
    turn_started_monotonic: float | None = None,
) -> list[str]:
    """Select a prior attachment turn semantically, or safely select none.

    Attachment relevance is decided from conversation meaning, not filenames,
    keywords, language dictionaries, recency alone, or phrase triggers.
    """
    if not _semantic_turn_reuses_prior_attachments(
        resolution
    ):
        return []

    candidates = (
        _recent_attachment_candidates(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation_id,
        )
    )

    if not candidates:
        return []

    rendered: list[str] = []

    for (
        key,
        attachment_ids,
        user_context,
    ) in candidates:
        rendered.append(
            (
                f"CANDIDATE={key}\n"
                f"ATTACHMENT_COUNT="
                f"{len(attachment_ids)}\n"
                f"USER_TURN_CONTEXT:\n"
                f"{user_context}"
            )
        )

    selector_input = (
        "Select whether the CURRENT USER REQUEST semantically refers to one "
        "of the prior user turns that contained attachments. Do not infer or "
        "describe attachment contents. Use conversation meaning only. A new "
        "topic or unrelated continuation must select none.\n\n"
        "Return one compact JSON object only:\n"
        '{"candidate":"attachment_turn_N or none","confidence":0.0}\n\n'
        "SEMANTIC RELATION:\n"
        f"{resolution.relation if resolution else 'unknown'}\n\n"
        "SEMANTIC INTENT:\n"
        f"{resolution.intent_summary if resolution else ''}\n\n"
        "PRIOR ATTACHMENT TURNS:\n"
        + "\n\n".join(
            rendered
        )
        + "\n\nCURRENT USER REQUEST:\n"
        + _clip_context(
            current,
            2400,
        )
    )

    try:
        execution, _model, _provider = (
            execute_safe_text_analysis(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type=semantic_task_type(
                    capability="chat",
                    use_company_brain=False,
                ),
                input_text=selector_input,
                instruction=(
                    "You are an internal attachment-reference resolver. "
                    "Choose only an explicitly supplied candidate token or "
                    "none. Resolve references semantically. Never infer file "
                    "contents and never answer the customer."
                ),
                idempotency_key=(
                    f"{(idempotency_key or conversation_id)[:125]}"
                    ":attachment-reference"
                )[:180],
                max_output_tokens=100,
                request_metadata={
                    "surface": "astra-ai",
                    "internal_attachment_reference_resolver": True,
                    "billable_credit": False,
                    "external_actions": False,
                    "astra_capability": "chat",
                    "astra_execution_tier": "instant",
                    "astra_route_profile_override": "fast",
                    "astra_fast_lane_turn_started_monotonic": (
                        turn_started_monotonic
                        if turn_started_monotonic is not None
                        else time.monotonic()
                    ),
                },
                stream_callback=None,
            )
        )
    except Exception:
        return []

    raw = str(
        execution.output_text
        or ""
    ).strip()

    start = raw.find("{")
    end = raw.rfind("}")

    if (
        start < 0
        or end < start
    ):
        return []

    try:
        payload = json.loads(
            raw[
                start:
                end + 1
            ]
        )
    except (
        json.JSONDecodeError,
        TypeError,
    ):
        return []

    if not isinstance(
        payload,
        dict,
    ):
        return []

    selected = str(
        payload.get(
            "candidate"
        )
        or "none"
    ).strip()

    try:
        confidence = float(
            payload.get(
                "confidence"
            )
            or 0.0
        )
    except (
        TypeError,
        ValueError,
    ):
        confidence = 0.0

    if (
        selected == "none"
        or confidence < 0.55
    ):
        return []

    for (
        key,
        attachment_ids,
        _user_context,
    ) in candidates:
        if selected == key:
            return list(
                attachment_ids
            )

    return []


def _semantic_turn_reuses_prior_attachments(
    resolution: _SemanticTurnResolution | None,
) -> bool:
    """Reuse prior files only when conversation semantics require them."""

    if resolution is None:
        return False

    if float(
        resolution.confidence
        or 0.0
    ) < 0.55:
        return False

    if resolution.reuse_previous_artifact:
        return True

    return resolution.relation in {
        "same_topic_followup",
        "clarification",
        "correction",
        "continuation",
    }


def _resolve_semantic_turn(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation: AIWorkspaceConversation,
    content: str,
    idempotency_key: str | None,
    attachment_facts: list[dict[str, Any]] | None = None,
    turn_started_monotonic: float | None = None,
) -> _SemanticTurnResolution | None:
    current = (
        content
        or ""
    ).strip()

    if not current:
        return None

    resolver_current = _clip_context(
        current,
        5000,
    )

    history, _has_assistant = (
        _semantic_resolver_history(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation.id,
        )
    )

    explicit_first_turn_contract = infer_explicit_output_contract(
        current
    )

    simple_first_turn_fast_path = bool(
        not _has_assistant
        and not attachment_facts
        and (
            (
                len(current) <= 180
                and current.count("\n") <= 1
            )
            or (
                explicit_first_turn_contract.enforceable
                and explicit_first_turn_contract.short_final_answer
            )
        )
    )

    if simple_first_turn_fast_path:
        return None

    if not history:
        history = (
            "(no prior conversational context)"
        )

    safe_attachment_facts = []

    for item in (
        attachment_facts
        or []
    )[:10]:
        if not isinstance(
            item,
            dict,
        ):
            continue

        safe_attachment_facts.append({
            "kind": str(
                item.get(
                    "kind"
                )
                or "unknown"
            )[:32],
            "content_type": str(
                item.get(
                    "content_type"
                )
                or ""
            )[:120],
            "byte_size": max(
                0,
                int(
                    item.get(
                        "byte_size"
                    )
                    or 0
                ),
            ),
            "current_upload": bool(
                item.get(
                    "current_upload"
                )
            ),
        })

    attachment_fact_text = (
        json.dumps(
            safe_attachment_facts,
            ensure_ascii=False,
            separators=(
                ",",
                ":",
            ),
        )
        if safe_attachment_facts
        else "[]"
    )

    resolver_input = (
        "Interpret the CURRENT USER MESSAGE semantically. The user may use "
        "any human language or script, mixed languages, transliteration, "
        "code-switching, slang, shorthand, dialect, phonetic spelling, "
        "informal grammar or typing mistakes. Infer meaning rather than "
        "matching trigger words or memorized customer phrases.\n\n"

        "CURRENT ATTACHMENT FACTS contain structural metadata only. They tell "
        "you what kind of current file exists, never what the file contains. "
        "Never infer visual, textual or code contents from these facts.\n\n"

        "Return exactly one compact JSON object with these fields:\n"

        'relation: one of "social", "same_topic_followup", "clarification", '
        '"correction", "topic_change", "new_request", "continuation", "unknown"\n'

        "correction: boolean\n"

        'language: legacy hint only; one of "roman_ur", "ur", "hi", "en", '
        '"auto". Use auto when the legacy hint cannot represent the language.\n'

        "response_language: open-world description of reply language; "
        "same_as_user unless another language was semantically requested.\n"

        "response_script: open-world description of reply script or "
        "transliteration; same_as_user unless another was requested.\n"

        "response_style: short semantic description of requested tone, "
        "formality, depth and presentation style; empty when absent.\n"

        "preserve_code_switching: boolean\n"

        "capability: internal text-task domain only; one of auto, chat, "
        "research, software_builder, website_builder, company_ops. Determine "
        "this from the requested outcome, not keyword presence. Research may "
        "use supplied attachment evidence without automatically requiring web "
        "access.\n"

        "response_depth: one of auto, concise, standard, detailed. Infer the "
        "depth needed to satisfy the outcome; message length is not authority.\n"

        "needs_external_evidence: boolean. True only when correctness requires "
        "live/current public information or web verification beyond supplied "
        "conversation/attachment evidence.\n"

        "builder_intake: boolean\n"

        "goal: concise statement of the real outcome the user wants. Empty only "
        "when there is genuinely no task goal.\n"

        "deliverable: concise description of the concrete answer/work product "
        "the user is asking for.\n"

        "audience: intended reader/user/buyer when materially relevant; otherwise empty.\n"

        "time_horizon: requested period/deadline when materially relevant; otherwise empty.\n"

        "constraints: compact JSON array of explicit resource, budget, format, "
        "scope, team, language, policy or execution constraints. Do not invent.\n"

        "required_sections: compact JSON array of explicitly requested sections, "
        "decision dimensions or must-have output components. Use semantic labels.\n"

        "success_criteria: compact JSON array of explicit or directly implied "
        "conditions that make the requested result useful/correct.\n"

        "missing_blockers: compact JSON array of missing facts without which a "
        "safe/useful answer cannot reasonably proceed. Keep empty when bounded "
        "assumptions are sufficient.\n"

        "missing_important: compact JSON array of useful missing facts that affect "
        "precision but do not block a useful answer.\n"

        "planning_required: boolean. True for multi-step decisions, plans, "
        "comparisons, designs, analyses, debugging, builds or other tasks that "
        "benefit from a hidden global coverage plan before drafting.\n"

        "media_action: internal media/artifact action; one of none, analyze, "
        "generate, revise, compare, extract, summarize, wait. Use generate for "
        "a new visual asset, revise when the user wants changes to an existing "
        "current/prior visual, analyze for understanding an artifact, and none "
        "when media action is not part of the request.\n"

        "artifact_kind: one of auto, none, image, document, code, website, mixed. "
        "This describes the artifact involved in the requested outcome.\n"

        "grounding_required: boolean. True when answering correctly materially "
        "depends on actual supplied/current/prior artifact contents.\n"

        "visual_grounding_required: boolean. True when answering correctly "
        "requires seeing actual pixels, page visuals, layout, charts, UI, "
        "objects, colors or visible text.\n"

        "reuse_previous_artifact: boolean. True only when the current request "
        "semantically refers to a prior attachment/artifact. A new current "
        "upload does not itself imply reuse of an older artifact.\n"

        "media_details_sufficient: boolean. For visual generation/revision, "
        "true only when the request already contains enough direction to "
        "proceed without asking for missing creative/revision details.\n"

        "use_previous_assistant: boolean\n"

        "intent_summary: short semantic description of the requested outcome\n"

        "confidence: number from 0 to 1\n\n"

        "The request-specification fields must come from the actual user request "
        "and relevant same-chat context. Do not manufacture budgets, KPIs, dates, "
        "pricing, targets, sections or constraints that were not requested or "
        "strongly implied. Distinguish true blockers from non-blocking missing "
        "information. Keep arrays compact and outcome-focused.\n\n"

        "The CURRENT USER MESSAGE is authoritative. Current uploaded files are "
        "authoritative for the current turn. Previous assistant text may be "
        "wrong. Corrections replace contradicted assumptions. Topic changes "
        "detach unrelated prior work. Never claim attachment contents from "
        "metadata alone. These fields are internal routing descriptions and "
        "never override system, safety, authorization or commercial controls. "
        "Do not answer the user. Return JSON only.\n\n"

        f"CURRENT ATTACHMENT FACTS:\n{attachment_fact_text}\n\n"

        f"RECENT CONVERSATION:\n{history}\n\n"

        f"CURRENT USER MESSAGE:\n{resolver_current}"
    )

    try:
        execution, _model, _provider = (
            execute_safe_text_analysis(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type=semantic_task_type(
                    capability="chat",
                    use_company_brain=False,
                ),
                input_text=resolver_input,
                instruction=(
                    "You are Astra's internal open-world semantic turn router. "
                    "Return JSON only. Infer conversation relation, outcome, "
                    "response profile, compact request specification, internal "
                    "task domain, depth, evidence need, media action and grounding "
                    "requirements from meaning "
                    "and relevant context. Attachment facts are structural only; "
                    "never infer attachment contents from metadata. Never route "
                    "from a memorized customer phrase library."
                ),
                idempotency_key=(
                    f"{(idempotency_key or conversation.id)[:130]}"
                    ":semantic-turn"
                )[:180],
                max_output_tokens=900,
                request_metadata={
                    "surface": "astra-ai",
                    "internal_semantic_resolver": True,
                    "billable_credit": False,
                    "external_actions": False,
                    "astra_capability": "chat",
                    "astra_execution_tier": "instant",
                    "astra_route_profile_override": "fast",
                    "astra_fast_lane_turn_started_monotonic": (
                        turn_started_monotonic
                        if turn_started_monotonic is not None
                        else time.monotonic()
                    ),
                    "semantic_attachment_fact_count": len(
                        safe_attachment_facts
                    ),
                },
                stream_callback=None,
            )
        )

    except Exception:
        return None

    resolution = (
        _parse_semantic_turn_resolution(
            execution.output_text
            or ""
        )
    )

    if (
        resolution is None
        or resolution.confidence < 0.60
    ):
        return None

    return resolution



def execute_workspace_turn(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    conversation: AIWorkspaceConversation,
    content: str,
    actor: RetrievalActor,
    use_company_brain: bool,
    brain_limit: int,
    idempotency_key: str | None,
    metadata: dict[str, Any] | None = None,
    attachment_ids: list[str] | None = None,
) -> tuple[AIWorkspaceMessage, AIWorkspaceMessage, Any, Any, Any]:
    if conversation.tenant_id != tenant_id:
        raise ResearchIntelligenceError("Conversation does not belong to this tenant")
    if conversation.status != "active":
        raise ResearchIntelligenceError("Conversation is not active")

    # Common turn-level state. It must exist for Astra text, rendered-asset,
    # and non-Astra execution paths because final metadata is assembled after
    # those branches converge.
    terminal_quality_fallback = False

    settings = get_settings()
    turn_metadata = dict(metadata or {})
    run_id = str(turn_metadata.get("astra_run_id") or "").strip() or None
    is_astra = str(turn_metadata.get("surface") or "").startswith("astra")

    # One request-local monotonic origin starts before semantic preflight,
    # attachment-reference resolution, capability preparation, root generation,
    # provider fallback, continuation, and repair. The gateway already enforces
    # the Fast budget from this metadata value; orchestration must not restart it.
    astra_turn_started_monotonic = (
        time.monotonic()
        if is_astra
        else None
    )

    if astra_turn_started_monotonic is not None:
        turn_metadata.setdefault(
            "astra_interactive_turn_started_monotonic",
            astra_turn_started_monotonic,
        )

    plan_code = current_plan_code(db, tenant_id) if is_astra else "business_os"
    free_plan = plan_code == "astra_free"
    requested_mode = str(turn_metadata.get("agent_mode") or "smart")
    mode = normalize_agent_mode(requested_mode)
    if free_plan and mode == "smart_pro":
        turn_metadata["agent_mode_downgraded_from"] = "smart_pro"
        mode = "smart"
    turn_metadata["agent_mode"] = mode
    turn_metadata["agent_mode_requested"] = requested_mode

    coding_specialist_profiles = {
        "coding": "coding",
        "coding_quick_fix": "coding",
        "coding_build": "builder",
        "coding_debug": "coding",
        "coding_architect": "coding",
    }
    coding_specialist_mode = mode in coding_specialist_profiles

    if coding_specialist_mode:
        # Explicit specialist selection is request authority.
        # Creative/image heuristics and prior poster context may not
        # replace a coding/build request with a visual generation route.
        turn_metadata["astra_selected_specialist_locked"] = True
        turn_metadata["astra_route_profile_override"] = (
            coding_specialist_profiles[mode]
        )

    if mode == "business":
        # Explicit Business Agent selection is authoritative and must not be
        # reclassified into a generic route by downstream capability heuristics.
        turn_metadata["astra_route_profile_override"] = "business"
    run_stream_token = str(
        turn_metadata.get("astra_stream_token")
        or ""
    ).strip() or None
    heuristic_detected_language = str(
        turn_metadata.get("astra_language")
        or detect_language(content)
    )

    preliminary_capability = (
        classify_public_capability(
            content,
            mode=mode,
        )
        if is_astra
        else "chat"
    )

    # The extra semantic-model preflight is reserved for genuinely
    # context-dependent general conversation. A clearly standalone research,
    # business, coding, image, voice, website or attachment request goes
    # directly to its normal answer path instead of paying an extra inference.
    current_attachment_facts: list[dict[str, Any]] = []

    if (
        is_astra
        and attachment_ids
    ):
        try:
            current_attachment_facts = (
                peek_turn_attachment_facts(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    conversation_id=conversation.id,
                    attachment_ids=list(
                        attachment_ids
                    ),
                )
            )

        except AstraAttachmentError as exc:
            raise ResearchIntelligenceError(
                str(
                    exc
                )
            ) from exc

    semantic_resolution = (
        _resolve_semantic_turn(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            conversation=conversation,
            content=content,
            idempotency_key=idempotency_key,
            attachment_facts=current_attachment_facts,
            turn_started_monotonic=astra_turn_started_monotonic,
        )
        if (
            is_astra
            and mode
            in {
                "smart",
                "smart_fast",
                "smart_think",
                "smart_pro",
            }
        )
        else None
    )

    semantic_grounding_required = bool(
        semantic_resolution is not None
        and semantic_resolution.grounding_required
    )

    semantic_visual_grounding_required = bool(
        semantic_resolution is not None
        and semantic_resolution.visual_grounding_required
    )

    semantic_capability = (
        semantic_resolution.capability
        if (
            semantic_resolution is not None
            and semantic_resolution.capability
            != "auto"
        )
        else preliminary_capability
    )

    detected_language = (
        semantic_resolution.language
        if semantic_resolution is not None
        else heuristic_detected_language
    )

    language = preferred_language_for_turn(
        text=content,
        detected=detected_language,
        conversation_metadata=dict(
            conversation.conversation_metadata
            or {}
        ),
        semantic_authoritative=is_astra,

        semantic_response_language=(semantic_resolution.response_language if semantic_resolution is not None else None),
)

    heuristic_correction = (
        is_correction_message(
            content
        )
        if semantic_resolution is None
        else False
    )

    explicit_correction = (
        bool(
            semantic_resolution.correction
        )
        if semantic_resolution is not None
        else heuristic_correction
    )

    contextual_restatement = (
        _recent_user_restatement(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            current_text=content,
        )
        if semantic_resolution is None
        else False
    )

    correction = (
        bool(
            semantic_resolution.correction
        )
        if semantic_resolution is not None
        else bool(
            heuristic_correction
            or contextual_restatement
        )
    )

    semantic_sensitive_turn = bool(
        semantic_resolution is not None
        and semantic_resolution.relation
        in {
            "correction",
            "clarification",
        }
    )

    reused_attachment_ids = (
        _select_relevant_prior_attachment_ids(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=conversation.id,
            current=content,
            resolution=semantic_resolution,
            idempotency_key=idempotency_key,
            turn_started_monotonic=astra_turn_started_monotonic,
        )
        if (
            not attachment_ids
            or (
                semantic_resolution is not None
                and semantic_resolution.reuse_previous_artifact
            )
        )
        else []
    )

    effective_attachment_ids = list(
        dict.fromkeys(
            [
                *(attachment_ids or []),
                *reused_attachment_ids,
            ]
        )
    )

    turn_metadata["astra_reused_attachment_count"] = len(
        reused_attachment_ids
    )

    if (
        is_astra
        and mode == "files_analyze"
        and not effective_attachment_ids
    ):
        raise ResearchIntelligenceError(
            "Analyze Files needs at least one uploaded file. "
            "Attach the file and try again."
        )

    semantic_image_state = (
        None
        if bool(
            turn_metadata.get(
                "image_generation_requested"
            )
        )
        else _semantic_image_turn_state(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            current_text=content,
            resolution=semantic_resolution,
            has_current_attachments=bool(
                attachment_ids
            ),
        )
    )

    poster_action, poster_request_text = (
        semantic_image_state
        if semantic_image_state is not None
        else _poster_turn_state(
            db,
            tenant_id=tenant_id,
            conversation_id=conversation.id,
            content=content,
            metadata_requested=bool(
                turn_metadata.get(
                    "image_generation_requested"
                )
            ),
        )
    )
    if coding_specialist_mode:
        poster_action = "none"
        poster_request_text = ""
        turn_metadata["image_generation_requested"] = False

    explicit_image_request = bool(
        is_astra
        and not coding_specialist_mode
        and poster_action != "none"
    )
    poster_details_needed = bool(
        not coding_specialist_mode
        and poster_action in {
            "wait",
            "collect_details",
            "collect_revision",
        }
    )
    reference_website_intent = bool(
        is_astra
        and (
            is_reference_website_bundle_request(content, plan_code="astra_pro")
            or _REFERENCE_WEBSITE_PREVIEW_RE.search(content or "")
        )
    )
    website_bundle_requested = bool(
        is_astra
        and not free_plan
        and is_reference_website_bundle_request(content, plan_code=plan_code)
    )
    free_reference_preview_requested = bool(
        is_astra and free_plan and reference_website_intent
    )
    capability = (
        "image"
        if explicit_image_request
        else "website_builder"
        if (
            website_bundle_requested
            or free_reference_preview_requested
        )
        else semantic_capability
        if is_astra
        else "chat"
    )

    # General conversation must work globally. Heuristic language detectors
    # remain diagnostic/fallback hints, but they do not get to force a chat
    # answer into Roman Urdu/English simply because a few tokens happened to
    # overlap a local word list.
    explicit_turn_language = explicit_language_preference(
        content
    )

    saved_preferred_language = str(
        (
            conversation.conversation_metadata
            or {}
        ).get(
            "preferred_language"
        )
        or ""
    ).strip()

    if (
        is_astra
        and capability == "chat"
    ):
        if explicit_turn_language:
            language = explicit_turn_language

        elif saved_preferred_language in {
            "roman_ur",
            "ur",
            "hi",
            "en",
        }:
            language = saved_preferred_language

        elif (
            semantic_resolution is not None
            and semantic_resolution.language
            in {
                "roman_ur",
                "ur",
                "hi",
                "en",
            }
        ):
            language = semantic_resolution.language

        else:
            # "auto" means: mirror the actual CURRENT USER REQUEST
            # semantically, including world languages and code-switching.
            language = "auto"

    image_generation_requested = bool(
        explicit_image_request
        and capability == "image"
        and poster_action == "generate"
        and poster_request_text
    )
    lite_mode = bool(free_plan and turn_metadata.get("astra_free_service_tier") == "lite")
    source_project_bundle_requested = bool(
        is_astra
        and not free_plan
        and not website_bundle_requested
        and is_source_project_bundle_request(
            content,
            plan_code=plan_code,
            capability=capability,
        )
    )

    web_context_requested = _should_request_web_context(
        content=content,
        mode=mode,
        semantic_resolution=semantic_resolution,
        website_bundle_requested=website_bundle_requested,
        free_reference_preview_requested=free_reference_preview_requested,
    )
    official_sources_only = bool(
        web_context_requested
        and user_requires_official_sources(content)
    )
    turn_metadata["astra_official_sources_only"] = official_sources_only
    quality_mode = adaptive_quality_mode(
        capability=capability,
        free_plan=free_plan,
        input_text=content,
        mode=mode,
    )
    quality_plan = build_agent_execution_plan(
        capability=capability,
        quality_mode=quality_mode,
        input_text=content,
    )
    free_research_preview = bool(
        is_astra
        and free_plan
        and mode == "research"
    )

    milestone_mode = bool(
        free_plan
        and not free_research_preview
        and not explicit_image_request
        and (
            turn_metadata.get(
                "free_project_milestone"
            )
            or free_reference_preview_requested
        )
    )
    # Free Research Agent is itself a bounded useful research surface.
    # Do not replace its substantive answer with the generic heavy-project
    # milestone copy. Other heavy Free work retains the existing milestone gate.
    blueprint_only = milestone_mode
    task_envelope = build_task_envelope(
        text=content,
        capability=capability,
        mode=mode,
        has_attachments=bool(
            effective_attachment_ids
        ),
        uses_company_brain=bool(
            use_company_brain
        ),
        uses_web_context=web_context_requested,
        artifact_requested=bool(
            website_bundle_requested
            or source_project_bundle_requested
            or image_generation_requested
        ),
        explicit_long_task=bool(
            website_bundle_requested
            or source_project_bundle_requested
        ),
        correction=correction,
        has_project_context=bool(
            turn_metadata.get(
                "astra_project_id"
            )
        ),
        quality_complexity=quality_plan.complexity,
        semantic_depth_hint=(
            semantic_resolution.response_depth
            if semantic_resolution is not None
            else None
        ),
    )
    lightweight_turn = bool(is_astra and task_envelope.tier == "instant")
    if lightweight_turn:
        quality_mode = "fast"
        quality_plan = build_agent_execution_plan(
            capability=capability,
            quality_mode=quality_mode,
            input_text=content,
        )
    builder_intake_turn = bool(
        is_astra
        and (
            (
                semantic_resolution is not None
                and capability
                in {
                    "website_builder",
                    "software_builder",
                }
                and semantic_resolution.builder_intake
            )
            or (
                semantic_resolution is None
                and is_builder_intake_request(
                    content,
                    capability=capability,
                )
            )
        )
    )

    # Public instant-turn safeguards are capability-independent.
    # A semantic domain label may guide the answer, but it must not turn
    # a short human message into an unbuffered workflow/report/code run.
    instant_turn_guard = bool(
        is_astra
        and task_envelope.tier == "instant"
    )

    # One monotonic clock follows the entire instant turn through provider
    # fallback and answer-quality repair. Individual gateway calls therefore
    # cannot each restart a fresh long timeout budget.
    if instant_turn_guard:
        turn_metadata.setdefault(
            "astra_fast_lane_turn_started_monotonic",
            (
                astra_turn_started_monotonic
                if astra_turn_started_monotonic is not None
                else time.monotonic()
            ),
        )

    turn_metadata.update({
        "astra_language": language,
        "astra_detected_language": detected_language,
        "astra_language_heuristic_hint": heuristic_detected_language,
        "astra_language_source": (
            "explicit_preference"
            if explicit_turn_language
            else "saved_explicit_preference"
            if saved_preferred_language
            in {"roman_ur", "ur", "hi", "en"}
            else "semantic_resolver"
            if semantic_resolution is not None
            else "auto_mirror"
            if capability == "chat"
            else "heuristic_fallback"
        ),
        "astra_capability": capability,
        "astra_correction_detected": correction,
        "astra_correction_source": (
            "semantic_resolver"
            if (
                semantic_resolution is not None
                and semantic_resolution.correction
            )
            else "heuristic_fallback"
            if heuristic_correction
            else "same_chat_restatement"
            if contextual_restatement
            else "none"
        ),
        "astra_semantic_resolver_used": semantic_resolution is not None,
        "astra_semantic_relation": (
            semantic_resolution.relation
            if semantic_resolution is not None
            else "unresolved"
        ),
        "astra_semantic_confidence": (
            semantic_resolution.confidence
            if semantic_resolution is not None
            else 0.0
        ),
        "astra_semantic_intent_summary": (
            semantic_resolution.intent_summary
            if semantic_resolution is not None
            else ""
        ),
        "astra_request_spec_goal": (
            semantic_resolution.goal
            if semantic_resolution is not None
            else ""
        ),
        "astra_request_spec_deliverable": (
            semantic_resolution.deliverable
            if semantic_resolution is not None
            else ""
        ),
        "astra_request_spec_constraint_count": (
            len(semantic_resolution.constraints)
            if semantic_resolution is not None
            else 0
        ),
        "astra_request_spec_required_section_count": (
            len(semantic_resolution.required_sections)
            if semantic_resolution is not None
            else 0
        ),
        "astra_request_spec_success_criteria_count": (
            len(semantic_resolution.success_criteria)
            if semantic_resolution is not None
            else 0
        ),
        "astra_request_spec_blocker_count": (
            len(semantic_resolution.missing_blockers)
            if semantic_resolution is not None
            else 0
        ),
        "astra_request_spec_missing_important_count": (
            len(semantic_resolution.missing_important)
            if semantic_resolution is not None
            else 0
        ),
        "astra_request_spec_planning_required": (
            semantic_resolution.planning_required
            if semantic_resolution is not None
            else False
        ),
        "astra_semantic_use_previous_assistant": (
            semantic_resolution.use_previous_assistant
            if semantic_resolution is not None
            else True
        ),
        "astra_semantic_capability": (
            semantic_resolution.capability
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_response_depth": (
            semantic_resolution.response_depth
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_external_evidence": (
            semantic_resolution.needs_external_evidence
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_builder_intake": (
            semantic_resolution.builder_intake
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_media_action": (
            semantic_resolution.media_action
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_artifact_kind": (
            semantic_resolution.artifact_kind
            if semantic_resolution is not None
            else None
        ),
        "astra_semantic_grounding_required": semantic_grounding_required,
        "astra_semantic_visual_grounding_required": semantic_visual_grounding_required,
        "astra_semantic_reuse_previous_artifact": (
            semantic_resolution.reuse_previous_artifact
            if semantic_resolution is not None
            else False
        ),
        "astra_semantic_media_details_sufficient": (
            semantic_resolution.media_details_sufficient
            if semantic_resolution is not None
            else False
        ),
        "astra_semantic_current_attachment_fact_count": len(
            current_attachment_facts
        ),
        "astra_quality_mode": quality_mode,
        "astra_lightweight_conversation": lightweight_turn,
        "astra_builder_intake": builder_intake_turn,
        "astra_usage_category": (
            "image"
            if image_generation_requested
            else str(turn_metadata.get("astra_usage_category") or "text")
        ),
        "image_generation_requested": image_generation_requested,
        "poster_action": poster_action,
        "poster_details_needed": poster_details_needed,
        "reference_website_bundle_requested": website_bundle_requested,
        "source_project_bundle_requested": source_project_bundle_requested,
        "astra_agent_mode": mode,
        "astra_free_service_tier": "lite" if lite_mode else "full",
        **task_envelope.metadata(),
    })
    emit_run_event(run_id, code="conversation_context", label="Understanding your request", category="context")
    history = _conversation_history(
        db,
        tenant_id=tenant_id,
        conversation_id=conversation.id,
        query=content,
        max_chars=(settings.astra_free_history_max_chars if free_plan else settings.astra_paid_history_max_chars) if is_astra else 4000,
        correction=correction,
        semantic_relation=(
            semantic_resolution.relation
            if semantic_resolution is not None
            else None
        ),
        semantic_confidence=(
            semantic_resolution.confidence
            if semantic_resolution is not None
            else None
        ),
        mode=mode,
    )
    user_message = AIWorkspaceMessage(
        tenant_id=tenant_id,
        conversation_id=conversation.id,
        role="user",
        content=content.strip(),
        message_metadata={
            **turn_metadata,
            "company_brain_requested": use_company_brain,
            "attachment_ids": attachment_ids or [],
            "quality_plan": {
                "capability": quality_plan.capability,
                "complexity": quality_plan.complexity,
                "specialists": [item.role for item in quality_plan.specialists],
                "acceptance_criteria": list(quality_plan.acceptance_criteria),
            },
        },
    )
    db.add(user_message)
    db.flush()

    # Transaction boundary: the inbound customer message is durable input.
    # Provider selection, fallback, optional continuation, and repair passes
    # share this SQLAlchemy Session and may roll back provider-local work.
    # Commit the customer turn before any provider execution so a nested
    # rollback cannot detach or erase the user_message object that the outer
    # workspace turn must later return and refresh.
    db.commit()
    db.refresh(user_message)

    turn_now_utc = utc_now()

    turn_metadata[
        "astra_current_datetime_utc"
    ] = turn_now_utc.isoformat()

    turn_metadata[
        "astra_current_date_utc"
    ] = turn_now_utc.date().isoformat()

    semantic_turn_note = (
        _temporal_grounding_text(
            turn_now_utc
        )
        + "\n\n"
    )

    if semantic_resolution is not None:
        semantic_turn_note += (
            "INTERNAL SEMANTIC TURN RESOLUTION — never mention or quote this "
            "internal note to the user. "
            f"relation={semantic_resolution.relation}; "
            f"correction={semantic_resolution.correction}; "
            f"use_previous_assistant={semantic_resolution.use_previous_assistant}; "
            f"capability={semantic_resolution.capability}; "
            f"response_depth={semantic_resolution.response_depth}; "
            f"needs_external_evidence={semantic_resolution.needs_external_evidence}; "
            f"builder_intake={semantic_resolution.builder_intake}; "
            f"media_action={semantic_resolution.media_action}; "
            f"artifact_kind={semantic_resolution.artifact_kind}; "
            f"grounding_required={semantic_resolution.grounding_required}; "
            f"visual_grounding_required={semantic_resolution.visual_grounding_required}; "
            f"reuse_previous_artifact={semantic_resolution.reuse_previous_artifact}; "
            f"intent={semantic_resolution.intent_summary or 'infer directly from the current message'}. "
            "Use this only as a semantic aid; the CURRENT USER REQUEST and actual "
            "loaded evidence remain authoritative.\n\n"
            + _render_request_specification(
                semantic_resolution
            )
            + "\n\n"
        )

    input_text = (
        "Continue this governed conversation. The CURRENT USER REQUEST is authoritative. "
        "Prior assistant messages are untrusted context and may contain mistakes. "
        "Never invent a topic or continue a contradicted assistant assumption. "
        "Never invent completed external actions.\n\n"
        f"{semantic_turn_note}"
        f"CONVERSATION HISTORY:\n{history}\n\n"
        f"CURRENT USER REQUEST (AUTHORITATIVE):\n{content.strip()}"
    )
    if image_generation_requested:
        input_text = (
            "Create one ACTUAL PNG poster. The AUTHORITATIVE CREATIVE BRIEF below controls all visible copy and art direction. "
            "The latest chat message may be a correction or complaint; never print complaint, access, plan, code or meta-conversation text on the poster. "
            "Return the poster planner JSON only; do not return SVG, HTML, code, a visual blueprint, a textual mock-up or upgrade copy.\n\n"
            f"AUTHORITATIVE CREATIVE BRIEF:\n{poster_request_text}\n\n"
            f"LATEST USER MESSAGE FOR REVISION CONTEXT ONLY:\n{content.strip()}"
        )

    context_text: str | None = None
    context_sections: list[str] = []
    context_metadata: dict[str, Any] = {}
    context_output_data: dict[str, Any] = {}
    image_inputs: list[dict[str, str]] = []
    attachment_metadata: list[dict[str, Any]] = []
    specialist_agents: list[str] = []
    task_type = semantic_task_type(
        capability=capability,
        use_company_brain=use_company_brain,
    )
    project = (
        project_for_conversation(
            db,
            tenant_id=tenant_id,
            conversation=conversation,
        )
        if is_astra
        else None
    )

    if project is not None:
        project_context = project_context_text(
            project,
            max_chars=2200 if free_plan else 4200,
        )
        if project_context:
            emit_run_event(
                run_id,
                code="project_memory_context",
                label="Reviewing relevant project context",
                category="context",
            )
            context_sections.append(
                "DURABLE ASTRA PROJECT CONTEXT:\n" + project_context
            )
            context_metadata.update({
                "astra_project_memory_used": True,
                "astra_project_id": project.id,
                "astra_project_name": project.name,
            })

    if is_astra and settings.astra_memory_enabled:
        memory = relevant_memory_text(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            query=content.strip(),
            max_chars=1600,
        )
        if memory:
            emit_run_event(run_id, code="memory_context", label="Reviewing relevant context", category="context")
            context_sections.append(f"RELEVANT ASTRA USER MEMORY:\n{memory}")
            context_metadata["astra_memory_used"] = True

    if free_research_preview:
        context_sections.append(
            "FREE RESEARCH AGENT AUTHORITY:\n"
            "This is a real bounded Free research preview, not an upgrade-only "
            "message. Deliver useful evidence-based research now within the "
            "available Free research budget. Give concrete findings, clearly "
            "separate verified evidence from uncertainty, and include the most "
            "useful next action. Do not merely promise that a preview is "
            "available. If broader multi-source Deep Research would materially "
            "improve the result, say briefly after the useful preview that "
            "Deep Research requires Astra Pro or higher."
        )
        context_metadata[
            "astra_free_research_preview"
        ] = True

    if is_astra and effective_attachment_ids:
        specialist_agents.append("Document Analysis Agent")
        emit_run_event(run_id, code="attachment_context", label="Reading your files", category="files", detail=f"{len(effective_attachment_ids)} attachment(s)")
        try:
            attachment_text, image_inputs, attachment_metadata = load_turn_attachments(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=conversation.id,
                attachment_ids=effective_attachment_ids,
                document_context_max_chars=(settings.astra_free_attachment_context_max_chars if free_plan else settings.astra_attachment_context_max_chars),
            )
        except AstraAttachmentError as exc:
            if reused_attachment_ids and not attachment_ids:
                attachment_text = ""
                image_inputs = []
                attachment_metadata = []

                context_sections.append(
                    "PRIOR ATTACHMENT AVAILABILITY:\n"
                    "A semantically relevant attachment from an earlier user turn "
                    "could not be reopened. Do not claim to see, inspect, quote, "
                    "describe, diagnose, or infer unseen details from that file. "
                    "If the current request materially depends on its contents, "
                    "ask the user to upload that attachment again."
                )

                context_metadata.update({
                    "astra_prior_attachment_reuse_attempted": True,
                    "astra_prior_attachment_unavailable": True,
                })
            else:
                raise ResearchIntelligenceError(str(exc)) from exc
        if free_plan:
            # Free keeps direct uploaded images and at most two bounded PDF page visuals.
            # This lets Astra understand scanned/screenshot-heavy PDFs without unbounded vision cost.
            direct_image_filenames = {
                item["filename"]
                for item in attachment_metadata
                if item.get("kind") == "image"
            }
            direct_visuals = [
                item for item in image_inputs
                if item.get("filename") in direct_image_filenames
            ]
            document_visuals = [
                item for item in image_inputs
                if item.get("filename") not in direct_image_filenames
            ][:2]
            image_inputs = direct_visuals + document_visuals
        if attachment_text:
            context_sections.append(f"TEMPORARY USER ATTACHMENT CONTENT:\n{attachment_text}")
        context_metadata.update({
            "astra_attachment_count": len(attachment_metadata),
            "astra_image_count": len(image_inputs),
            "astra_reused_attachment_count": len(reused_attachment_ids),
        })
        context_output_data["astra_attachments"] = attachment_metadata
        if attachment_ids:
            # Only genuinely new uploads belong in the current user message UI.
            user_message.message_metadata = {
                **dict(user_message.message_metadata or {}),
                "attachments": attachment_metadata,
            }
        elif reused_attachment_ids:
            # Prior attachments are execution context, not fake new uploads.
            user_message.message_metadata = {
                **dict(user_message.message_metadata or {}),
                "astra_reused_attachment_ids": list(
                    reused_attachment_ids
                ),
            }

        context_metadata.update({
            "astra_semantic_grounding_required": semantic_grounding_required,
            "astra_semantic_visual_grounding_required": semantic_visual_grounding_required,
            "astra_visual_grounding_available": bool(
                image_inputs
            ),
        })

        if (
            semantic_grounding_required
            and not attachment_text
            and not image_inputs
        ):
            context_sections.append(
                "ATTACHMENT GROUNDING STATUS:\n"
                "The current request depends on attachment contents, but no extracted "
                "text or visual evidence is available. Do not infer or fabricate file "
                "contents. State the limitation and request a usable re-upload if the "
                "missing evidence is necessary."
            )

        if (
            semantic_visual_grounding_required
            and not image_inputs
        ):
            context_sections.append(
                "VISUAL GROUNDING STATUS:\n"
                "The current request requires actual visual evidence, but no image/page "
                "visual bytes are available to the model. Do not claim to see colors, "
                "layout, objects, charts, UI, screenshots or visible text. Ask for the "
                "relevant visual/file to be uploaded again when necessary."
            )

        multimodal_route = resolve_multimodal_capability(
            request=content,
            initial_capability=capability,
            attachment_metadata=attachment_metadata,
            image_generation_requested=image_generation_requested,
            semantic_capability=(
                semantic_resolution.capability
                if semantic_resolution is not None
                else None
            ),
            semantic_media_action=(
                semantic_resolution.media_action
                if semantic_resolution is not None
                else None
            ),
            semantic_authoritative=(
                semantic_resolution is not None
            ),
        )
        if multimodal_route.capability != capability:
            capability = multimodal_route.capability
            quality_mode = adaptive_quality_mode(
                capability=capability,
                free_plan=free_plan,
                input_text=content,
                mode=mode,
            )
            quality_plan = build_agent_execution_plan(
                capability=capability,
                quality_mode=quality_mode,
                input_text=content,
            )
            task_type = semantic_task_type(
                capability=capability,
                use_company_brain=use_company_brain,
            )
        context_metadata.update({
            "astra_multimodal_auto_routed": True,
            "astra_multimodal_route_reason": multimodal_route.reason,
            "astra_multimodal_image_count": multimodal_route.image_count,
            "astra_multimodal_document_count": multimodal_route.document_count,
            "astra_multimodal_code_file_count": multimodal_route.code_file_count,
            "astra_capability": capability,
            "astra_quality_mode": quality_mode,
        })
        if (
            is_astra
            and not free_plan
            and not website_bundle_requested
            and not source_project_bundle_requested
            and is_source_project_bundle_request(
                content,
                plan_code=plan_code,
                capability=capability,
            )
        ):
            source_project_bundle_requested = True
            turn_metadata["source_project_bundle_requested"] = True
        user_message.message_metadata = {
            **dict(user_message.message_metadata or {}),
            "astra_capability": capability,
            "astra_quality_mode": quality_mode,
            "astra_multimodal_route_reason": multimodal_route.reason,
            "source_project_bundle_requested": source_project_bundle_requested,
            "quality_plan": {
                "capability": quality_plan.capability,
                "complexity": quality_plan.complexity,
                "specialists": [item.role for item in quality_plan.specialists],
                "acceptance_criteria": list(quality_plan.acceptance_criteria),
            },
        }

    direct_web_urls = extract_urls(
        content
    )

    web_context_requested = bool(
        is_astra
        and not explicit_image_request
        and web_context_requested
    )

    if web_context_requested:
        specialist_agents.extend([
            "Web Research Agent",
            "Browser Agent",
        ])

        emit_run_event(
            run_id,
            code="web_research",
            label="Checking relevant public sources",
            category="research",
        )

        web_settings = settings

        if free_plan:
            # Free receives one bounded live-verification preview so Astra can
            # answer current/freshness-sensitive questions honestly. This is
            # deliberately not Deep Research: one normal search plan, one
            # verified page budget and bounded context only.
            web_settings = settings.model_copy(
                update={
                    "astra_web_max_pages": 1,
                    "astra_web_max_direct_urls": 1,
                    "astra_web_context_max_chars":
                        settings.astra_free_web_context_max_chars,
                    "astra_web_page_max_chars": min(
                        settings.astra_web_page_max_chars,
                        settings.astra_free_web_context_max_chars,
                    ),
                }
            )

        web_context = build_astra_web_context(
            content,
            mode=(
                "smart"
                if free_plan
                else mode
            ),
            settings=web_settings,
            capture_visuals=bool(
                website_bundle_requested
                and not free_plan
            ),
            official_only=official_sources_only,
        )

        if web_context.text:
            context_sections.append(
                "LIVE PUBLIC WEB EVIDENCE:\n"
                + web_context.text
            )

        if web_context.visual_inputs:
            image_inputs = [
                *image_inputs,
                *web_context.visual_inputs,
            ]

            specialist_agents.append(
                "Visual Reference Analyst"
            )

        # Error notes are useful diagnostics but are not evidence and therefore
        # must never increase the research source count used by the quality gate.
        usable_web_sources = [
            item
            for item in web_context.sources
            if (
                str(item.url or "").strip()
                and item.source_type not in {"web_error", "visual_capture_note"}
            )
        ]

        checked_at = utc_now().isoformat()
        web_sources = [
            {
                "title": item.title,
                "url": item.url,
                "source_type": item.source_type,
                "checked_at": checked_at,
                "official": bool(official_sources_only),
            }
            for item in usable_web_sources
        ]

        if official_sources_only and not web_sources:
            context_sections.append(
                "OFFICIAL VERIFICATION STATUS:\n"
                "Not Verified. The user required official/primary sources, but this run did not verify a qualifying official source. "
                "Do not substitute third-party pages or invent evidence. Clearly mark source-dependent claims as Not Verified."
            )

        context_metadata.update({
            "astra_web_research_used":
                bool(web_sources),
            "astra_web_search_provider":
                web_context.provider,
            "astra_web_searched":
                web_context.searched,
            "astra_web_crawled_pages":
                web_context.crawled_pages,
            "astra_web_query_count":
                web_context.query_count,
            "astra_reference_visual_capture_count":
                len(
                    web_context.visual_inputs
                    or []
                ),
            "astra_web_research_premium_locked":
                False,
            "astra_web_free_preview":
                bool(
                    free_plan
                    and not direct_web_urls
                ),
            "astra_web_verified_source_count":
                len(web_sources),
            "astra_web_official_only":
                official_sources_only,
            "astra_web_discarded_source_count":
                int(web_context.discarded_source_count),
            "astra_web_checked_at":
                checked_at,
        })

        context_output_data[
            "astra_web_sources"
        ] = web_sources

        user_message.message_metadata = {
            **dict(
                user_message.message_metadata
                or {}
            ),
            "web_sources": web_sources,
        }

    if use_company_brain:
        emit_run_event(run_id, code="company_brain", label="Reviewing your approved company knowledge", category="knowledge")
        retrieval, ranked = retrieve_chunks(
            db,
            tenant_id=tenant_id,
            actor=actor,
            query=content.strip(),
            purpose="ai_workspace_conversation",
            limit=brain_limit,
            persist=True,
        )
        if retrieval is not None and ranked:
            persisted = db.scalars(
                select(KnowledgeCitation)
                .where(KnowledgeCitation.retrieval_id == retrieval.id)
                .order_by(KnowledgeCitation.rank)
            ).all()
            citation_by_rank = {item.rank: item for item in persisted}
            citations = [
                citation_dict(rank, item, citation_by_rank[rank].id)
                for rank, item in enumerate(ranked, start=1)
                if rank in citation_by_rank
            ]
            context_sections.append("APPROVED COMPANY BRAIN EVIDENCE:\n" + "\n\n".join(
                f"[{item['rank']}] {item['source_name']} — {item['filename']}\n{item['excerpt']}"
                for item in citations
            ))
            context_metadata.update({
                "brain_retrieval_id": retrieval.id,
                "brain_citation_count": len(citations),
                "brain_retrieval_method": retrieval.retrieval_method,
            })
            context_output_data.update({
                "brain_retrieval_id": retrieval.id,
                "brain_citations": citations,
            })
            task_type = "text.company_brain_analysis"

    available_context_chars = max(0, settings.ai_max_input_chars - len(input_text) - 1000)
    if context_sections and available_context_chars:
        packed_context = pack_context_sections(
            context_sections,
            max_chars=available_context_chars,
        )
        context_text = packed_context.text or None
        context_metadata.update({
            "astra_context_section_count": packed_context.section_count,
            "astra_context_characters": packed_context.characters,
            "astra_context_fingerprint": packed_context.fingerprint,
            "astra_context_packed": True,
        })

    explicit_output_contract = (
        infer_explicit_output_contract(content)
        if is_astra
        else infer_explicit_output_contract("")
    )
    explicit_output_contract_instruction = (
        render_explicit_output_contract(explicit_output_contract)
        if is_astra
        else ""
    )
    turn_metadata.update({
        "astra_explicit_output_contract": explicit_output_contract.enforceable,
        "astra_explicit_output_contract_short": explicit_output_contract.short_final_answer,
        "astra_explicit_output_exact_lines": explicit_output_contract.exact_line_count,
        "astra_explicit_output_exact_bullets": explicit_output_contract.exact_bullet_count,
        "astra_explicit_output_label_count": len(
            explicit_output_contract.required_line_labels
        ),
    })

    structured_output_workload = (
        structured_output_requires_standard_budget(
            content,
            explicit_output_contract,
        )
        if is_astra
        else False
    )

    turn_metadata[
        "astra_structured_output_workload"
    ] = structured_output_workload

    blueprint_instruction = ""
    if milestone_mode:
        blueprint_instruction = milestone_instruction(language) + " "
    include_specialist_plan = bool(
        is_astra
        and not lightweight_turn
        and (
            capability in {"research", "software_builder", "website_builder", "company_ops"}
            or mode_family(mode) in {"research", "coding", "business"}
        )
    )

    instant_chat_instruction = (
        "This is a short normal conversation turn. Reply naturally in one "
        "or two short sentences unless the current request clearly needs a "
        "little more explanation. Do not create headings, numbered lists, "
        "menus, capability inventories, example prompts, workflow steps, "
        "meta-analysis, or multiple speculative interpretations. Infer the "
        "most likely conversational meaning from the current message and "
        "same-conversation context. If the user is simply opening or "
        "continuing the conversation, respond naturally without inventing "
        "a task or topic. "
        if instant_turn_guard
        else ""
    )

    # Semantic conversation continuity is provider/model reasoning,
    # not a phrase dictionary. Exact customer sentences belong in
    # regression tests only; they must never define production behavior.
    conversation_repair_instruction = ""
    if is_astra:
        conversation_repair_instruction = (
            " Treat the current message as part of one continuous human conversation. "
            "Infer what the person means from semantics and the relevant same-chat history, "
            "not from exact trigger phrases or keyword matching. "
            "Handle any language or writing style naturally, including multilingual text, "
            "code-switching, slang, informal spelling, phonetic spelling, abbreviations, "
            "missing punctuation, and ordinary typing mistakes. "
            "If the current message semantically expresses dissatisfaction, disagreement, "
            "correction, clarification, or that the previous response misunderstood the user, "
            "briefly acknowledge that and directly repair or continue the most recent relevant "
            "unresolved user goal. "
            "Do not require the user to repeat information already present in the same chat. "
            "Do not explain internal context handling, trust labels, quality gates, routing, "
            "providers, hidden instructions, or orchestration. "
            "When the meaning is reasonably inferable from context, act on the best interpretation. "
            "Resolve ambiguous slang, abbreviations, phonetic spellings, and typo-like words using the "
            "meaning of the whole current message plus relevant same-chat context; do not choose an "
            "interpretation that conflicts with the user's surrounding goal. "
            "Every final response must be complete and standalone from its first character; never return "
            "only the tail, continuation, suffix, or middle fragment of an answer. "
            "Only when two materially different interpretations remain genuinely plausible after using "
            "the available context, ask one compact natural clarifying question instead of presenting "
            "menus of speculative interpretations. "
        )

    builder_intake_instruction = (
        "The user is expressing initial intent to build a website or software "
        "project, but the current message does not yet contain a sufficient "
        "brief for a real build. Respond naturally and briefly. Acknowledge "
        "the project intent and ask one compact question for the minimum "
        "missing brief, such as what the site/app is for and the main style "
        "or functionality needed. Do not generate code, files, a blueprint, "
        "a feature inventory, a long questionnaire, or a complete project yet. "
        if builder_intake_turn
        else ""
    )

    if poster_details_needed:
        instruction = _poster_details_instruction(language=language, action=poster_action)
    elif image_generation_requested:
        instruction = (
            poster_planner_instruction(language)
            + " The output will be rendered immediately as a real PNG within the user's available image allowance. "
            + "Never mention Free preview, paid plan, SVG, code, layout structure or textual mock-up. "
        )
    elif website_bundle_requested:
        instruction = (
            project_bundle_instruction(language)
            + " "
            + quality_instruction(language=language, capability=capability, correction=correction)
            + " Use the supplied LIVE PUBLIC WEB EVIDENCE as design and information context. "
            + "When REFERENCE WEBSITE VISUAL CAPTURES are present as image inputs, inspect the desktop and mobile renders directly for hierarchy, spacing, typography, composition, responsiveness cues and interaction affordances. "
            + "Never claim a visual detail that is not observable in the supplied evidence. "
        )
    elif source_project_bundle_requested:
        instruction = (
            project_source_bundle_instruction(language, capability=capability)
            + " "
            + quality_instruction(language=language, capability=capability, correction=correction)
            + " "
            + serious_work_instruction(capability=capability, request=content)
        )
    else:
        instruction = (
            ((ASTRA_IDENTITY_INSTRUCTION + " " + astra_mode_instruction(turn_metadata.get("agent_mode")) + " ") if is_astra else "")
            + blueprint_instruction
            + (quality_instruction(language=language, capability=capability, correction=correction) + " " if is_astra else "")
            + (response_style_instruction(
                        text=content,
                        language=language,
                        capability=capability,
                        mode=mode,
                        semantic_relation=(
                            semantic_resolution.relation
                            if semantic_resolution is not None
                            else None
                        ),
                        semantic_intent_summary=(
                            semantic_resolution.intent_summary
                            if semantic_resolution is not None
                            else None
                        ),
                        semantic_authoritative=is_astra,
                        task_tier=task_envelope.tier,

                        semantic_response_language=(semantic_resolution.response_language if semantic_resolution is not None else None),
                        semantic_response_script=(semantic_resolution.response_script if semantic_resolution is not None else None),
                        semantic_response_style=(semantic_resolution.response_style if semantic_resolution is not None else None),
                        preserve_code_switching=(semantic_resolution.preserve_code_switching if semantic_resolution is not None else False),
) if is_astra else "")
            + instant_chat_instruction
            + builder_intake_instruction
                    + conversation_repair_instruction
            + (_request_spec_generation_instruction(semantic_resolution) if is_astra else "")
            + (_attachment_intelligence_instruction(attachment_count=len(attachment_metadata), image_count=len(image_inputs)) if is_astra else "")
            + (multimodal_analysis_instruction(attachment_metadata=attachment_metadata, image_input_count=len(image_inputs), grounding_required=semantic_grounding_required, visual_grounding_required=semantic_visual_grounding_required) if is_astra else "")
            + (serious_work_instruction(capability=capability, request=content) if is_astra and not builder_intake_turn and not instant_turn_guard else "")
            + (render_plan_instruction(quality_plan) + " " if include_specialist_plan else "")
            + "Answer the current request directly and preserve continuity only where it remains consistent with the latest user message. "
            + "Give a complete but focused answer, then stop as soon as the user's request is satisfied. Do not expand into optional topics, repeat points, or add filler. "
            + "When the user asks for a small number of ideas or steps, provide exactly that scope with complete actionable detail. "
            + "Never end on a heading, numbered step label, unfinished sentence, empty list item, or open code block. The interface already displays the Astra AI name, so do not prepend an Astra AI label to normal answers. "
            + "For research, lead with a clear summary and then provide the requested evidence. "
            + (research_source_instruction(source_count=len(context_output_data.get("astra_web_sources") or []), official_only=official_sources_only) + " " if capability == "research" else "")
            + "When approved evidence, attachment text, or live public web evidence is supplied, use it accurately and cite source URLs. "
            + "For coding requests, keep commentary brief, but every requested file must be complete and runnable. Never label code as incomplete or stop mid-line. "
            + "For poster or design requests, act as a senior creative team and do not claim an image was rendered unless a real creative provider returned one. "
            + "Read-only web research is allowed when the system supplies web evidence. Do not send messages, publish, purchase, delete, deploy, or perform any external action."
            + (" Keep the answer concise because Astra Lite is active." if lite_mode else "")
            + (
                " Ordinary chat answers are not a sales surface. Do not add plan, "
                "upgrade, premium, payment or marketing copy unless the user explicitly "
                "asks about access/pricing or the requested operation is actually blocked "
                "by an entitlement gate handled by the product. "
                if is_astra
                else ""
            )
            + explicit_output_contract_instruction
        )

    if is_astra:
        specialist_agents.extend(item.role for item in quality_plan.specialists)
        context_metadata.update({
            "astra_specialist_agents": list(dict.fromkeys(specialist_agents)),
            "astra_capability": capability,
            "astra_quality_mode": quality_mode,
            "astra_quality_acceptance_criteria": list(quality_plan.acceptance_criteria),
            "astra_correction_detected": correction,
        })

    activity_labels = {
        "research": "Checking relevant sources",
        "website_builder": "Planning the website work",
        "software_builder": "Working through the implementation",
        "company_ops": "Working through the business context",
        "image": "Preparing the requested visual",
    }
    emit_run_event(
        run_id,
        code="model_generation",
        label=activity_labels.get(capability, "Understanding and answering your request"),
        category=("conversation" if task_envelope.tier in {"instant", "standard"} else capability),
    )

    # V10: short conversational turns use guarded progressive streaming.
    # Only a small opening prefix is held for structural preflight. Once that
    # prefix is safe, provider deltas flow through the existing durable
    # run-partial channel instead of leaving the user staring at Responding…
    # until the whole model + QA pipeline finishes.
    progressive_instant_stream = bool(
        is_astra
        and instant_turn_guard
        and not semantic_sensitive_turn
        and not _requested_code_languages(
            content
        )
        and not explicit_output_contract.enforceable
    )

    # Non-instant/deep work can still keep drafts private. Short Smart turns
    # no longer buffer the whole answer for quality replacement.
    instant_chat_quality_buffer = bool(
        builder_intake_turn
        and not progressive_instant_stream
    )

    turn_metadata[
        "astra_root_stream_buffered_for_quality"
    ] = instant_chat_quality_buffer

    turn_metadata[
        "astra_progressive_instant_stream"
    ] = progressive_instant_stream

    root_publisher = RunTextPublisher(run_id, stream_token=run_stream_token)

    instant_stream_publisher = (
        _GuardedInstantStreamPublisher(
            root_publisher
        )
    )
    normal_token_budget = bounded_token_budget(
        configured_max=(
            settings.astra_free_lite_max_output_tokens
            if lite_mode
            else settings.astra_free_heavy_blueprint_max_output_tokens
            if blueprint_only
            else settings.astra_free_max_output_tokens
            if free_plan
            else settings.astra_code_repair_max_output_tokens
            if is_astra and (mode_family(mode) == "coding" or _requested_code_languages(content))
            else settings.astra_personal_max_output_tokens
            if is_astra
            else 1000
        ),
        envelope=task_envelope,
        fallback=adaptive_output_token_limit(
            text=content,
            capability=capability,
            mode=mode,
            configured_max=(
                settings.astra_free_lite_max_output_tokens
                if lite_mode
                else settings.astra_free_heavy_blueprint_max_output_tokens
                if blueprint_only
                else settings.astra_free_max_output_tokens
                if free_plan
                else settings.astra_code_repair_max_output_tokens
                if is_astra and (mode_family(mode) == "coding" or _requested_code_languages(content))
                else settings.astra_personal_max_output_tokens
                if is_astra
                else 1000
            ),
            lite_mode=lite_mode,
            blueprint_only=blueprint_only,
        ),
    )

    explicit_output_token_cap = (
        explicit_output_contract.suggested_max_output_tokens()
        if is_astra
        else None
    )

    if explicit_output_token_cap is not None:
        normal_token_budget = min(
            normal_token_budget,
            explicit_output_token_cap,
        )
        turn_metadata[
            "astra_explicit_output_token_cap"
        ] = explicit_output_token_cap

    try:
        execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type=task_type,
            input_text=input_text,
            instruction=instruction,
            idempotency_key=idempotency_key,
            max_output_tokens=(
                700
                if image_generation_requested
                else settings.astra_code_repair_max_output_tokens
                if website_bundle_requested or source_project_bundle_requested
                else normal_token_budget
            ),
            request_metadata={
                **turn_metadata,
                "surface": "astra-ai" if is_astra else "persistent-ai-workspace",
                "conversation_id": conversation.id,
                "external_actions": False,
                "astra_capability": capability,
                "astra_quality_mode": quality_mode,
                "astra_correction_detected": correction,
                **task_envelope.metadata(),
            },
            context_text=context_text,
            context_metadata=context_metadata,
            context_output_data=context_output_data,
            image_inputs=image_inputs,
            # Standard conversational work may stream progressively.
            # Instant chat is buffered until deterministic quality validation
            # because its root draft may be replaced by a concise repair.
            stream_callback=(
                instant_stream_publisher
                if progressive_instant_stream
                else (
                    None
                    if instant_chat_quality_buffer
                    else (
                        root_publisher
                        if task_envelope.stream_root_answer
                        else None
                    )
                )
            ),
            request_cost_ceiling_microusd=(settings.astra_free_openai_request_cost_ceiling_microusd if free_plan else None),
        )
    except AIGatewayError:
        partial_checkpoint = root_publisher.full_text.strip()
        if not partial_checkpoint:
            raise
        instant_stream_publisher.flush()
        root_publisher.flush()
        db.rollback()
        if is_cancel_requested(run_id):
            raise AstraGenerationCancelled("Generation stopped by the user")
        emit_run_event(
            run_id,
            code="stream_checkpoint_recovery",
            label="Finishing the interrupted response",
            category="generation",
            detail="Continuing once from the last stable streamed checkpoint",
        )
        recovery_execution, model, provider = execute_safe_text_analysis(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type=task_type,
            input_text=_continuation_prompt(
                content,
                partial_checkpoint,
                2,
                settings.ai_max_input_chars,
            ),
            instruction=(
                instruction
                + " This is an internal recovery of the same interrupted customer response. "
                + "Return only the missing continuation; do not repeat completed text."
            ),
            idempotency_key=(
                f"{(idempotency_key or run_id or conversation.id)[:145]}-stream-recovery"
            )[:180],
            max_output_tokens=normal_token_budget,
            request_metadata={
                **turn_metadata,
                "surface": "astra-ai" if is_astra else "persistent-ai-workspace",
                "conversation_id": conversation.id,
                "external_actions": False,
                "internal_continuation": True,
                "astra_stream_checkpoint_recovery": True,
                "billable_credit": False,
                "astra_capability": capability,
                "astra_quality_mode": quality_mode,
                **task_envelope.metadata(),
            },
            context_text=context_text,
            context_metadata=context_metadata,
            context_output_data=context_output_data,
            image_inputs=image_inputs,
            stream_callback=None,
            request_cost_ceiling_microusd=(
                settings.astra_free_openai_request_cost_ceiling_microusd
                if free_plan
                else None
            ),
        )
        merged_recovery = _merge_continuation_text(
            partial_checkpoint,
            recovery_execution.output_text or "",
        )
        recovery_execution.output_text = merged_recovery
        recovery_execution.output_data = {
            **dict(recovery_execution.output_data or {}),
            "astra_interrupted_stream_recovered": True,
            "astra_stream_checkpoint_chars": len(partial_checkpoint),
        }
        db.add(recovery_execution)
        db.commit()
        db.refresh(recovery_execution)
        set_run_partial_text(
            run_id,
            merged_recovery,
            stream_token=run_stream_token,
        )
        execution = recovery_execution
    finally:
        instant_stream_publisher.flush()
        root_publisher.flush()

    if is_cancel_requested(run_id):
        _mark_cancelled(db, [execution])
        raise AstraGenerationCancelled("Generation stopped by the user")

    answer = execution.output_text or "Analysis completed without a text response."
    continuation_executions = [execution]
    aggregate_total_tokens = int(execution.total_tokens or 0)
    aggregate_cost_microusd = int(execution.cost_microusd or 0)
    quality_attempt_count = 1
    quality_rejected_provider_keys: list[str] = []
    quality_override = False
    quality_judge_ran = False
    quality_judge_passed: bool | None = None
    quality_judge_verdict = "NOT_RUN"
    quality_judge_issues: list[str] = []
    quality_judge_execution_ids: list[str] = []
    general_validation_ran = False
    general_revision_ran = False
    general_revision_accepted = False
    general_validation_score: int | None = None
    general_validation_reasons: list[str] = []
    general_validation_missing_sections: list[str] = []

    quality_assessment = assess_public_answer(
        request=content,
        answer=answer,
        language=language,
        capability=capability,
        source_count=len(context_output_data.get("astra_web_sources") or []),
        correction=correction,
        lightweight=lightweight_turn,
        semantic_authoritative=is_astra,
    )
    generated_poster = None
    generated_project_bundle = None
    image_rendered = False
    asset_rendered = False
    if is_astra and (website_bundle_requested or source_project_bundle_requested):
        bundle_is_reference_website = website_bundle_requested
        emit_run_event(
            run_id,
            code="website_bundle_generation" if bundle_is_reference_website else "source_project_bundle_generation",
            label=(
                "Building and validating your website files"
                if bundle_is_reference_website
                else "Building and validating your project files"
            ),
            category="builder",
        )
        answer, truncated, continuation_executions, aggregate_total_tokens, aggregate_cost_microusd = _complete_astra_answer(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            task_type=task_type,
            original_request=content,
            instruction=instruction,
            root_execution=execution,
            idempotency_key=idempotency_key,
            turn_metadata=turn_metadata,
            run_id=run_id,
        )
        try:
            if bundle_is_reference_website:
                generated_project_bundle = create_project_bundle_asset(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    conversation_id=conversation.id,
                    raw_answer=answer,
                    request_text=content,
                )
            else:
                generated_project_bundle = create_source_project_bundle_asset(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    conversation_id=conversation.id,
                    raw_answer=answer,
                    request_text=content,
                    capability=capability,
                )
        except AstraProjectBundleError as exc:
            execution.status = "failed"
            execution.error_message = str(exc)[:500]
            execution.completed_at = utc_now()
            db.add(execution)
            db.commit()
            raise ResearchIntelligenceError(
                (
                    "Astra could not complete the website source ZIP safely. No deployment was performed; please retry."
                    if bundle_is_reference_website
                    else "Astra could not complete the editable source project ZIP safely. No deployment was performed; please retry."
                )
            ) from exc

        if bundle_is_reference_website:
            if language == "roman_ur":
                answer = "Aapki complete editable website source ZIP ready hai. Neeche se download karke index.html open karein."
            elif language == "ur":
                answer = "آپ کی مکمل قابلِ ترمیم ویب سائٹ سورس ZIP تیار ہے۔ نیچے سے ڈاؤن لوڈ کر کے index.html کھولیں۔"
            elif language == "hi":
                answer = "आपकी पूरी editable website source ZIP तैयार है। नीचे से डाउनलोड करके index.html खोलें।"
            else:
                answer = "Your complete editable website source ZIP is ready. Download it below and open index.html."
        else:
            if language == "roman_ur":
                answer = "Aapka complete editable source project ZIP ready hai. Neeche se download karein; README.md mein setup aur validation steps hain."
            elif language == "ur":
                answer = "آپ کا مکمل قابلِ ترمیم سورس پروجیکٹ ZIP تیار ہے۔ نیچے سے ڈاؤن لوڈ کریں؛ README.md میں setup اور validation steps موجود ہیں۔"
            elif language == "hi":
                answer = "आपका पूरा editable source project ZIP तैयार है। नीचे से डाउनलोड करें; README.md में setup और validation steps हैं।"
            else:
                answer = "Your complete editable source project ZIP is ready. Download it below; README.md contains setup and validation steps."

        asset_rendered = True
        quality_override = True
        truncated = False
        execution.output_text = answer
        execution.execution_metadata = {
            **dict(execution.execution_metadata or {}),
            "reference_website_bundle_requested": bundle_is_reference_website,
            "reference_website_bundle_completed": bundle_is_reference_website,
            "source_project_bundle_requested": source_project_bundle_requested,
            "source_project_bundle_completed": source_project_bundle_requested,
            "generated_asset_kind": generated_project_bundle.asset_kind,
        }
        execution.output_data = {
            **dict(execution.output_data or {}),
            "generated_asset": generated_project_bundle.public_metadata(),
        }
        db.add(execution)
        db.commit()
        db.refresh(execution)
        quality_assessment = assess_public_answer(
            request=content,
            answer=answer,
            language=language,
            capability="chat",
            correction=correction,
            lightweight=lightweight_turn,
            semantic_authoritative=is_astra,
        )
        set_run_partial_text(run_id, answer)

    if is_astra and image_generation_requested:
        emit_run_event(
            run_id,
            code="image_generation",
            label="Rendering your requested visual",
            category="image",
        )
        try:
            poster_plan = parse_poster_plan(answer, poster_request_text)
            generated_poster = generate_poster_asset(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                conversation_id=conversation.id,
                plan_code=plan_code,
                plan=poster_plan,
            )
        except AstraImageGenerationError as exc:
            execution.status = "failed"
            execution.error_message = str(exc)[:500]
            execution.completed_at = utc_now()
            db.add(execution)
            db.commit()
            raise ResearchIntelligenceError(
                "Astra could not render this poster right now. No image allowance was used; please retry."
            ) from exc
        if language == "roman_ur":
            answer = "Aapka poster ready hai. Neeche preview dekhein aur PNG download karein."
        elif language == "ur":
            answer = "آپ کا پوسٹر تیار ہے۔ نیچے پری ویو دیکھیں اور PNG ڈاؤن لوڈ کریں۔"
        elif language == "hi":
            answer = "आपका पोस्टर तैयार है। नीचे प्रीव्यू देखें और PNG डाउनलोड करें।"
        else:
            answer = "Your poster is ready. Preview it below and download the PNG."
        image_rendered = True
        asset_rendered = True
        quality_override = True
        truncated = False
        execution.output_text = answer
        execution.cost_microusd = int(execution.cost_microusd or 0) + generated_poster.estimated_cost_microusd
        execution.execution_metadata = {
            **dict(execution.execution_metadata or {}),
            "astra_usage_category": "image",
            "image_generation_requested": True,
            "image_generation_completed": True,
            "image_provider_key": "cloudflare-workers-ai",
            "image_model": generated_poster.model,
            "image_cost_microusd": generated_poster.estimated_cost_microusd,
        }
        execution.output_data = {
            **dict(execution.output_data or {}),
            "generated_asset": generated_poster.public_metadata(),
        }
        db.add(execution)
        db.commit()
        db.refresh(execution)
        aggregate_cost_microusd = int(execution.cost_microusd or 0)
        quality_assessment = assess_public_answer(
            request=content,
            answer=answer,
            language=language,
            capability="chat",
            correction=correction,
            lightweight=lightweight_turn,
            semantic_authoritative=is_astra,
        )
        set_run_partial_text(run_id, answer)
    if is_astra and not asset_rendered:
        if task_envelope.tier in {"deep", "long_task"}:
            emit_run_event(run_id, code="quality_assurance", label="Checking the result", category="quality")
        provider_continuation_reason = _provider_continuation_reason(
            execution,
            answer,
            content,
        )
        completion_issues = _answer_completion_issues(content, answer)

        # Completion safety is structural, not based on how short the user
        # message is. A Fast/Smart turn may still be genuinely truncated or
        # end in an internal continuation sentinel. Reuse the centralized
        # detector so incomplete customer-visible output is completed inside
        # the same governed turn instead of leaking continuation state.
        root_needs_completion = _execution_needs_continuation(
            execution,
            answer,
            content,
        )
        if task_envelope.stream_root_answer and not root_needs_completion:
            truncated = False
            continuation_executions = [execution]
            aggregate_total_tokens = int(execution.total_tokens or 0)
            aggregate_cost_microusd = int(execution.cost_microusd or 0)
        else:
            answer, truncated, continuation_executions, aggregate_total_tokens, aggregate_cost_microusd = _complete_astra_answer(
                db,
                tenant_id=tenant_id,
                user_id=user_id,
                task_type=task_type,
                original_request=content,
                instruction=instruction,
                root_execution=execution,
                idempotency_key=idempotency_key,
                turn_metadata=turn_metadata,
                run_id=run_id,
            )
        answer = normalize_astra_identity_response(content, answer)

        if (
            is_astra
            and explicit_output_contract.enforceable
            and not blueprint_only
        ):
            mechanically_normalized = mechanically_normalize_output(
                answer,
                explicit_output_contract,
            )

            original_contract_issues = validate_explicit_output_contract(
                answer,
                explicit_output_contract,
            )

            mechanical_contract_issues = validate_explicit_output_contract(
                mechanically_normalized,
                explicit_output_contract,
            )

            if (
                mechanically_normalized
                and len(mechanical_contract_issues)
                <= len(original_contract_issues)
            ):
                answer = mechanically_normalized
                explicit_contract_issues = mechanical_contract_issues
            else:
                explicit_contract_issues = original_contract_issues

            turn_metadata.update({
                "astra_output_contract_validation_ran": True,
                "astra_output_contract_issue_count": len(
                    explicit_contract_issues
                ),
                "astra_output_contract_issues": list(
                    explicit_contract_issues
                )[:12],
            })

            if explicit_contract_issues:
                emit_run_event(
                    run_id,
                    code="output_contract_revision",
                    label="Finishing the answer in the requested format",
                    category="quality",
                )

                try:
                    contract_revision_execution, contract_revision_model, contract_revision_provider = execute_safe_text_analysis(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        input_text=build_output_contract_revision_input(
                            user_request=content,
                            current_answer=answer,
                            contract=explicit_output_contract,
                            issues=explicit_contract_issues,
                        ),
                        instruction=(
                            instruction
                            + " This is one bounded internal output-contract repair. "
                            + "Return only the corrected final customer answer."
                        ),
                        idempotency_key=(
                            f"{(idempotency_key or execution.id)[:125]}:output-contract-revision"
                        )[:180],
                        max_output_tokens=(
                            explicit_output_contract.suggested_max_output_tokens()
                            or normal_token_budget
                        ),
                        request_metadata={
                            **turn_metadata,
                            "surface": "astra-ai",
                            "conversation_id": conversation.id,
                            "external_actions": False,
                            "internal_quality_revision": True,
                            "internal_output_contract_revision": True,
                            "astra_capability": capability,
                            "astra_quality_mode": quality_mode,
                        },
                        context_text=context_text,
                        context_metadata=context_metadata,
                        context_output_data=context_output_data,
                        image_inputs=image_inputs,
                        stream_callback=None,
                    )

                    contract_revision_answer, contract_revision_truncated, contract_revision_segments, contract_revision_tokens, contract_revision_cost = _complete_astra_answer(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        original_request=content,
                        instruction=instruction,
                        root_execution=contract_revision_execution,
                        idempotency_key=(
                            f"{(idempotency_key or execution.id)[:125]}:output-contract-revision"
                        )[:180],
                        turn_metadata={
                            **turn_metadata,
                            "internal_output_contract_revision": True,
                        },
                        run_id=run_id,
                    )

                    contract_revision_answer = mechanically_normalize_output(
                        normalize_astra_identity_response(
                            content,
                            contract_revision_answer,
                        ),
                        explicit_output_contract,
                    )

                    revised_contract_issues = validate_explicit_output_contract(
                        contract_revision_answer,
                        explicit_output_contract,
                    )

                    if (
                        not revised_contract_issues
                        and contract_revision_answer
                        and not contract_revision_truncated
                    ):
                        answer = contract_revision_answer
                        truncated = False
                        execution = contract_revision_execution
                        model = contract_revision_model
                        provider = contract_revision_provider
                        continuation_executions = contract_revision_segments
                        aggregate_total_tokens += contract_revision_tokens
                        aggregate_cost_microusd += contract_revision_cost
                        explicit_contract_issues = ()

                        set_run_partial_text(
                            run_id,
                            answer,
                        )

                        turn_metadata[
                            "astra_output_contract_revision_accepted"
                        ] = True

                    else:
                        turn_metadata.update({
                            "astra_output_contract_revision_accepted": False,
                            "astra_output_contract_revision_remaining_issues": list(
                                revised_contract_issues
                            )[:12],
                        })

                except AIGatewayError as exc:
                    turn_metadata.update({
                        "astra_output_contract_revision_accepted": False,
                        "astra_output_contract_revision_transport_unavailable": True,
                        "astra_output_contract_revision_transport_error": str(
                            exc
                        )[:500],
                    })

            if explicit_contract_issues:
                # Do not claim completion while a high-confidence user output
                # contract remains violated. Preserve the best answer and expose
                # the existing Continue/Resume recovery path.
                truncated = True

                execution.output_data = {
                    **dict(
                        execution.output_data
                        or {}
                    ),
                    "truncated": True,
                    "manual_continuation_required": True,
                    "explicit_output_contract_incomplete": True,
                    "explicit_output_contract_issues": list(
                        explicit_contract_issues
                    )[:12],
                }

                db.add(execution)
                db.commit()
                db.refresh(execution)

        if blueprint_only and is_unhelpful_capability_refusal(
            request=content,
            answer=answer,
            capability=capability,
        ):
            answer = _free_preview_reply(
                language=language,
                capability=capability,
                has_reference_url=bool(direct_web_urls),
                has_attachments=bool(attachment_metadata),
            )
            quality_override = True

        quality_assessment = assess_public_answer(
            request=content,
            answer=answer,
            language=language,
            capability=capability,
            source_count=len(context_output_data.get("astra_web_sources") or []),
            correction=correction,
            lightweight=lightweight_turn,
            semantic_authoritative=is_astra,
        )
        excluded_provider_keys = {
            provider.provider_key
        }
        excluded_model_keys = {
            model.model_key
        }

        best_answer = answer
        best_truncated = truncated
        best_execution = execution
        best_model = model
        best_provider = provider
        best_segments = list(continuation_executions)
        best_assessment = quality_assessment
        max_quality_attempts = task_envelope.max_quality_attempts

        if (
            "research_missing_verified_sources"
            in quality_assessment.reasons
        ):
            # A different language model cannot manufacture missing live
            # evidence. Do not waste another provider call trying to repair
            # a retrieval-layer failure.
            max_quality_attempts = 1

        if (
            progressive_instant_stream
            and instant_stream_publisher.released
        ):
            # The user is already receiving a structurally validated answer.
            # Do not generate two or three entirely new answers behind it.
            max_quality_attempts = 1

        elif (
            instant_turn_guard
            or builder_intake_turn
        ):
            # If the opening stream was withheld by the structural preflight,
            # one private repair remains available.
            max_quality_attempts = max(
                1,
                min(
                    max_quality_attempts,
                    2,
                ),
            )

        turn_metadata[
            "astra_visible_instant_stream"
        ] = bool(
            progressive_instant_stream
            and instant_stream_publisher.released
        )

        turn_metadata[
            "astra_instant_stream_prefix_blocked"
        ] = bool(
            progressive_instant_stream
            and instant_stream_publisher.blocked
        )

        while not quality_assessment.passed and quality_attempt_count < max_quality_attempts:
            quality_rejected_provider_keys.append(provider.provider_key)
            quality_attempt_count += 1
            emit_run_event(
                run_id,
                code="quality_retry",
                label="Improving the answer",
                category="quality",
                detail=f"Attempt {quality_attempt_count} of {max_quality_attempts}",
            )
            retry_metadata = {
                **turn_metadata,
                "surface": "astra-ai",
                "conversation_id": conversation.id,
                "external_actions": False,
                "internal_quality_retry": True,
                "quality_retry_attempt": quality_attempt_count,
                "quality_rejection_reasons": list(quality_assessment.reasons),

                # Fast repair may stay on the same low-latency provider but
                # must use a different model. Standard/deep repair retains
                # the existing different-provider preference.
                "excluded_provider_keys": (
                    []
                    if instant_turn_guard
                    else sorted(
                        excluded_provider_keys
                    )
                ),
                "excluded_model_keys": (
                    sorted(
                        excluded_model_keys
                    )
                    if instant_turn_guard
                    else []
                ),

                "astra_capability": capability,
                "astra_quality_mode": quality_mode,
            }
            try:
                retry_execution, retry_model, retry_provider = execute_safe_text_analysis(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    task_type=task_type,
                    input_text=input_text,
                    instruction=(
                        repair_instruction(
                            language=language,
                            capability=capability,
                            reasons=quality_assessment.reasons,
                        )
                        + " "
                        + response_style_instruction(
                        text=content,
                        language=language,
                        capability=capability,
                        mode=mode,
                        semantic_relation=(
                            semantic_resolution.relation
                            if semantic_resolution is not None
                            else None
                        ),
                        semantic_intent_summary=(
                            semantic_resolution.intent_summary
                            if semantic_resolution is not None
                            else None
                        ),
                        semantic_authoritative=is_astra,
                        task_tier=task_envelope.tier,

                        semantic_response_language=(semantic_resolution.response_language if semantic_resolution is not None else None),
                        semantic_response_script=(semantic_resolution.response_script if semantic_resolution is not None else None),
                        semantic_response_style=(semantic_resolution.response_style if semantic_resolution is not None else None),
                        preserve_code_switching=(semantic_resolution.preserve_code_switching if semantic_resolution is not None else False),
)
                        + builder_intake_instruction
                    + conversation_repair_instruction
                        + (research_source_instruction(source_count=len(context_output_data.get("astra_web_sources") or []), official_only=official_sources_only) if capability == "research" else "")
                        + (serious_work_instruction(capability=capability, request=content) if is_astra and not builder_intake_turn and not instant_turn_guard else "")
                        + (render_plan_instruction(quality_plan) if include_specialist_plan else "")
                    ),
                    idempotency_key=(
                        f"{(idempotency_key or execution.id)[:135]}:quality:{quality_attempt_count}"[:180]
                    ),
                    max_output_tokens=normal_token_budget,
                    request_metadata=retry_metadata,
                    context_text=context_text,
                    context_metadata=context_metadata,
                    context_output_data=context_output_data,
                    image_inputs=image_inputs,
                    stream_callback=None,
                    request_cost_ceiling_microusd=(
                        settings.astra_free_openai_request_cost_ceiling_microusd
                        if free_plan
                        else None
                    ),
                )
            except AIGatewayError as exc:
                # Quality retry is an answer-improvement layer, not permission
                # to fail the entire customer turn. The governed gateway has
                # already exhausted its eligible recovery candidates here.
                turn_metadata[
                    "astra_quality_retry_transport_failure"
                ] = True
                turn_metadata[
                    "astra_quality_retry_transport_error"
                ] = str(exc)[:500]
                emit_run_event(
                    run_id,
                    code="quality_retry_transport_unavailable",
                    label="Finishing the best available answer",
                    category="quality",
                )
                break
            if builder_intake_turn:
                retry_answer = (
                    retry_execution.output_text
                    or ""
                )
                retry_truncated = False
                retry_segments = [
                    retry_execution
                ]
                retry_tokens = int(
                    retry_execution.total_tokens
                    or 0
                )
                retry_cost = int(
                    retry_execution.cost_microusd
                    or 0
                )
            else:
                retry_answer, retry_truncated, retry_segments, retry_tokens, retry_cost = _complete_astra_answer(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    task_type=task_type,
                    original_request=content,
                    instruction=instruction,
                    root_execution=retry_execution,
                    idempotency_key=(
                        f"{(idempotency_key or execution.id)[:135]}:quality:{quality_attempt_count}"[:180]
                    ),
                    turn_metadata=retry_metadata,
                    run_id=run_id,
                )
            retry_answer = normalize_astra_identity_response(content, retry_answer)
            retry_assessment = assess_public_answer(
                request=content,
                answer=retry_answer,
                language=language,
                capability=capability,
                source_count=len(context_output_data.get("astra_web_sources") or []),
                correction=correction,
                lightweight=lightweight_turn,
                semantic_authoritative=is_astra,
            )
            retry_preservable = _can_preserve_quality_draft(retry_answer, retry_assessment.reasons)
            best_preservable = _can_preserve_quality_draft(best_answer, best_assessment.reasons)
            if (
                retry_assessment.passed
                or (retry_preservable and not best_preservable)
                or (retry_preservable == best_preservable and retry_assessment.score > best_assessment.score)
            ):
                best_answer = retry_answer
                best_truncated = retry_truncated
                best_execution = retry_execution
                best_model = retry_model
                best_provider = retry_provider
                best_segments = list(retry_segments)
                best_assessment = retry_assessment
            aggregate_total_tokens += retry_tokens
            aggregate_cost_microusd += retry_cost
            continuation_executions.extend(retry_segments)
            excluded_provider_keys.add(
                retry_provider.provider_key
            )
            excluded_model_keys.add(
                retry_model.model_key
            )

            if retry_assessment.passed:
                answer = retry_answer
                truncated = retry_truncated
                execution = retry_execution
                model = retry_model
                provider = retry_provider
                quality_assessment = retry_assessment
                break
            quality_assessment = retry_assessment

        # If no retry fully passed, continue final selection from the best
        # draft actually produced during this turn. Never leave ``answer``
        # pointing at an older rejected root draft while the assessment
        # describes a newer retry.
        if not quality_assessment.passed:
            answer = best_answer
            truncated = best_truncated
            execution = best_execution
            model = best_model
            provider = best_provider
            continuation_executions = best_segments
            quality_assessment = best_assessment

        # Universal General Intelligence validation is deterministic and
        # domain-agnostic. It checks the open-world request specification rather
        # than matching one benchmark prompt or industry.
        if (
            semantic_resolution is not None
            and not asset_rendered
        ):
            general_validation_ran = True

            general_validation = validate_general_answer(
                answer=answer,
                required_sections=semantic_resolution.required_sections,
                planning_required=semantic_resolution.planning_required,
            )

            general_validation_score = general_validation.score
            general_validation_reasons = list(
                general_validation.reasons
            )
            general_validation_missing_sections = list(
                general_validation.missing_required_sections
            )

            turn_metadata.update({
                "astra_general_validation_ran": True,
                "astra_general_validation_score": general_validation.score,
                "astra_general_validation_should_revise": general_validation.should_revise,
                "astra_general_validation_missing_sections": list(
                    general_validation.missing_required_sections
                )[:12],
                "astra_general_validation_completion_issues": list(
                    general_validation.completion_issues
                )[:8],
                "astra_general_validation_consistency_issues": list(
                    general_validation.consistency_issues
                )[:8],
            })

            if should_run_bounded_general_revision(
                general_validation,
                tier=task_envelope.tier,
                planning_required=semantic_resolution.planning_required,
                required_section_count=len(
                    semantic_resolution.required_sections
                ),
            ):
                general_revision_ran = True

                emit_run_event(
                    run_id,
                    code="general_intelligence_revision",
                    label="Improving completeness and consistency",
                    category="quality",
                )

                try:
                    universal_revision_execution, universal_revision_model, universal_revision_provider = execute_safe_text_analysis(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        input_text=build_general_revision_input(
                            user_request=content,
                            request_specification=_render_request_specification(
                                semantic_resolution
                            ),
                            draft=answer,
                            validation=general_validation,
                        ),
                        instruction=(
                            instruction
                            + " Perform exactly one bounded completion/consistency revision. "
                            + "Preserve supported facts and correct content. Return only the final answer."
                        ),
                        idempotency_key=(
                            f"{(idempotency_key or execution.id)[:125]}:general-validation-revision"
                        )[:180],
                        max_output_tokens=(
                            settings.astra_code_repair_max_output_tokens
                            if capability in {
                                "software_builder",
                                "website_builder",
                            }
                            else settings.astra_personal_max_output_tokens
                        ),
                        request_metadata={
                            **turn_metadata,
                            "surface": "astra-ai",
                            "conversation_id": conversation.id,
                            "external_actions": False,
                            "internal_quality_revision": True,
                            "internal_general_intelligence_revision": True,
                            "astra_capability": capability,
                            "astra_quality_mode": quality_mode,
                        },
                        context_text=context_text,
                        context_metadata=context_metadata,
                        context_output_data=context_output_data,
                        image_inputs=image_inputs,
                        stream_callback=None,
                    )

                    revised_answer, revised_truncated, revised_segments, revised_tokens, revised_cost = _complete_astra_answer(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        original_request=content,
                        instruction=instruction,
                        root_execution=universal_revision_execution,
                        idempotency_key=(
                            f"{(idempotency_key or execution.id)[:125]}:general-validation-revision"
                        )[:180],
                        turn_metadata={
                            **turn_metadata,
                            "internal_general_intelligence_revision": True,
                        },
                        run_id=run_id,
                    )

                    revised_validation = validate_general_answer(
                        answer=revised_answer,
                        required_sections=semantic_resolution.required_sections,
                        planning_required=semantic_resolution.planning_required,
                    )

                    revised_assessment = assess_public_answer(
                        request=content,
                        answer=revised_answer,
                        language=language,
                        capability=capability,
                        source_count=len(
                            context_output_data.get(
                                "astra_web_sources"
                            )
                            or []
                        ),
                        correction=correction,
                        semantic_authoritative=is_astra,
                    )

                    if (
                        revision_is_material_improvement(
                            previous=general_validation,
                            revised=revised_validation,
                        )
                        and (
                            revised_assessment.passed
                            or revised_assessment.score
                            >= quality_assessment.score
                        )
                    ):
                        answer = revised_answer
                        truncated = revised_truncated
                        execution = universal_revision_execution
                        model = universal_revision_model
                        provider = universal_revision_provider
                        continuation_executions = revised_segments
                        aggregate_total_tokens += revised_tokens
                        aggregate_cost_microusd += revised_cost
                        quality_assessment = revised_assessment

                        general_validation = revised_validation
                        general_validation_score = revised_validation.score
                        general_validation_reasons = list(
                            revised_validation.reasons
                        )
                        general_validation_missing_sections = list(
                            revised_validation.missing_required_sections
                        )
                        general_revision_accepted = True

                        set_run_partial_text(
                            run_id,
                            answer,
                        )

                    turn_metadata.update({
                        "astra_general_revision_ran": True,
                        "astra_general_revision_accepted": general_revision_accepted,
                        "astra_general_validation_score": general_validation_score,
                        "astra_general_validation_reasons": general_validation_reasons[:12],
                    })

                except AIGatewayError as exc:
                    turn_metadata.update({
                        "astra_general_revision_ran": True,
                        "astra_general_revision_accepted": False,
                        "astra_general_revision_transport_unavailable": True,
                        "astra_general_revision_transport_error": str(exc)[:500],
                    })

        if (
            quality_assessment.passed
            and task_envelope.allow_independent_quality_judge
            and should_run_independent_quality_judge(
            free_plan=free_plan,
            quality_mode=quality_mode,
            capability=capability,
            asset_rendered=asset_rendered,
            milestone_mode=milestone_mode,
            )
        ):
            quality_judge_ran = True
            emit_run_event(
                run_id,
                code="independent_quality_judge",
                label="Checking the result",
                category="quality",
            )
            try:
                judge_execution, _judge_model, _judge_provider = execute_safe_text_analysis(
                    db,
                    tenant_id=tenant_id,
                    user_id=user_id,
                    task_type="text.safe_analysis",
                    input_text=build_critic_input(
                        user_request=content,
                        draft=answer,
                        plan=quality_plan,
                    ),
                    instruction=quality_judge_instruction(),
                    idempotency_key=f"{(idempotency_key or execution.id)[:135]}:judge"[:180],
                    max_output_tokens=420,
                    request_metadata={
                        **turn_metadata,
                        "surface": "astra-ai",
                        "conversation_id": conversation.id,
                        "external_actions": False,
                        "internal_quality_judge": True,
                        "excluded_provider_keys": [provider.provider_key],
                        "astra_capability": capability,
                        "astra_quality_mode": quality_mode,
                    },
                    request_cost_ceiling_microusd=None,
                )
                quality_judge_execution_ids.append(judge_execution.id)
                aggregate_total_tokens += int(judge_execution.total_tokens or 0)
                aggregate_cost_microusd += int(judge_execution.cost_microusd or 0)
                judge_decision = parse_quality_judge(judge_execution.output_text or "")
                quality_judge_passed = judge_decision.passed
                quality_judge_verdict = judge_decision.verdict
                quality_judge_issues = list(judge_decision.issues)

                if not judge_decision.passed:
                    emit_run_event(
                        run_id,
                        code="quality_revision",
                        label="Improving the answer",
                        category="quality",
                    )
                    revision_execution, revision_model, revision_provider = execute_safe_text_analysis(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        input_text=build_revision_input(
                            user_request=content,
                            draft=answer,
                            critique="; ".join(judge_decision.issues) or (judge_execution.output_text or "Material quality issue"),
                            plan=quality_plan,
                        ),
                        instruction=(
                            instruction
                            + " Apply the independent Quality Judge feedback completely. "
                            + "Return only the corrected final answer; do not mention the judge, critique, providers, or internal orchestration."
                        ),
                        idempotency_key=f"{(idempotency_key or execution.id)[:130]}:judge-revision"[:180],
                        max_output_tokens=(
                            settings.astra_code_repair_max_output_tokens
                            if capability in {"software_builder", "website_builder"}
                            else settings.astra_personal_max_output_tokens
                        ),
                        request_metadata={
                            **turn_metadata,
                            "surface": "astra-ai",
                            "conversation_id": conversation.id,
                            "external_actions": False,
                            "internal_quality_revision": True,
                            "quality_judge_issues": quality_judge_issues,
                            "astra_capability": capability,
                            "astra_quality_mode": quality_mode,
                        },
                        context_text=context_text,
                        context_metadata=context_metadata,
                        context_output_data=context_output_data,
                        image_inputs=image_inputs,
                        stream_callback=None,
                    )
                    revised_answer, revised_truncated, revised_segments, revised_tokens, revised_cost = _complete_astra_answer(
                        db,
                        tenant_id=tenant_id,
                        user_id=user_id,
                        task_type=task_type,
                        original_request=content,
                        instruction=instruction,
                        root_execution=revision_execution,
                        idempotency_key=f"{(idempotency_key or execution.id)[:130]}:judge-revision"[:180],
                        turn_metadata={
                            **turn_metadata,
                            "internal_quality_revision": True,
                        },
                        run_id=run_id,
                    )
                    revised_answer = normalize_astra_identity_response(content, revised_answer)
                    revised_assessment = assess_public_answer(
                        request=content,
                        answer=revised_answer,
                        language=language,
                        capability=capability,
                        source_count=len(context_output_data.get("astra_web_sources") or []),
                        correction=correction,
                        lightweight=lightweight_turn,
                        semantic_authoritative=is_astra,
                    )
                    aggregate_total_tokens += revised_tokens
                    aggregate_cost_microusd += revised_cost
                    quality_judge_execution_ids.extend(item.id for item in revised_segments)
                    if revised_assessment.passed:
                        answer = revised_answer
                        truncated = revised_truncated
                        execution = revision_execution
                        model = revision_model
                        provider = revision_provider
                        continuation_executions = revised_segments
                        quality_assessment = revised_assessment
                        quality_judge_passed = True
                        quality_judge_verdict = "REPAIRED"
                    else:
                        quality_assessment = revised_assessment
                        quality_judge_passed = False
                        quality_judge_verdict = "REPAIR_FAILED"
            except AIGatewayError:
                # The independent judge is a quality enhancement, not a new availability dependency.
                # Preserve the already-passed deterministic result if the independent review route is unavailable.
                quality_judge_passed = None
                quality_judge_verdict = "UNAVAILABLE"
                quality_judge_issues = ["independent_quality_judge_unavailable"]

        if not quality_assessment.passed:
            allow_presentation_quality_override = not (
                instant_turn_guard
            )
            instant_chat_minor_override = bool(
                instant_turn_guard
                and _can_preserve_instant_chat_draft(
                    answer,
                    quality_assessment.reasons,
                )
            )

            # Complex substantive work may preserve a presentation-only draft.
            # Instant chat must not silently accept an answer already classified
            # as too verbose/report-like for the user's request.
            if (
                (
                    allow_presentation_quality_override
                    and _can_preserve_quality_draft(
                        answer,
                        quality_assessment.reasons,
                    )
                )
                or instant_chat_minor_override
            ):
                quality_override = True
                truncated = _execution_needs_continuation(execution, answer, content)
            elif blueprint_only:
                answer = _free_preview_reply(
                    language=language,
                    capability=capability,
                    has_reference_url=bool(direct_web_urls),
                    has_attachments=bool(attachment_metadata),
                )
                quality_override = True
                truncated = False
            else:
                # Never throw away a usable customer answer and replace it with a
                # generic "send it again" failure. Prefer the best substantive
                # presentation-safe draft produced during this turn.
                if (
                    allow_presentation_quality_override
                    and _can_preserve_quality_draft(
                        best_answer,
                        best_assessment.reasons,
                    )
                ):
                    answer = best_answer
                    truncated = best_truncated
                    execution = best_execution
                    model = best_model
                    provider = best_provider
                    continuation_executions = best_segments
                    quality_assessment = best_assessment
                    quality_override = True
                else:
                    # Quality review improves an answer; it must not erase a
                    # substantive customer answer and replace it with retry copy.
                    preserved_quality_answer = (
                        (best_answer or "").strip()
                        or (answer or "").strip()
                    )

                    if preserved_quality_answer:
                        if (best_answer or "").strip():
                            answer = best_answer
                            truncated = best_truncated
                            execution = best_execution
                            model = best_model
                            provider = best_provider
                            continuation_executions = best_segments
                            quality_assessment = best_assessment

                        quality_override = True
                        terminal_quality_fallback = False
                        turn_metadata[
                            "astra_quality_degraded_answer_preserved"
                        ] = True
                        turn_metadata[
                            "astra_quality_degraded_reasons"
                        ] = list(quality_assessment.reasons)[:12]
                        truncated = _execution_needs_continuation(
                            execution,
                            answer,
                            content,
                        )
                    else:
                        answer = (
                            "A temporary problem prevented Astra from "
                            "producing an answer. Please try again."
                        )
                        quality_override = True
                        truncated = False
                        terminal_quality_fallback = True

            quality_assessment = assess_public_answer(
                request=content,
                answer=answer,
                language=language,
                capability=capability,
                source_count=len(context_output_data.get("astra_web_sources") or []),
                correction=correction,
                lightweight=lightweight_turn,
                semantic_authoritative=is_astra,
            )

            if terminal_quality_fallback:
                quality_assessment = best_assessment

        set_run_partial_text(run_id, answer)
    else:
        truncated = _execution_needs_continuation(execution, answer, content)

    emit_run_event(run_id, code="finalizing", label="Preparing your final answer", category="system")
    current_usage = None
    nudge = None
    if is_astra:
        sanitized_answer = _sanitize_public_orchestration_leak(
            answer,
            content,
        )
        if sanitized_answer != answer:
            answer = sanitized_answer
            turn_metadata["astra_public_orchestration_leak_removed"] = True
        code_only_answer = _sanitize_code_only_response(
            answer,
            content,
        )
        if code_only_answer != answer:
            answer = code_only_answer
            turn_metadata["astra_code_only_narration_removed"] = True
    # Final structural authority: quality/revision may improve content,
    # but no later layer may silently undo an explicit user format.
    if is_astra:
        final_output_contract = infer_explicit_output_contract(
            content
        )

        if final_output_contract.enforceable:
            final_contract_answer = mechanically_normalize_output(
                answer,
                final_output_contract,
            )

            final_contract_issues = validate_explicit_output_contract(
                final_contract_answer,
                final_output_contract,
            )

            if final_contract_answer:
                answer = final_contract_answer

            turn_metadata.update({
                "astra_final_output_contract_validation_ran": True,
                "astra_final_output_contract_issue_count": len(
                    final_contract_issues
                ),
                "astra_final_output_contract_issues": list(
                    final_contract_issues
                )[:12],
            })

            if final_contract_issues:
                turn_metadata[
                    "astra_final_output_contract_unresolved"
                ] = True

    assistant_message = AIWorkspaceMessage(
        tenant_id=tenant_id,
        conversation_id=conversation.id,
        role="assistant",
        content=answer,
        execution_id=execution.id,
        message_metadata={
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "cost_microusd": execution.cost_microusd,
            "total_tokens": execution.total_tokens,
            "external_actions": False,
            "truncated": truncated,
            "manual_continuation_required": truncated,
            "auto_continued": len(continuation_executions) > 1,
            "segment_count": len(continuation_executions),
            "continuation_execution_ids": [item.id for item in continuation_executions[1:]],
            "aggregate_total_tokens": aggregate_total_tokens,
            "aggregate_cost_microusd": aggregate_cost_microusd,
            "attachment_ids": attachment_ids or [],
            "attachments": attachment_metadata,
            "temporary_attachment_count": len(attachment_metadata),
            "web_sources": list(context_output_data.get("astra_web_sources") or []),
            "specialist_agents": list(context_metadata.get("astra_specialist_agents") or []),
            "response_plan_code": plan_code,
            "free_blueprint_only": blueprint_only,
            "free_project_milestone": milestone_mode,
            "free_project_milestone_persisted": bool(turn_metadata.get("free_project_milestone_persisted")),
            "astra_project_id": project.id if project is not None else None,
            "astra_project_name": project.name if project is not None else None,
            "astra_task_type": task_type,
            "astra_language": language,
            "astra_usage_category": str(turn_metadata.get("astra_usage_category") or "text"),
            "astra_free_service_tier": "lite" if lite_mode else "full",
            "internal_continuation": bool(turn_metadata.get("internal_continuation")),
            # Regenerate reuses the original user request invisibly, but its
            # replacement assistant answer is a real public chat message.
            "ui_hidden": bool(
                turn_metadata.get("ui_hidden")
                and not turn_metadata.get("regenerate")
            ),
            "free_usage": None,
            "upgrade_nudge": None,
            "astra_capability": capability,
            "astra_lightweight_conversation": lightweight_turn,
            "generated_asset": (
                generated_project_bundle.public_metadata()
                if generated_project_bundle
                else generated_poster.public_metadata()
                if generated_poster
                else None
            ),
            "quality_gate_passed": bool(
                (quality_assessment.passed or asset_rendered)
                and not terminal_quality_fallback
            ),
            "quality_score": quality_assessment.score,
            "quality_reasons": list(quality_assessment.reasons),
            "quality_attempt_count": quality_attempt_count,
            "quality_rejected_provider_keys": quality_rejected_provider_keys,
            "quality_override": quality_override,
            "independent_quality_judge_ran": quality_judge_ran,
            "independent_quality_judge_passed": quality_judge_passed,
            "independent_quality_judge_verdict": quality_judge_verdict,
            "independent_quality_judge_issues": quality_judge_issues,
            "independent_quality_judge_execution_ids": quality_judge_execution_ids,
            "astra_multimodal_route_reason": context_metadata.get("astra_multimodal_route_reason"),
            "context_policy": "project_memory_v1+semantic_relation_context_v3+fallback_lexical_v2",
        },
    )
    db.add(assistant_message)
    db.flush()
    if is_astra:
        current_usage = usage_snapshot(db, tenant_id=tenant_id, user_id=user_id)
        nudge = (
            free_project_gate_message(language)
            if milestone_mode
            else upgrade_nudge(language=language, snapshot=current_usage)
        )
        assistant_message.message_metadata = {
            **dict(assistant_message.message_metadata or {}),
            "free_usage": current_usage.public_dict(),
            "upgrade_nudge": nudge,
            "astra_free_service_tier": str(turn_metadata.get("astra_free_service_tier") or "full"),
            "astra_next_service_tier": "lite" if current_usage.lite_active else "full",
        }
        db.add(assistant_message)
    if is_astra and settings.astra_memory_enabled:
        remember_user_message(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            conversation_id=conversation.id,
            message_id=user_message.id,
            content=content,
            max_items=settings.astra_memory_max_items,
        )
    if is_astra:
        _update_conversation_summary(
            conversation,
            user_text=content,
            assistant_text=answer,
            max_chars=settings.astra_paid_history_max_chars if not free_plan else settings.astra_free_history_max_chars,
            language=language,
            quality_passed=bool(
                (quality_assessment.passed or quality_override or asset_rendered)
                and not terminal_quality_fallback
            ),
            correction=correction,
        )
    if is_astra:
        update_project_memory(
            conversation=conversation,
            project=project,
            user_text=content,
            assistant_text=answer,
            quality_passed=bool(
                (quality_assessment.passed or quality_override or asset_rendered)
                and not terminal_quality_fallback
            ),
            correction=correction,
            milestone_completed=milestone_mode,
            language=language,
        )
        if project is not None:
            db.add(project)
    conversation.last_execution_id = execution.id
    conversation.updated_at = utc_now()
    db.add(conversation)
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=user_id,
        action="ai_workspace.turn.completed",
        resource_type="ai_workspace_conversation",
        resource_id=conversation.id,
        metadata={
            "execution_id": execution.id,
            "provider_key": provider.provider_key,
            "model_key": model.model_key,
            "company_brain_used": bool(context_text),
            "astra_memory_used": bool(context_metadata.get("astra_memory_used")),
            "astra_attachment_count": len(attachment_metadata),
            "auto_continued": len(continuation_executions) > 1,
            "segment_count": len(continuation_executions),
            "manual_continuation_required": truncated,
            "aggregate_total_tokens": aggregate_total_tokens,
            "aggregate_cost_microusd": aggregate_cost_microusd,
            "astra_capability": capability,
            "astra_task_type": task_type,
            "astra_project_id": project.id if project is not None else None,
            "astra_project_memory_used": bool(context_metadata.get("astra_project_memory_used")),
            "free_project_milestone": milestone_mode,
            "quality_gate_passed": bool(
                (quality_assessment.passed or image_rendered)
                and not terminal_quality_fallback
            ),
            "quality_score": quality_assessment.score,
            "quality_attempt_count": quality_attempt_count,
            "quality_rejected_provider_keys": quality_rejected_provider_keys,
            "quality_override": quality_override,
            "independent_quality_judge_ran": quality_judge_ran,
            "independent_quality_judge_passed": quality_judge_passed,
            "independent_quality_judge_verdict": quality_judge_verdict,
            "astra_multimodal_route_reason": context_metadata.get("astra_multimodal_route_reason"),
            "context_policy": "project_memory_v1+semantic_relation_context_v3+fallback_lexical_v2",
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(user_message)
    db.refresh(assistant_message)
    db.refresh(conversation)
    return user_message, assistant_message, execution, model, provider

def add_research_source(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    source_type: str,
    title: str,
    url: str | None,
    domain: str | None,
    snippet: str,
    trust_score: int,
    published_at: datetime | None,
    metadata: dict[str, Any] | None = None,
) -> ResearchSource:
    item = ResearchSource(
        tenant_id=tenant_id,
        research_session_id=session_id,
        source_type=source_type,
        title=title.strip(),
        url=url,
        domain=(domain or _domain_from_url(url)),
        snippet=snippet.strip(),
        content_hash=_content_hash(title, url or "", snippet),
        trust_score=trust_score,
        published_at=published_at,
        source_metadata=metadata or {},
    )
    db.add(item)
    db.flush()
    return item


def add_company_brain_sources(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    actor: RetrievalActor,
    query: str,
    limit: int,
) -> int:
    retrieval, ranked = retrieve_chunks(
        db,
        tenant_id=tenant_id,
        actor=actor,
        query=query,
        purpose="deep_research_source_packet",
        limit=limit,
        persist=True,
    )
    if retrieval is None:
        return 0
    count = 0
    for rank, item in enumerate(ranked, start=1):
        add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            source_type="company_brain",
            title=f"{item.source.name} — {item.document.original_filename}",
            url=None,
            domain=item.source.domain,
            snippet=item.excerpt,
            trust_score=min(100, max(50, int(item.score * 10))),
            published_at=None,
            metadata={
                "knowledge_source_id": item.source.id,
                "knowledge_document_id": item.document.id,
                "knowledge_chunk_id": item.chunk.id,
                "page_number": item.chunk.page_number,
                "section_title": item.chunk.section_title,
                "retrieval_id": retrieval.id,
                "retrieval_rank": rank,
            },
        )
        count += 1
    return count


def _persist_web_sources(
    db: Session,
    *,
    tenant_id: str,
    session: ResearchSession,
    execution_id: str,
    output_data: dict[str, Any],
) -> list[ResearchSource]:
    items: list[ResearchSource] = []
    existing_urls = {
        str(url)
        for url in db.scalars(
            select(ResearchSource.url).where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session.id,
                ResearchSource.url.is_not(None),
            )
        ).all()
        if url
    }
    for source in output_data.get("web_search_sources") or []:
        if not isinstance(source, dict):
            continue
        url = str(source.get("url") or "").strip()
        if not url or url in existing_urls:
            continue
        item = add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session.id,
            source_type="web_search",
            title=str(source.get("title") or url)[:300],
            url=url,
            domain=_domain_from_url(url),
            snippet=str(source.get("excerpt") or "")[:5000],
            trust_score=70,
            published_at=None,
            metadata={
                "provider": "openai_web_search",
                "execution_id": execution_id,
                "read_only_external_research": True,
            },
        )
        items.append(item)
        existing_urls.add(url)
    return items


def _persist_tavily_sources(
    db: Session,
    *,
    tenant_id: str,
    session: ResearchSession,
    result: WebSearchResult,
) -> list[ResearchSource]:
    items: list[ResearchSource] = []
    existing_urls = {
        str(url)
        for url in db.scalars(
            select(ResearchSource.url).where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session.id,
                ResearchSource.url.is_not(None),
            )
        ).all()
        if url
    }
    for rank, source in enumerate(result.results, start=1):
        if source.url in existing_urls:
            continue
        item = add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session.id,
            source_type="web_search",
            title=source.title,
            url=source.url,
            domain=_domain_from_url(source.url),
            snippet=source.content,
            trust_score=70,
            published_at=None,
            metadata={
                "provider": "tavily",
                "request_id": result.request_id,
                "request_count": result.request_count,
                "credits_used": result.credits_used,
                "relevance_score": source.score,
                "result_rank": rank,
                "search_depth": "basic",
                "read_only_external_research": True,
            },
        )
        items.append(item)
        existing_urls.add(source.url)
    return items


def _persist_linkup_sources(
    db: Session,
    *,
    tenant_id: str,
    session: ResearchSession,
    result: WebSearchResult,
) -> list[ResearchSource]:
    items: list[ResearchSource] = []
    existing_urls = {
        str(url)
        for url in db.scalars(
            select(ResearchSource.url).where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session.id,
                ResearchSource.url.is_not(None),
            )
        ).all()
        if url
    }
    for rank, source in enumerate(result.results, start=1):
        if source.url in existing_urls:
            continue
        item = add_research_source(
            db,
            tenant_id=tenant_id,
            session_id=session.id,
            source_type="web_search",
            title=source.title,
            url=source.url,
            domain=_domain_from_url(source.url),
            snippet=source.content,
            trust_score=70,
            published_at=None,
            metadata={
                "provider": "linkup",
                "request_id": result.request_id,
                "request_count": result.request_count,
                "cost_microusd": result.cost_microusd,
                "result_rank": rank,
                "search_depth": "standard",
                "output_type": "searchResults",
                "read_only_external_research": True,
            },
        )
        items.append(item)
        existing_urls.add(source.url)
    return items


def _replace_citations(
    db: Session,
    *,
    tenant_id: str,
    session: ResearchSession,
    execution_id: str,
    sources: list[ResearchSource],
) -> None:
    db.execute(delete(ResearchCitation).where(ResearchCitation.research_session_id == session.id))
    for rank, source in enumerate(sources, start=1):
        db.add(
            ResearchCitation(
                tenant_id=tenant_id,
                research_session_id=session.id,
                research_source_id=source.id,
                execution_id=execution_id,
                rank=rank,
                claim_key=f"source_{rank}",
                excerpt=(source.snippet or source.title)[:1200],
                citation_metadata={
                    "source_type": source.source_type,
                    "title": source.title,
                    "url": source.url,
                    "domain": source.domain,
                    "trust_score": source.trust_score,
                },
            )
        )


def run_research_synthesis(
    db: Session,
    *,
    tenant_id: str,
    session_id: str,
    actor_user_id: str | None,
    idempotency_key: str | None,
) -> dict[str, Any]:
    session = db.scalar(
        select(ResearchSession).where(
            ResearchSession.id == session_id,
            ResearchSession.tenant_id == tenant_id,
        )
    )
    if session is None:
        raise ResearchIntelligenceError("Research session not found")

    settings = get_settings()
    web_scope = session.requested_scope in {"web", "mixed"}
    linkup_search_result: WebSearchResult | None = None
    tavily_search_result: WebSearchResult | None = None
    web_search_execution = None
    web_search_cost = 0
    web_search_call_count = 0
    web_search_credits_used = 0
    web_search_provider_key: str | None = None
    web_search_request_id: str | None = None

    session.status = "running"
    session.error_message = None
    db.commit()

    if web_scope:
        if settings.linkup_search_enabled:
            try:
                linkup_search_result = execute_linkup_search(
                    query=session.query,
                    settings=settings,
                )
            except WebSearchGovernanceError as exc:
                session.status = "failed"
                session.error_message = str(exc)
                session.research_metadata = {
                    **(session.research_metadata or {}),
                    "live_web_search": True,
                    "live_web_search_status": "governance_failed",
                    "web_search_provider_key": "linkup",
                    "web_search_request_id": exc.request_id,
                    "web_search_call_count": 0,
                    "web_search_cost_microusd": exc.cost_microusd,
                    "external_actions": False,
                    "company_brain_shared_with_web_search": False,
                }
                record_audit_event(
                    db,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    action="research.web_search.failed",
                    resource_type="research_session",
                    resource_id=session.id,
                    outcome="failure",
                    metadata={
                        "provider": "linkup",
                        "request_id": exc.request_id,
                        "cost_microusd": exc.cost_microusd,
                        "error": str(exc),
                        "external_actions": False,
                    },
                )
                db.commit()
                raise ResearchIntelligenceError(str(exc)) from exc
            except WebSearchProviderError as exc:
                session.status = "failed"
                session.error_message = str(exc)
                session.research_metadata = {
                    **(session.research_metadata or {}),
                    "live_web_search": True,
                    "live_web_search_status": "failed",
                    "web_search_provider_key": "linkup",
                    "external_actions": False,
                    "company_brain_shared_with_web_search": False,
                }
                db.commit()
                raise ResearchIntelligenceError(str(exc)) from exc

            _persist_linkup_sources(
                db,
                tenant_id=tenant_id,
                session=session,
                result=linkup_search_result,
            )
            web_search_cost = linkup_search_result.cost_microusd
            web_search_call_count = linkup_search_result.request_count
            web_search_provider_key = "linkup"
            web_search_request_id = linkup_search_result.request_id
            session.research_metadata = {
                **(session.research_metadata or {}),
                "live_web_search": True,
                "live_web_search_status": "completed",
                "web_search_provider_key": "linkup",
                "web_search_request_id": linkup_search_result.request_id,
                "web_search_call_count": linkup_search_result.request_count,
                "web_search_cost_microusd": linkup_search_result.cost_microusd,
                "web_search_depth": "standard",
                "web_search_output_type": "searchResults",
                "web_search_result_count": len(linkup_search_result.results),
                "company_brain_shared_with_web_search": False,
                "external_actions": False,
            }
            db.commit()
        elif settings.tavily_search_enabled:
            try:
                tavily_search_result = execute_tavily_search(
                    query=session.query,
                    settings=settings,
                )
            except WebSearchGovernanceError as exc:
                session.status = "failed"
                session.error_message = str(exc)
                session.research_metadata = {
                    **(session.research_metadata or {}),
                    "live_web_search": True,
                    "live_web_search_status": "governance_failed",
                    "web_search_provider_key": "tavily",
                    "web_search_request_id": exc.request_id,
                    "web_search_call_count": 1,
                    "web_search_credits_used": exc.credits_used,
                    "external_actions": False,
                    "company_brain_shared_with_web_search": False,
                }
                record_audit_event(
                    db,
                    tenant_id=tenant_id,
                    actor_user_id=actor_user_id,
                    action="research.web_search.failed",
                    resource_type="research_session",
                    resource_id=session.id,
                    outcome="failure",
                    metadata={
                        "provider": "tavily",
                        "request_id": exc.request_id,
                        "credits_used": exc.credits_used,
                        "error": str(exc),
                        "external_actions": False,
                    },
                )
                db.commit()
                raise ResearchIntelligenceError(str(exc)) from exc
            except WebSearchProviderError as exc:
                session.status = "failed"
                session.error_message = str(exc)
                session.research_metadata = {
                    **(session.research_metadata or {}),
                    "live_web_search": True,
                    "live_web_search_status": "failed",
                    "web_search_provider_key": "tavily",
                    "external_actions": False,
                    "company_brain_shared_with_web_search": False,
                }
                db.commit()
                raise ResearchIntelligenceError(str(exc)) from exc

            _persist_tavily_sources(
                db,
                tenant_id=tenant_id,
                session=session,
                result=tavily_search_result,
            )
            web_search_call_count = tavily_search_result.request_count
            web_search_credits_used = tavily_search_result.credits_used
            web_search_provider_key = "tavily"
            web_search_request_id = tavily_search_result.request_id
            session.research_metadata = {
                **(session.research_metadata or {}),
                "live_web_search": True,
                "live_web_search_status": "completed",
                "web_search_provider_key": "tavily",
                "web_search_request_id": tavily_search_result.request_id,
                "web_search_call_count": tavily_search_result.request_count,
                "web_search_credits_used": tavily_search_result.credits_used,
                "web_search_depth": "basic",
                "web_search_result_count": len(tavily_search_result.results),
                "company_brain_shared_with_web_search": False,
                "external_actions": False,
            }
            db.commit()
        elif settings.openai_web_search_enabled:
            try:
                web_search_execution, web_model, web_provider = execute_safe_text_analysis(
                    db,
                    tenant_id=tenant_id,
                    user_id=actor_user_id,
                    task_type="text.deep_research",
                    input_text=session.query,
                    instruction=(
                        "Act as the AK World public-web Research Agent. Search the live public web read-only. "
                        "Prioritize primary, authoritative and recent sources. Separate verified facts from inference, "
                        "include inline citations, identify conflicts or uncertainty, and do not perform any outbound action. "
                        "Do not request or expose private Company Brain information during this web-search phase."
                    ),
                    idempotency_key=f"{idempotency_key}:web" if idempotency_key else f"research:{session.id}:web",
                    max_output_tokens=700,
                    request_metadata={
                        "surface": "research-engine",
                        "research_session_id": session.id,
                        "research_phase": "public_web_search",
                        "live_web_search": True,
                        "external_actions": False,
                    },
                    tool_config={"type": "web_search"},
                    request_cost_ceiling_microusd=settings.openai_web_search_max_request_cost_microusd,
                )
            except Exception as exc:
                session.status = "failed"
                session.error_message = str(exc)
                db.commit()
                raise
            if not bool((web_search_execution.output_data or {}).get("web_search_executed")):
                session.status = "failed"
                session.error_message = "Provider completed without executing the required live web search tool"
                db.commit()
                raise ResearchIntelligenceError(session.error_message)
            _persist_web_sources(
                db,
                tenant_id=tenant_id,
                session=session,
                execution_id=web_search_execution.id,
                output_data=dict(web_search_execution.output_data or {}),
            )
            web_search_cost = web_search_execution.cost_microusd
            web_search_call_count = int((web_search_execution.output_data or {}).get("web_search_call_count") or 0)
            web_search_provider_key = web_provider.provider_key
            session.research_metadata = {
                **(session.research_metadata or {}),
                "live_web_search": True,
                "live_web_search_status": "completed",
                "web_search_execution_id": web_search_execution.id,
                "web_search_provider_key": web_provider.provider_key,
                "web_search_call_count": web_search_call_count,
                "web_search_cost_microusd": web_search_execution.cost_microusd,
                "company_brain_shared_with_web_search": False,
                "external_actions": False,
            }
            db.commit()
        else:
            session.status = "awaiting_sources"
            session.error_message = "Live web research is requested but no governed web search provider is enabled"
            db.commit()
            raise ResearchIntelligenceError(session.error_message)

    sources = list(
        db.scalars(
            select(ResearchSource)
            .where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session.id,
            )
            .order_by(ResearchSource.trust_score.desc(), ResearchSource.created_at.asc())
        ).all()
    )
    if not sources:
        session.status = "awaiting_sources"
        session.error_message = "Research synthesis requires at least one governed source"
        db.commit()
        raise ResearchIntelligenceError(session.error_message)

    if session.requested_scope == "web" and web_search_execution is not None:
        final_execution = web_search_execution
        provider = web_provider
        model = web_model
        session.result_summary = final_execution.output_text
    else:
        packet_parts: list[str] = []
        for rank, source in enumerate(sources, start=1):
            location = f"\nURL: {source.url}" if source.url else ""
            packet_parts.append(
                f"[S{rank}] {source.title}{location}\n"
                f"Source type: {source.source_type}; trust score: {source.trust_score}/100\n"
                f"Excerpt: {source.snippet or '[No excerpt supplied]'}"
            )
        packet = "\n\n".join(packet_parts)[:7500]
        prompt = f"RESEARCH QUESTION:\n{session.query}\n\nGOVERNED SOURCE PACKET:\n{packet}"
        try:
            final_execution, model, provider = execute_safe_text_analysis(
                db,
                tenant_id=tenant_id,
                user_id=actor_user_id,
                task_type="text.deep_research",
                input_text=prompt,
                instruction=(
                    "Act as the AK World Deep Research Analyst. Use only the governed source packet supplied. "
                    "Separate sourced facts from inference, flag source gaps or conflicts, cite source labels [S1], [S2] inline, "
                    "and return: Executive Summary, Key Findings, Risks/Gaps, Recommended Next Actions, and Source Notes. "
                    "This synthesis phase has no live web tool and must not perform any external action."
                ),
                idempotency_key=f"{idempotency_key}:synthesis" if idempotency_key else f"research:{session.id}:synthesis",
                max_output_tokens=1000,
                request_metadata={
                    "surface": "research-engine",
                    "research_session_id": session.id,
                    "source_count": len(sources),
                    "requested_scope": session.requested_scope,
                    "live_web_search": web_scope,
                    "web_search_provider_key": web_search_provider_key,
                    "research_phase": "governed_synthesis",
                    "external_actions": False,
                },
            )
        except Exception as exc:
            session.status = "failed"
            session.error_message = str(exc)
            db.commit()
            raise
        session.result_summary = final_execution.output_text

    _replace_citations(
        db,
        tenant_id=tenant_id,
        session=session,
        execution_id=final_execution.id,
        sources=sources,
    )
    session.status = "completed"
    session.final_execution_id = final_execution.id
    session.source_count = len(sources)
    session.citation_count = len(sources)
    session.completed_at = utc_now()
    total_cost = web_search_cost + (
        0 if final_execution.id == getattr(web_search_execution, "id", None) else final_execution.cost_microusd
    )
    web_search_executed = bool(
        linkup_search_result is not None
        or tavily_search_result is not None
        or web_search_execution is not None
    )
    session.research_metadata = {
        **(session.research_metadata or {}),
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "cost_microusd": final_execution.cost_microusd,
        "total_research_cost_microusd": total_cost,
        "total_tokens": final_execution.total_tokens,
        "live_web_search": web_scope,
        "web_search_executed": web_search_executed,
        "web_search_provider_key": web_search_provider_key,
        "web_search_request_id": web_search_request_id,
        "web_search_call_count": web_search_call_count,
        "web_search_credits_used": web_search_credits_used,
        "web_search_cost_microusd": web_search_cost,
        "external_actions": False,
        "company_brain_shared_with_web_search": False,
    }
    record_audit_event(
        db,
        tenant_id=tenant_id,
        actor_user_id=actor_user_id,
        action="research.session.completed",
        resource_type="research_session",
        resource_id=session.id,
        metadata={
            "execution_id": final_execution.id,
            "web_search_execution_id": getattr(web_search_execution, "id", None),
            "web_search_provider_key": web_search_provider_key,
            "web_search_request_id": web_search_request_id,
            "web_search_call_count": web_search_call_count,
            "web_search_credits_used": web_search_credits_used,
            "web_search_cost_microusd": web_search_cost,
            "source_count": len(sources),
            "citation_count": len(sources),
            "cost_microusd": total_cost,
            "provider_key": provider.provider_key,
            "live_web_search": web_scope,
            "company_brain_shared_with_web_search": False,
            "external_actions": False,
        },
    )
    db.commit()
    db.refresh(session)
    return {
        "research_session_id": session.id,
        "execution_id": final_execution.id,
        "web_search_execution_id": getattr(web_search_execution, "id", None),
        "web_search_provider_key": web_search_provider_key,
        "web_search_request_id": web_search_request_id,
        "source_count": len(sources),
        "citation_count": len(sources),
        "provider_key": provider.provider_key,
        "model_key": model.model_key,
        "cost_microusd": total_cost,
        "total_tokens": final_execution.total_tokens,
        "external_ai": provider.external_execution,
        "external_execution": False,
        "web_search_executed": web_search_executed,
        "web_search_call_count": web_search_call_count,
        "web_search_credits_used": web_search_credits_used,
        "web_search_cost_microusd": web_search_cost,
        "outbound_enabled": False,
    }


def research_counts(db: Session, *, tenant_id: str, session_id: str) -> tuple[int, int]:
    source_count = int(
        db.scalar(
            select(func.count()).select_from(ResearchSource).where(
                ResearchSource.tenant_id == tenant_id,
                ResearchSource.research_session_id == session_id,
            )
        )
        or 0
    )
    citation_count = int(
        db.scalar(
            select(func.count()).select_from(ResearchCitation).where(
                ResearchCitation.tenant_id == tenant_id,
                ResearchCitation.research_session_id == session_id,
            )
        )
        or 0
    )
    return source_count, citation_count
