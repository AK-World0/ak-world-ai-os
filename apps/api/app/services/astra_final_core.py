from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class AstraModeProfile:
    key: str
    family: str
    label: str
    description: str
    quality_preference: str | None = None
    deep_research: bool = False


_MODE_PROFILES: dict[str, AstraModeProfile] = {
    "smart": AstraModeProfile(
        key="smart",
        family="smart",
        label="Astra Smart",
        description="Automatically choose the clearest useful approach.",
    ),
    "smart_fast": AstraModeProfile(
        key="smart_fast",
        family="smart",
        label="Fast",
        description="Quick, concise everyday answers.",
        quality_preference="fast",
    ),
    "smart_think": AstraModeProfile(
        key="smart_think",
        family="smart",
        label="Think",
        description="More deliberate reasoning for nuanced questions.",
        quality_preference="balanced",
    ),
    "smart_pro": AstraModeProfile(
        key="smart_pro",
        family="smart",
        label="Pro",
        description="Highest-quality Astra workflow for demanding paid work.",
        quality_preference="max",
    ),
    "research": AstraModeProfile(
        key="research",
        family="research",
        label="Research Agent",
        description="Evidence-aware analysis and comparison.",
        quality_preference="max",
    ),
    "research_deep": AstraModeProfile(
        key="research_deep",
        family="research",
        label="Deep Research",
        description="Multi-query verified research with source discipline.",
        quality_preference="max",
        deep_research=True,
    ),
    "coding": AstraModeProfile(
        key="coding",
        family="coding",
        label="Coding Agent",
        description="Complete code, debugging and technical plans.",
        quality_preference="max",
    ),
    "coding_quick_fix": AstraModeProfile(
        key="coding_quick_fix",
        family="coding",
        label="Quick Fix",
        description="Focused code repair with minimal overhead.",
        quality_preference="fast",
    ),
    "coding_build": AstraModeProfile(
        key="coding_build",
        family="coding",
        label="Build",
        description="Complete implementation with runnable files.",
        quality_preference="max",
    ),
    "coding_debug": AstraModeProfile(
        key="coding_debug",
        family="coding",
        label="Debug & Review",
        description="Root-cause analysis, review and repair.",
        quality_preference="max",
    ),
    "coding_architect": AstraModeProfile(
        key="coding_architect",
        family="coding",
        label="Architect",
        description="Complex system architecture and end-to-end build planning.",
        quality_preference="max",
    ),
    "files_analyze": AstraModeProfile(
        key="files_analyze",
        family="files",
        label="Analyze Files",
        description="Read supplied files and route them to the right specialist.",
        quality_preference="balanced",
    ),
    "business": AstraModeProfile(
        key="business",
        family="business",
        label="Business Agent",
        description="Operations, growth and decision support.",
        quality_preference="max",
    ),
}


def normalize_agent_mode(value: object) -> str:
    key = str(value or "smart").strip().casefold().replace("-", "_")
    aliases = {
        "fast": "smart_fast",
        "balanced": "smart_think",
        "think": "smart_think",
        "pro": "smart_pro",
        "deep_research": "research_deep",
        "quick_fix": "coding_quick_fix",
        "build": "coding_build",
        "debug": "coding_debug",
        "review": "coding_debug",
        "architect": "coding_architect",
        "analyze": "files_analyze",
        "analyse": "files_analyze",
        "files": "files_analyze",
    }
    key = aliases.get(key, key)
    return key if key in _MODE_PROFILES else "smart"


def mode_profile(value: object) -> AstraModeProfile:
    return _MODE_PROFILES[normalize_agent_mode(value)]


def mode_family(value: object) -> str:
    return mode_profile(value).family


def mode_quality_preference(value: object) -> str | None:
    return mode_profile(value).quality_preference


def is_deep_research_mode(value: object) -> bool:
    return mode_profile(value).deep_research


