from __future__ import annotations

from pathlib import Path

from app.services.astra_model_router import ASTRA_ROUTE_MODEL_PREFERENCES
from app.services.astra_task_envelope import build_task_envelope


ROOT = Path(__file__).resolve().parents[3]


def read_repo(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def envelope(*, text: str, capability: str = "chat", mode: str = "smart", **kwargs):
    return build_task_envelope(
        text=text,
        capability=capability,
        mode=mode,
        has_attachments=bool(kwargs.get("has_attachments", False)),
        uses_company_brain=bool(kwargs.get("uses_company_brain", False)),
        uses_web_context=bool(kwargs.get("uses_web_context", False)),
        artifact_requested=bool(kwargs.get("artifact_requested", False)),
        explicit_long_task=bool(kwargs.get("explicit_long_task", False)),
        correction=bool(kwargs.get("correction", False)),
        has_project_context=bool(kwargs.get("has_project_context", False)),
        quality_complexity=str(kwargs.get("quality_complexity", "low")),
    )


def test_short_domain_questions_do_not_become_heavy_just_because_of_domain() -> None:
    text = "Can you explain the best first step for this?"
    for capability in ("chat", "company_ops", "software_builder", "website_builder", "research"):
        decision = envelope(text=text, capability=capability)
        assert decision.tier == "instant"
        assert decision.route_profile_override == "fast"
        assert decision.stream_root_answer is True
        assert decision.max_quality_attempts == 1


def test_tool_context_promotes_to_standard_without_forcing_deep() -> None:
    decision = envelope(text="Please review this and tell me the key point.", has_attachments=True)
    assert decision.tier == "standard"
    assert decision.route_profile_override == "smart"
    assert decision.stream_root_answer is True


def test_explicit_deep_mode_stays_deep() -> None:
    decision = envelope(text="Compare the tradeoffs carefully.", mode="smart_think")
    assert decision.tier == "deep"
    assert decision.stream_root_answer is False
    assert decision.allow_independent_quality_judge is True


def test_artifact_work_is_long_task() -> None:
    decision = envelope(
        text="Create the requested project files.",
        capability="website_builder",
        artifact_requested=True,
        explicit_long_task=True,
    )
    assert decision.tier == "long_task"
    assert decision.long_running is True
    assert decision.stream_root_answer is False


def test_model_preferences_do_not_repeat_same_candidate_within_a_profile() -> None:
    for profile, preferences in ASTRA_ROUTE_MODEL_PREFERENCES.items():
        pairs = [(item.provider_key, item.model_key) for item in preferences]
        assert len(pairs) == len(set(pairs)), profile



def test_root_generation_is_progressively_published_for_interactive_tiers() -> None:
    source = read_repo(
        "apps/api/app/services/research_intelligence.py"
    )

    assert (
        "root_publisher = RunTextPublisher(run_id, stream_token=run_stream_token)"
        in source
    )
    assert "_GuardedInstantStreamPublisher" in source
    assert "instant_stream_publisher" in source
    assert "if task_envelope.stream_root_answer" in source

    assert "max_quality_attempts = task_envelope.max_quality_attempts" in source
    assert "task_envelope.allow_independent_quality_judge" in source

    assert (
        '"astra_execution_tier"'
        in read_repo(
            "apps/api/app/services/astra_task_envelope.py"
        )
    )



def test_frontend_does_not_show_generic_writing_or_working_labels() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    assert "Writing your answer…" not in chat
    assert "Working on it…" not in chat
    assert '>Working…<' not in chat
    assert '>Thinking…<' not in chat
    assert "!streamingText ? <div className={styles.generationProgress}" in chat


def test_post_answer_refresh_failures_are_non_blocking() -> None:
    chat = read_repo("apps/web/components/astra/astra-chat.tsx")
    anchor = chat.index("// The answer is committed at this point.")
    tail = chat[anchor : anchor + 2200]
    assert "void (async () =>" in tail
    assert "Usage refresh is non-blocking" in tail
    assert "Recent-chat refresh is non-blocking" in tail


def test_backend_proxy_does_not_buffer_upstream_response_body() -> None:
    proxy = read_repo("apps/web/app/api/backend/[...path]/route.ts")
    assert "const payload = await response.arrayBuffer()" not in proxy
    assert "new NextResponse(response.body" in proxy
