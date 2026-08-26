from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIWorkspaceConversation, Project
from app.services.astra_final_core import mode_quality_preference
from app.services.astra_memory import is_safe_memory_candidate

PROJECT_ID_METADATA_KEY = "astra_project_id"
PROJECT_NAME_METADATA_KEY = "astra_project_name"
PROJECT_MEMORY_METADATA_KEY = "astra_project_memory_v1"
CONVERSATION_MILESTONE_METADATA_KEY = "astra_free_project_milestone_v1"

_HEAVY_CAPABILITIES = {"research", "company_ops", "website_builder", "software_builder"}
_SENSITIVE_RE = re.compile(
    r"(?:\b(?:password|passcode|pin|otp|api[ _-]?key|client[ _-]?secret|private[ _-]?key)\b|"
    r"\bsk-[A-Za-z0-9_-]{16,}\b|\bAKIA[0-9A-Z]{16}\b|(?:\d[ -]*?){13,19})",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FreeProjectDecision:
    stage: str
    project_id: str | None
    persisted: bool

    @property
    def milestone(self) -> bool:
        return self.stage == "milestone"

    @property
    def gated(self) -> bool:
        return self.stage == "gated"


def utc_now() -> datetime:
    return datetime.now(UTC)


def conversation_project_id(conversation: AIWorkspaceConversation) -> str | None:
    metadata = dict(conversation.conversation_metadata or {})
    value = str(metadata.get(PROJECT_ID_METADATA_KEY) or "").strip()
    return value or None


def project_for_conversation(
    db: Session,
    *,
    tenant_id: str,
    conversation: AIWorkspaceConversation,
) -> Project | None:
    project_id = conversation_project_id(conversation)
    if not project_id:
        return None
    return db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.tenant_id == tenant_id,
        )
    )


def bind_project_metadata(
    db: Session,
    *,
    tenant_id: str,
    project_id: str | None,
    metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    clean = dict(metadata or {})
    clean.pop(PROJECT_ID_METADATA_KEY, None)
    clean.pop(PROJECT_NAME_METADATA_KEY, None)
    if not project_id:
        return clean

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.tenant_id == tenant_id,
        )
    )
    if project is None:
        raise ValueError("Project not found")

    clean[PROJECT_ID_METADATA_KEY] = project.id
    clean[PROJECT_NAME_METADATA_KEY] = project.name
    clean["astra_project_memory_version"] = 1
    return clean


def _memory_record(project: Project) -> dict[str, Any]:
    metadata = dict(project.project_metadata or {})
    current = metadata.get(PROJECT_MEMORY_METADATA_KEY)
    if isinstance(current, dict) and int(current.get("version") or 0) == 1:
        return dict(current)
    return {
        "version": 1,
        "summary_blocks": [],
        "free_heavy_milestone_completed": False,
        "updated_at": None,
    }


