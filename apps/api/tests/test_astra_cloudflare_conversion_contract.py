from __future__ import annotations

from pathlib import Path

import httpx

from app.core.config import Settings
from app.services.ai_gateway import _provider_specs, configured_adapters
from app.services.ai_provider_adapters import OpenAICompatibleChatAdapter


def test_cloudflare_workers_ai_adapter_uses_account_scoped_openai_endpoint(monkeypatch) -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        ai_primary_text_provider="cloudflare",
        cloudflare_workers_ai_enabled=True,
        cloudflare_account_id="account-123",
        cloudflare_api_token="token-123",
        cloudflare_model="@cf/openai/gpt-oss-120b",
    )
    monkeypatch.setattr("app.services.ai_gateway.get_settings", lambda: settings)
    adapters = configured_adapters()
    adapter = adapters["cloudflare_workers_ai_chat_completions"]
    assert adapter.provider_name == "Cloudflare Workers AI"
    assert adapter.api_base_url == "https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1"
    assert adapter.model == "@cf/openai/gpt-oss-120b"


def test_cloudflare_replaces_zen_as_the_active_third_free_provider(monkeypatch) -> None:
    settings = Settings(
        app_env="test",
        ai_external_providers_enabled=True,
        ai_primary_text_provider="cloudflare",
        cloudflare_workers_ai_enabled=True,
        cloudflare_account_id="account-123",
        cloudflare_api_token="token-123",
        zen_enabled=False,
    )
    monkeypatch.setattr("app.services.ai_gateway.get_settings", lambda: settings)
    specs = {item[0]: item for item in _provider_specs()}
    assert settings.astra_free_provider_order == [
        "groq",
        "google",
        "cloudflare",
        "openrouter",
        "openai_free",
    ]
    assert specs["cloudflare-adapter"][3] == "active"
    assert specs["cloudflare-adapter"][5]["priority"] == 3
    assert specs["zen-adapter"][3] == "disabled"
    assert specs["zen-adapter"][5]["replaced_by"] == "cloudflare-adapter"


def test_free_conversion_ui_is_non_blocking_localized_and_tiered() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    chat = (repo_root / "apps/web/components/astra/astra-chat.tsx").read_text(encoding="utf-8")
    css = (repo_root / "apps/web/components/astra/astra-chat.module.css").read_text(encoding="utf-8")
    assert "UPGRADE_REMINDER_SESSION_KEY" in chat
    assert "showUpgradeReminder" in chat
    assert 'tier: "first" | "soft" | "strong" | "limit" | "power"' in chat
    assert "Premium Power discover karein" in chat
    assert 'role="status" aria-live="polite"' in chat
    assert "setPricingOpen(true)" in chat
    assert ".upgradeToast" in css
    assert "position: fixed" in css
    assert "astraUpgradeToastIn" in css
    assert "free requests left" not in chat
    assert "freeRequestsRemaining" not in chat
    assert "freeRequestLimit" not in chat
    assert "styles.planPillUpgrade" in chat
    assert ".planPillUpgrade" in css
    assert "astraUpgradeGlow" in css
    assert "Create an account and receive" not in chat


def test_upgrade_thresholds_and_free_allowances_match_commercial_policy() -> None:
    settings = Settings(app_env="test")
    assert settings.astra_free_soft_upgrade_after == 12
    assert settings.astra_free_strong_upgrade_after == 14
    assert settings.astra_free_full_quality_requests == 15
    assert settings.astra_free_daily_text_requests == 20
    assert settings.astra_free_daily_image_generations == 1
    assert settings.astra_free_daily_file_analyses == 1
    assert settings.astra_free_max_pdf_pages == 6

def test_cloudflare_adapter_unwraps_api_envelope_without_exposing_reasoning(monkeypatch) -> None:
    captured = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "success": True,
                    "result": {
                        "id": "cf-response-1",
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {
                                    "role": "assistant",
                                    "content": "CLOUDFLARE READY",
                                    "reasoning_content": "private reasoning must not be surfaced",
                                },
                            }
                        ],
                        "usage": {"prompt_tokens": 8, "completion_tokens": 3},
                    },
                },
            )

    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    settings = Settings(app_env="test")
    adapter = OpenAICompatibleChatAdapter(
        settings,
        provider_name="Cloudflare Workers AI",
        api_base_url="https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
        api_key="token-123",
        model="@cf/openai/gpt-oss-120b",
    )
    result = adapter.execute(
        input_text="Reply exactly CLOUDFLARE READY.",
        instruction=None,
        max_output_tokens=512,
    )
    assert result.text == "CLOUDFLARE READY"
    assert "private reasoning" not in result.text
    assert result.input_tokens == 8
    assert result.output_tokens == 3
    assert captured["url"].endswith("/chat/completions")


def test_cloudflare_adapter_accepts_native_response_field_fallback(monkeypatch) -> None:
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, headers, json):
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "success": True,
                    "result": {
                        "response": "CLOUDFLARE READY",
                        "usage": {"prompt_tokens": 8, "completion_tokens": 3},
                    },
                },
            )

    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    settings = Settings(app_env="test")
    adapter = OpenAICompatibleChatAdapter(
        settings,
        provider_name="Cloudflare Workers AI",
        api_base_url="https://api.cloudflare.com/client/v4/accounts/account-123/ai/v1",
        api_key="token-123",
        model="@cf/openai/gpt-oss-120b",
    )
    result = adapter.execute(
        input_text="Reply exactly CLOUDFLARE READY.",
        instruction=None,
        max_output_tokens=512,
    )
    assert result.text == "CLOUDFLARE READY"

