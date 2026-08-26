from __future__ import annotations

from pathlib import Path

from app.services.ai_provider_control import classify_provider_failure
from app.services.astra_model_router import (
    ASTRA_APPROVED_PROVIDER_KEYS,
    ASTRA_LEGACY_TEXT_PROVIDER_KEYS,
    ASTRA_ROUTE_MODEL_PREFERENCES,
    astra_route_profile,
    model_profile_metadata,
)


REPO = Path(__file__).resolve().parents[3]


def _read(path: str) -> str:
    return (REPO / path).read_text(encoding="utf-8")


def test_all_astra_customer_model_preferences_use_only_owner_approved_providers() -> None:
    assert ASTRA_APPROVED_PROVIDER_KEYS == {
        "agentrouter-adapter",
        "bluesminds-adapter",
    }
    assert "nara-adapter" in ASTRA_LEGACY_TEXT_PROVIDER_KEYS
    assert ASTRA_APPROVED_PROVIDER_KEYS.isdisjoint(ASTRA_LEGACY_TEXT_PROVIDER_KEYS)
    assert ASTRA_ROUTE_MODEL_PREFERENCES
    for preferences in ASTRA_ROUTE_MODEL_PREFERENCES.values():
        assert preferences
        assert all(item.provider_key in ASTRA_APPROVED_PROVIDER_KEYS for item in preferences)


def test_strong_models_are_mapped_to_the_work_they_fit() -> None:
    assert ASTRA_ROUTE_MODEL_PREFERENCES["pro"][0].model_key == "gpt-5.6-sol"
    assert ASTRA_ROUTE_MODEL_PREFERENCES["coding"][0].model_key == "claude-opus-4-8"
    assert ASTRA_ROUTE_MODEL_PREFERENCES["fast"][0].model_key == "claude-opus-4-8"
    assert ASTRA_ROUTE_MODEL_PREFERENCES["vision"][0].model_key == "nvidia/nemotron-nano-12b-v2-vl"
    assert any(
        item.model_key == "gpt-5.6-sol"
        for item in ASTRA_ROUTE_MODEL_PREFERENCES["smart"]
    )
    known_unusable = {
        "nvidia/llama-3.3-nemotron-super-49b-v1",
        "nvidia/llama-3.3-nemotron-super-49b-v1.5",
        "qwen/qwen3.5-397b-a17b",
        "qwen/qwen3-next-80b-a3b-instruct",
        "qwen/qwen3-coder-480b-a35b-instruct",
        "mistralai/mistral-large-3-675b-instruct-2512",
        "mistralai/mistral-medium-3.5-128b",
        "microsoft/phi-4-multimodal-instruct",
    }
    assert all(
        item.model_key not in known_unusable
        for preferences in ASTRA_ROUTE_MODEL_PREFERENCES.values()
        for item in preferences
    )


def test_smart_fast_think_pro_and_specialists_have_different_profiles() -> None:
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart", "astra_capability": "chat"},
        has_images=False,
    ) == "smart"
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart_fast", "astra_capability": "chat"},
        has_images=False,
    ) == "fast"
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart_think", "astra_capability": "chat"},
        has_images=False,
    ) == "reasoning"
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart_pro", "astra_capability": "chat"},
        has_images=False,
    ) == "pro"
    assert astra_route_profile(
        task_type="text.builder_blueprint",
        request_metadata={"agent_mode": "smart", "astra_capability": "website_builder"},
        has_images=False,
    ) == "builder"
    assert astra_route_profile(
        task_type="text.deep_research",
        request_metadata={"agent_mode": "research", "astra_capability": "research"},
        has_images=False,
    ) == "research"
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={"agent_mode": "smart", "astra_capability": "chat"},
        has_images=True,
    ) == "vision"


