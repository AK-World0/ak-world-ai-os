from __future__ import annotations

from app.core.config import Settings
from app.services.ai_gateway import _ordered_provider_keys, _provider_specs
from app.services.platform_secrets import PROVIDER_SETTING_MAP, SECRET_FIELD_MAP


def test_new_router_providers_are_available_without_changing_legacy_default_order() -> None:
    settings = Settings(app_env="test")
    assert settings.astra_free_provider_order == [
        "groq",
        "google",
        "cloudflare",
        "openrouter",
        "openai_free",
    ]
    ordered = _ordered_provider_keys(
        settings=settings,
        plan_code="astra_free",
        active_provider_keys={"nara", "agentrouter", "bluesminds"},
    )
    assert ordered == []


def test_nara_openai_compatible_adapter_can_be_configured() -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        nara_enabled=True,
        nara_api_key="nara-test-key",
        nara_api_base_url="https://router.bynara.id/v1",
        nara_model="test-model",
        ai_primary_text_provider="nara",
    )
    # Network calls are deliberately excluded from unit tests.
    specs = {row[0]: row for row in _provider_specs(settings)}
    assert specs["nara-adapter"][3] == "active"
    assert specs["nara-adapter"][2] == "nara_chat_completions"
    assert specs["nara-adapter"][5]["quota_fallback_on_429"] is True


def test_agentrouter_and_bluesminds_provider_specs_are_supported() -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        agentrouter_enabled=True,
        agentrouter_api_key="agentrouter-test-key",
        agentrouter_api_base_url="https://agentrouter.org",
        agentrouter_model="claude-opus-5",
        agentrouter_input_cost_microusd_per_1k=2000,
        agentrouter_output_cost_microusd_per_1k=10000,
        bluesminds_enabled=True,
        bluesminds_api_key="bluesminds-test-key",
        bluesminds_api_base_url="https://bluesminds.example/v1",
        bluesminds_model="gpt-oss-120b",
        ai_primary_text_provider="agentrouter",
    )
    specs = {row[0]: row for row in _provider_specs(settings)}
    assert specs["agentrouter-adapter"][3] == "active"
    assert specs["agentrouter-adapter"][2] == "agentrouter_anthropic_messages"
    assert specs["agentrouter-adapter"][5]["api_family"] == "claude_code_cli"
    assert specs["bluesminds-adapter"][3] == "active"
    assert specs["bluesminds-adapter"][2] == "bluesminds_chat_completions"


def test_new_provider_secrets_live_in_encrypted_platform_secret_map() -> None:
    assert SECRET_FIELD_MAP[("ai:nara", "api_key")] == "nara_api_key"
    assert SECRET_FIELD_MAP[("ai:agentrouter", "api_key")] == "agentrouter_api_key"
    assert SECRET_FIELD_MAP[("ai:bluesminds", "api_key")] == "bluesminds_api_key"
    assert PROVIDER_SETTING_MAP["nara-adapter"]["enabled"] == "nara_enabled"
    assert PROVIDER_SETTING_MAP["agentrouter-adapter"]["enabled"] == "agentrouter_enabled"
    assert PROVIDER_SETTING_MAP["bluesminds-adapter"]["enabled"] == "bluesminds_enabled"


def test_paid_primary_provider_accepts_new_router_names() -> None:
    for key in ("nara", "agentrouter", "bluesminds"):
        settings = Settings(app_env="test", ai_primary_text_provider=key)
        assert settings.ai_primary_text_provider == key


def test_agentrouter_non_claude_model_uses_official_codex_responses_adapter() -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        ai_primary_text_provider="agentrouter",
        agentrouter_enabled=True,
        agentrouter_api_key="agentrouter-test-key",
        agentrouter_api_base_url="https://agentrouter.org",
        agentrouter_model="gpt-5.6-sol",
        agentrouter_input_cost_microusd_per_1k=6000,
        agentrouter_output_cost_microusd_per_1k=36000,
    )
    specs = {row[0]: row for row in _provider_specs(settings)}
    assert specs["agentrouter-adapter"][2] == "agentrouter_codex_responses"
    assert specs["agentrouter-adapter"][5]["api_family"] == "codex_responses_cli"
    assert specs["agentrouter-adapter"][5]["transport"] == "official_codex_responses"