def mode_instruction(value: object) -> str:
    profile = mode_profile(value)
    instructions = {
        "smart": "Use balanced general intelligence and choose the clearest useful approach.",
        "smart_fast": "Prioritize speed and concision while still answering the actual request correctly.",
        "smart_think": "Reason more deliberately, check assumptions, and explain only the parts that materially help.",
        "smart_pro": "Use the strongest paid-quality reasoning and verification available, but keep simple answers focused and conversational.",
        "research": "Separate facts from assumptions, compare evidence, and cite supplied sources accurately.",
        "research_deep": (
            "Run a rigorous multi-source research workflow: decompose the question, compare independent evidence, "
            "prefer primary or authoritative sources, identify disagreement, and cite supplied source numbers accurately."
        ),
        "coding": "Produce complete, secure, runnable code with concise setup and verification steps.",
        "coding_quick_fix": "Find the likely root cause quickly and return the smallest complete safe fix with a verification step.",
        "coding_build": "Build complete mutually consistent files and include the setup and validation needed to run them.",
        "coding_debug": "Diagnose from evidence first, explain the root cause briefly, then provide the complete corrected implementation.",
        "coding_architect": (
            "Act as a principal architect: define boundaries, interfaces, data flow, security, testing, deployment and rollback, "
            "then produce an implementation-ready result."
        ),
        "files_analyze": "Inspect the supplied files first, infer the correct specialist task from their content, and ground the answer in that evidence.",
        "business": "Give practical business operations, sales, marketing, planning and decision support.",
    }
    return f"Act as {profile.label}. {instructions[profile.key]}"


def research_query_plan(prompt: str, *, mode: object, max_queries: int = 3) -> list[str]:
    clean = " ".join((prompt or "").split()).strip()
    if not clean:
        return []
    limit = max(1, min(int(max_queries), 3))
    values = [clean]
    if is_deep_research_mode(mode):
        values.extend([
            f"{clean} official primary sources",
            f"{clean} independent evidence comparison",
        ])
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        candidate = value[:900].strip()
        key = candidate.casefold()
        if candidate and key not in seen:
            seen.add(key)
            deduped.append(candidate)
        if len(deduped) >= limit:
            break
    return deduped


@dataclass(frozen=True)
class ContextPack:
    text: str
    section_count: int
    characters: int
    fingerprint: str


def _context_priority(value: str) -> int:
    upper = value.lstrip().upper()
    if upper.startswith("APPROVED COMPANY BRAIN EVIDENCE"):
        return 100
    if upper.startswith("TEMPORARY USER ATTACHMENT CONTENT"):
        return 95
    if upper.startswith("DURABLE ASTRA PROJECT CONTEXT"):
        return 90
    if upper.startswith("LIVE PUBLIC WEB EVIDENCE"):
        return 85
    if upper.startswith("RELEVANT ASTRA USER MEMORY"):
        return 70
    return 50


def pack_context_sections(sections: list[str], *, max_chars: int) -> ContextPack:
    budget = max(0, int(max_chars))
    if not sections or budget <= 0:
        return ContextPack(text="", section_count=0, characters=0, fingerprint="")

    unique: list[tuple[int, int, str]] = []
    seen_hashes: set[str] = set()
    for index, raw in enumerate(sections):
        value = (raw or "").strip()
        if not value:
            continue
        collapsed = " ".join(value.split())
        digest = hashlib.sha256(collapsed.encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        unique.append((_context_priority(value), index, value))

    unique.sort(key=lambda item: (-item[0], item[1]))
    packed: list[str] = []
    remaining = budget
    separator_cost = 2
    for _priority, _index, value in unique:
        if remaining < 160:
            break
        allowance = remaining - (separator_cost if packed else 0)
        if allowance <= 0:
            break
        if len(value) > allowance:
            if allowance < 300:
                continue
            marker = "\n...[context compacted]...\n"
            usable = max(0, allowance - len(marker))
            head = max(120, usable * 2 // 3)
            tail = max(0, usable - head)
            value = value[:head] + marker + (value[-tail:] if tail else "")
        packed.append(value)
        remaining -= len(value) + (separator_cost if len(packed) > 1 else 0)

    text = "\n\n".join(packed)[:budget]
    fingerprint = hashlib.sha256(text.encode("utf-8")).hexdigest() if text else ""
    return ContextPack(
        text=text,
        section_count=len(packed),
        characters=len(text),
        fingerprint=fingerprint,
    )
