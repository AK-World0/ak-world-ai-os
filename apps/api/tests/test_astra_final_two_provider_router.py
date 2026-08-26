from __future__ import annotations

from app.services.ai_gateway import _ordered_provider_keys
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    ASTRA_ROUTE_MODEL_PREFERENCES,
    route_preferences,
)


class _Settings:
    ai_primary_text_provider = "agentrouter"
    astra_free_provider_order = ["bluesminds", "agentrouter", "nara"]
    astra_free_openai_emergency_enabled = False


def test_final_two_provider_boundary() -> None:
    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }
    for preferences in ASTRA_ROUTE_MODEL_PREFERENCES.values():
        assert all(
            item.provider_key in ASTRA_APPROVED_PROVIDER_KEYS
            for item in preferences
        )
        assert all(
            item.model_key != "nvidia/nemotron-3-super-120b-a12b"
            for item in preferences
        )


def test_final_qualified_matrix() -> None:
    assert route_preferences("fast")[0].model_key == "claude-opus-4-8"
    assert route_preferences("reasoning")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("pro")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("research")[0].model_key == "gpt-5.6-sol"
    assert route_preferences("coding")[0].model_key == "claude-opus-4-8"
    assert route_preferences("builder")[0].model_key == "claude-opus-4-8"

    qualified_text_profiles = (
        "fast",
        "smart",
        "reasoning",
        "pro",
        "coding",
        "builder",
        "research",
        "business",
        "creative",
        "recovery",
        "quality_judge",
    )

    for profile in qualified_text_profiles:
        preferences = route_preferences(profile)

        assert any(
            item.provider_key == "agentrouter-adapter"
            and item.model_key == "claude-opus-5"
            for item in preferences
        )

        assert all(
            not (
                item.provider_key == "bluesminds-adapter"
                and item.model_key in {
                    "nvidia/llama-3.3-nemotron-super-49b-v1",
                    "nvidia/llama-3.3-nemotron-super-49b-v1.5",
                }
            )
            for item in preferences
        )


def test_astra_plan_policy_excludes_nara() -> None:
    active = {"nara", "agentrouter", "bluesminds"}
    assert _ordered_provider_keys(
        settings=_Settings(),
        plan_code="astra_free",
        active_provider_keys=active,
    ) == ["bluesminds", "agentrouter"]
    assert _ordered_provider_keys(
        settings=_Settings(),
        plan_code="astra_pro",
        active_provider_keys=active,
    ) == ["agentrouter", "bluesminds"]