def test_quality_retry_steps_up_instead_of_rotating_through_cheap_models() -> None:
    assert astra_route_profile(
        task_type="text.safe_analysis",
        request_metadata={
            "agent_mode": "smart",
            "astra_capability": "chat",
            "internal_quality_retry": True,
        },
        has_images=False,
    ) == "recovery"
    assert ASTRA_ROUTE_MODEL_PREFERENCES["recovery"][0].model_key == "gpt-5.6-sol"


def test_discovered_model_metadata_marks_curated_and_vision_models() -> None:
    coder = model_profile_metadata(
        "agentrouter-adapter",
        "claude-opus-4-8",
    )
    assert coder["astra_routing_eligible"] is True
    assert "coding" in coder["astra_capabilities"]

    vision = model_profile_metadata(
        "bluesminds-adapter",
        "nvidia/nemotron-nano-12b-v2-vl",
    )
    assert vision["astra_supports_vision"] is True
    assert "vision" in vision["astra_capabilities"]


def test_gateway_uses_actual_routed_model_and_two_provider_candidate_selector() -> None:
    source = _read("apps/api/app/services/ai_gateway.py")
    assert "def configured_adapter_for_route(" in source
    assert "model=model.model_key" in source
    assert "def select_astra_route_candidates(" in source
    assert '"astra_two_provider_only": is_astra_customer' in source
    assert "ASTRA_APPROVED_PROVIDER_KEYS" in source


def test_runtime_provider_default_is_stable_when_full_catalog_is_synced() -> None:
    source = _read("apps/api/app/services/platform_secrets.py")
    assert 'metadata.get("default_model_key")' in source
    assert "AIModelCatalog.model_key == configured_model_key" in source


def test_public_progress_and_failure_copy_do_not_expose_internal_provider_workflow() -> None:
    frontend = _read("apps/web/components/astra/astra-chat.tsx")
    research = _read("apps/api/app/services/research_intelligence.py")
    assert "Understanding your request" not in frontend
    assert "Writing your answer…" not in frontend
    assert "Working on it…" not in frontend
    assert "Reviewing the relevant context" not in frontend
    assert "Request sending" not in frontend
    assert "Sending request" not in frontend
    assert "Request sent" not in frontend
    assert "I couldn’t complete this answer cleanly" not in research
    assert 'label="Checking the result"' in research
    assert 'label="Improving the answer"' in research


def test_astra_router_is_scoped_to_public_astra_surface_not_every_subscription_tenant() -> None:
    source = _read("apps/api/app/services/ai_gateway.py")
    assert 'is_astra_customer = str((request_metadata or {}).get("surface") or "").startswith("astra")' in source
    assert 'or str(plan_code).startswith("astra_")' not in source


def test_owner_provider_controls_keep_default_model_stable_after_full_catalog_sync() -> None:
    source = _read("apps/api/app/api/routes/commercial_admin.py")
    assert "def _provider_default_model(" in source
    assert 'metadata["default_model_key"] = requested_model_key' in source
    assert 'allowed = {"nara", "agentrouter", "bluesminds"}' in source


def test_frontend_never_echoes_unknown_backend_model_or_provider_errors() -> None:
    frontend = _read("apps/web/components/astra/astra-chat.tsx")
    assert "Never pass arbitrary backend/infrastructure wording into the customer chat" in frontend
    assert "approved ai models" in frontend
    assert 'return message;' not in frontend[frontend.index("function friendlyRequestError"):frontend.index("function responseLooksComplete")]


def test_provider_failure_classifier_distinguishes_quota_and_retired_models() -> None:
    assert classify_provider_failure("HTTP 402: Insufficient credits. Please top up your balance.")[0] == "quota"
    assert classify_provider_failure("HTTP 429: Insufficient credits. Please top up your balance.")[0] == "quota"
    assert classify_provider_failure("HTTP 410: model has reached its end of life")[0] == "model_retired"
    assert classify_provider_failure("BluesMinds returned a non-JSON response")[0] == "model_transport"
    assert classify_provider_failure("BluesMinds returned no text output")[0] == "model_transport"