def project_context_text(project: Project, *, max_chars: int = 2400) -> str:
    memory = _memory_record(project)
    blocks = [
        str(item).strip()
        for item in list(memory.get("summary_blocks") or [])
        if str(item).strip()
    ][-8:]
    header = (
        f"PROJECT: {project.name}\n"
        f"PROJECT STATUS: {project.status}\n"
        f"PROJECT DESCRIPTION: {project.description.strip() or '[No description supplied]'}"
    )
    if not blocks:
        return header[:max_chars]
    combined = header + "\nPROJECT MEMORY:\n" + "\n".join(f"- {item}" for item in blocks)
    if len(combined) <= max_chars:
        return combined
    marker = "\n...[older project memory compacted]...\n"
    available = max(0, max_chars - len(marker))
    return combined[: available // 3] + marker + combined[-(available - available // 3):]


def free_project_decision(
    *,
    conversation: AIWorkspaceConversation,
    project: Project | None,
    free_plan: bool,
    heavy_request: bool,
) -> FreeProjectDecision:
    if not free_plan:
        return FreeProjectDecision(stage="normal", project_id=project.id if project else None, persisted=False)

    conversation_metadata = dict(conversation.conversation_metadata or {})
    conversation_done = bool(
        isinstance(conversation_metadata.get(CONVERSATION_MILESTONE_METADATA_KEY), dict)
        and conversation_metadata[CONVERSATION_MILESTONE_METADATA_KEY].get("completed") is True
    )

    project_done = False
    if project is not None:
        project_done = bool(_memory_record(project).get("free_heavy_milestone_completed"))

    if conversation_done or project_done:
        return FreeProjectDecision(stage="gated", project_id=project.id if project else None, persisted=True)

    if not heavy_request:
        return FreeProjectDecision(stage="normal", project_id=project.id if project else None, persisted=False)

    return FreeProjectDecision(stage="milestone", project_id=project.id if project else None, persisted=project is not None)


def free_project_gate_message(language: str) -> str:
    if language == "roman_ur":
        return (
            "Is substantial project ka Free milestone complete ho chuka hai. Aapka usable project context aur progress "
            "safe hai; isi project ki remaining advanced completion paid Astra plan par continue hoti hai. "
            "Normal unrelated Free chat abhi bhi available hai."
        )
    if language == "ur":
        return (
            "اس بڑے پروجیکٹ کا فری مائل اسٹون مکمل ہو چکا ہے۔ قابلِ استعمال پروجیکٹ کانٹیکسٹ اور پیش رفت محفوظ ہے؛ "
            "اسی پروجیکٹ کی باقی ایڈوانسڈ تکمیل پیڈ آسٹرا پلان پر جاری ہوتی ہے۔ عام غیر متعلقہ فری چیٹ اب بھی دستیاب ہے۔"
        )
    if language == "hi":
        return (
            "इस बड़े प्रोजेक्ट का Free milestone पूरा हो चुका है। उपयोगी project context और progress सुरक्षित है; "
            "इसी project की बाकी advanced completion paid Astra plan पर जारी होती है। सामान्य unrelated Free chat अभी भी उपलब्ध है।"
        )
    return (
        "This substantial project's Free milestone is complete. Your usable project context and progress are preserved; "
        "the remaining advanced completion for this project continues on a paid Astra plan. Normal unrelated Free chat remains available."
    )


def milestone_instruction(language: str) -> str:
    prefix = {
        "roman_ur": "Free Plan par is substantial project ka pehla meaningful milestone deliver karo.",
        "ur": "فری پلان پر اس بڑے پروجیکٹ کا پہلا بامعنی مائل اسٹون فراہم کریں۔",
        "hi": "Free Plan पर इस बड़े project का पहला meaningful milestone दें।",
    }.get(language, "Deliver the first meaningful milestone of this substantial project on the Free plan.")
    return (
        prefix
        + " Target roughly 50-70% of a genuinely useful first-stage outcome, not a thin blueprint. "
        "Produce a self-contained usable milestone: concrete decisions, architecture, analysis, or a coherent functional slice as appropriate. "
        "Never intentionally break code, stop mid-file, leave an open code fence, or pretend unfinished work is complete. "
        "State clearly what this milestone accomplished and what advanced continuation remains. "
        "Do not perform external actions or claim deployment/publishing unless separately verified."
    )


def semantic_task_type(*, capability: str, use_company_brain: bool) -> str:
    if use_company_brain:
        return "text.company_brain_analysis"
    if capability == "research":
        return "text.deep_research"
    if capability in {"website_builder", "software_builder"}:
        return "text.builder_blueprint"
    if capability == "company_ops":
        return "text.company_operating_plan"
    return "text.safe_analysis"


def adaptive_quality_mode(*, capability: str, free_plan: bool, input_text: str, mode: str = "smart") -> str:
    preference = mode_quality_preference(mode)
    if free_plan:
        # Free chat must still feel instant for lightweight conversation. Explicit
        # Think keeps deliberate behavior; explicit Fast remains fast. Heavy work
        # stays balanced and is governed separately by the project milestone gate.
        if preference == "fast":
            return "fast" if len(input_text or "") <= 1600 else "balanced"
        if preference in {"balanced", "max"}:
            return "balanced"
        if capability == "chat" and len((input_text or "").strip()) <= 96:
            return "fast"
        return "balanced"
    if preference == "fast":
        return "fast" if len(input_text or "") <= 1600 else "balanced"
    if preference == "max":
        return "max"
    if preference == "balanced":
        return "balanced"
    if capability in _HEAVY_CAPABILITIES:
        return "max"
    if len(input_text) <= 48:
        return "fast"
    return "balanced"


def research_source_instruction(*, source_count: int, official_only: bool = False) -> str:
    if source_count <= 0:
        if official_only:
            return (
                "The user requires official/primary sources, but no qualifying official source was verified. "
                "State 'Not Verified' for claims that require that evidence. Do not substitute blogs, aggregators, "
                "third-party pages, guessed URLs or invented citations. You may still provide clearly labeled general reasoning."
            )
        return (
            "Do not invent citations or claim live evidence that was not supplied. "
            "Clearly distinguish general reasoning from verified source-backed findings."
        )
    official_rule = (
        "The user requested official/primary sources only. Treat every supplied WEB SOURCE as qualifying official evidence; "
        "do not add or imply third-party evidence. "
        if official_only
        else ""
    )
    return (
        official_rule
        + "The supplied LIVE PUBLIC WEB EVIDENCE uses numbered WEB SOURCE blocks. "
        "For factual claims derived from that evidence, cite the matching source inline as [1], [2], etc. "
        "Never fabricate a source number, URL, quotation, publication detail, or evidence not present in the supplied blocks. "
        "If sources conflict or do not support a claim, say so. For time-sensitive claims, identify that the evidence was checked in this run."
    )


def update_project_memory(
    *,
    conversation: AIWorkspaceConversation,
    project: Project | None,
    user_text: str,
    assistant_text: str,
    quality_passed: bool,
    correction: bool,
    milestone_completed: bool,
    language: str,
) -> None:
    now = utc_now().isoformat()

    conversation_metadata = dict(conversation.conversation_metadata or {})
    if milestone_completed:
        conversation_metadata[CONVERSATION_MILESTONE_METADATA_KEY] = {
            "version": 1,
            "completed": True,
            "completed_at": now,
        }
    conversation.conversation_metadata = conversation_metadata

    if project is None:
        return

    project_metadata = dict(project.project_metadata or {})
    memory = _memory_record(project)
    blocks = [
        str(item).strip()
        for item in list(memory.get("summary_blocks") or [])
        if str(item).strip()
    ]

    normalized_user = " ".join(user_text.strip().split())
    normalized_answer = " ".join(assistant_text.strip().split())

    safe_user = bool(
        normalized_user
        and not _SENSITIVE_RE.search(normalized_user)
        and is_safe_memory_candidate(normalized_user)
    )
    safe_answer = bool(normalized_answer and not _SENSITIVE_RE.search(normalized_answer))

    if correction and safe_user:
        blocks.append(f"User correction overrides conflicting prior project assumptions: {normalized_user[:420]}")
    elif quality_passed and safe_user:
        focus = normalized_answer[:360] if safe_answer else "Accepted answer contained sensitive material and was not persisted."
        blocks.append(f"Confirmed project goal: {normalized_user[:420]} | Accepted focus: {focus}")
    elif safe_user:
        blocks.append(f"Open project request: {normalized_user[:420]}")

    memory.update(
        {
            "version": 1,
            "summary_blocks": blocks[-8:],
            "preferred_language": language,
            "updated_at": now,
        }
    )
    if milestone_completed:
        memory["free_heavy_milestone_completed"] = True
        memory["free_heavy_milestone_completed_at"] = now

    project_metadata[PROJECT_MEMORY_METADATA_KEY] = memory
    project.project_metadata = project_metadata
