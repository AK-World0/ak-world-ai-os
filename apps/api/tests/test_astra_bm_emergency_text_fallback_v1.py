from __future__ import annotations

from pathlib import Path

from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    model_profile_metadata,
    route_preferences,
)


EMERGENCY_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"

GENERAL_PROFILES = (
    "fast",
    "smart",
    "reasoning",
    "pro",
    "business",
    "recovery",
)

UNQUALIFIED_SPECIALIST_PROFILES = (
    "coding",
    "builder",
    "research",
    "creative",
    "vision",
    "quality_judge",
)


def test_emergency_model_is_last_resort_general_text_only() -> None:
    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }

    for profile in GENERAL_PROFILES:
        preferences = route_preferences(profile)
        pairs = [
            (item.provider_key, item.model_key)
            for item in preferences
        ]

        assert pairs[-1] == (
            "bluesminds-adapter",
            EMERGENCY_MODEL,
        )

        assert all(
            provider == "agentrouter-adapter"
            for provider, _model in pairs[:-1]
        )

    for profile in UNQUALIFIED_SPECIALIST_PROFILES:
        assert all(
            not (
                item.provider_key == "bluesminds-adapter"
                and item.model_key == EMERGENCY_MODEL
            )
            for item in route_preferences(profile)
        )


def test_primary_agentrouter_assignments_are_preserved() -> None:
    assert route_preferences("fast")[0].model_key == "claude-opus-4-8"
    assert route_preferences("smart")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("reasoning")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("pro")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("business")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("recovery")[0].model_key == "gpt-5.6-sol"


def test_route_matrix_drives_survivor_catalog_metadata() -> None:
    metadata = model_profile_metadata(
        "bluesminds-adapter",
        EMERGENCY_MODEL,
    )

    assert metadata["astra_routing_eligible"] is True

    assert set(
        metadata["astra_route_profiles"]
    ) == set(GENERAL_PROFILES)

    assert metadata["astra_supports_vision"] is False

    capabilities = set(
        metadata["astra_capabilities"]
    )

    assert "reasoning" in capabilities
    assert "fast" in capabilities
    assert "multilingual" in capabilities
    assert "coding" not in capabilities


def test_qualified_survivor_has_model_specific_reliable_fast_cap() -> None:
    api_root = Path(__file__).resolve().parents[1]

    gateway = (
        api_root
        / "app"
        / "services"
        / "ai_gateway.py"
    ).read_text(
        encoding="utf-8"
    )

    assert (
        f'model.model_key\n'
        f'                        == "{EMERGENCY_MODEL}"'
        in gateway
    )

    assert "attempt_cap_seconds = 15.0" in gateway
    assert "attempt_cap_seconds = 3.5" in gateway


def test_retired_old_bluesminds_text_routes_stay_out() -> None:
    retired = {
        "nvidia/llama-3.3-nemotron-super-49b-v1",
        "nvidia/llama-3.3-nemotron-super-49b-v1.5",
    }

    for profile in (
        *GENERAL_PROFILES,
        *UNQUALIFIED_SPECIALIST_PROFILES,
    ):
        assert all(
            item.model_key not in retired
            for item in route_preferences(profile)
        )
