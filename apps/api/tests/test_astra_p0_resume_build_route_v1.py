from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def read(relative: str) -> str:
    return (
        ROOT / relative
    ).read_text(
        encoding="utf-8"
    )


def test_coding_specialists_receive_explicit_route_authority() -> None:
    source = read(
        "apps/api/app/services/research_intelligence.py"
    )

    for mapping in (
        '"coding": "coding"',
        '"coding_quick_fix": "coding"',
        '"coding_build": "builder"',
        '"coding_debug": "coding"',
        '"coding_architect": "coding"',
    ):
        assert mapping in source

    assert (
        'turn_metadata["astra_selected_specialist_locked"] = True'
        in source
    )

    assert (
        'turn_metadata["astra_route_profile_override"]'
        in source
    )


def test_coding_specialist_cannot_become_poster_in_executor() -> None:
    source = read(
        "apps/api/app/services/research_intelligence.py"
    )

    assert (
        'poster_action = "none"'
        in source
    )

    assert (
        'poster_request_text = ""'
        in source
    )

    assert (
        "and not coding_specialist_mode"
        in source
    )


def test_coding_specialist_cannot_become_image_before_quota_gate() -> None:
    source = read(
        "apps/api/app/api/routes/intelligence.py"
    )

    assert (
        "coding_specialist_selected"
        in source
    )

    assert (
        "not coding_specialist_selected"
        in source
    )

    for mode in (
        "coding",
        "coding_quick_fix",
        "coding_build",
        "coding_debug",
        "coding_architect",
    ):
        assert f'"{mode}"' in source


def test_frontend_partial_recovery_does_not_invent_resume() -> None:
    source = read(
        "apps/web/components/astra/astra-chat.tsx"
    )

    assert (
        "manual_continuation_required: !complete"
        not in source
    )

    assert (
        "manual_continuation_required: false"
        in source
    )

    block_start = source.index(
        "const recovered: UiMessage"
    )

    block_end = source.index(
        "responseFinalizedRef.current",
        block_start,
    )

    block = source[
        block_start:
        block_end
    ]

    assert (
        "truncated: false"
        in block
    )


def test_backend_resume_authority_was_not_reimplemented_here() -> None:
    source = read(
        "apps/web/components/astra/astra-chat.tsx"
    )

    # Durable backend metadata remains the source for legitimate Resume.
    assert (
        "function messageTruncated"
        in source
    )

    assert (
        "metadata?.manual_continuation_required === true"
        in source
    )
