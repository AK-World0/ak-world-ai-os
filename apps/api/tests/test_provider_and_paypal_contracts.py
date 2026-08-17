from __future__ import annotations

from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.services.ai_provider_adapters import (
    AnthropicCompatibleMessagesAdapter,
    AnthropicMessagesAdapter,
    GoogleGenerateContentAdapter,
    OpenAICompatibleChatAdapter,
    OpenAIResponsesAdapter,
)
from app.services.paypal_billing import PayPalBillingError, PayPalClient


class FakeClient:
    responses: list[httpx.Response] = []
    requests: list[dict[str, Any]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs

    def __enter__(self) -> "FakeClient":
        return self

    def __exit__(self, *args: Any) -> None:
        return None

    def post(self, url: str, **kwargs: Any) -> httpx.Response:
        self.requests.append({"url": url, **kwargs})
        if not self.responses:
            raise AssertionError("No fake HTTP response configured")
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def reset_fake_client() -> None:
    FakeClient.responses = []
    FakeClient.requests = []


def response(status: int, payload: dict[str, Any]) -> httpx.Response:
    return httpx.Response(status, json=payload, request=httpx.Request("POST", "https://example.test"))


def test_openai_responses_adapter_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "id": "resp_123",
            "output_text": "Governed answer",
            "usage": {"input_tokens": 11, "output_tokens": 7},
        })
    ]
    settings = Settings(
        app_env="test",
        openai_enabled=True,
        openai_api_key="test-key",
        openai_model="test-model",
        openai_free_model="test-free-model",
    )
    result = OpenAIResponsesAdapter(settings).execute(
        input_text="Analyze this",
        instruction="Stay governed",
        max_output_tokens=100,
    )
    assert result.text == "Governed answer"
    assert result.input_tokens == 11
    assert result.output_tokens == 7
    assert FakeClient.requests[0]["url"].endswith("/responses")
    assert FakeClient.requests[0]["json"]["max_output_tokens"] == 100
    assert FakeClient.requests[0]["json"]["model"] == "test-model"



def test_openai_responses_adapter_supports_separate_free_model(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "id": "resp_free",
            "output_text": "Economical emergency answer",
            "usage": {"input_tokens": 5, "output_tokens": 4},
        })
    ]
    settings = Settings(
        app_env="test",
        openai_api_key="test-key",
        openai_model="paid-model",
        openai_free_model="free-model",
    )
    result = OpenAIResponsesAdapter(
        settings, model=settings.openai_free_model, provider_name="OpenAI Free Emergency"
    ).execute(
        input_text="Reply safely",
        instruction=None,
        max_output_tokens=50,
    )
    assert result.text == "Economical emergency answer"
    assert FakeClient.requests[0]["json"]["model"] == "free-model"


def test_openrouter_adapter_applies_no_collection_policy(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "id": "or_123",
            "choices": [{"message": {"content": "Private fallback"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        })
    ]
    settings = Settings(app_env="test", astra_public_base_url="https://astraai.pro")
    adapter = OpenAICompatibleChatAdapter(
        settings,
        provider_name="OpenRouter",
        api_base_url="https://openrouter.ai/api/v1",
        api_key="test-key",
        model="openrouter/free",
        request_overrides={
            "provider": {"data_collection": "deny", "allow_fallbacks": True}
        },
    )
    result = adapter.execute(
        input_text="Reply safely",
        instruction=None,
        max_output_tokens=50,
    )
    request = FakeClient.requests[0]
    assert result.text == "Private fallback"
    assert request["json"]["provider"]["data_collection"] == "deny"
    assert request["headers"]["HTTP-Referer"] == "https://astraai.pro"


def test_agentrouter_anthropic_compatible_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "id": "msg_agentrouter",
            "content": [{"type": "text", "text": "AgentRouter ready"}],
            "usage": {"input_tokens": 7, "output_tokens": 3},
            "stop_reason": "end_turn",
        })
    ]
    settings = Settings(app_env="test")
    adapter = AnthropicCompatibleMessagesAdapter(
        settings,
        provider_name="AgentRouter",
        api_base_url="https://agentrouter.org",
        api_key="test-key",
        model="claude-opus-5",
        auth_mode="bearer",
    )
    result = adapter.execute(
        input_text="Reply ready",
        instruction="Be exact",
        max_output_tokens=90,
    )
    request = FakeClient.requests[0]
    assert result.text == "AgentRouter ready"
    assert request["url"] == "https://agentrouter.org/v1/messages"
    assert request["headers"]["Authorization"] == "Bearer test-key"
    assert request["json"]["model"] == "claude-opus-5"


def test_anthropic_messages_adapter_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "id": "msg_123",
            "content": [{"type": "text", "text": "Anthropic answer"}],
            "usage": {"input_tokens": 8, "output_tokens": 4},
        })
    ]
    settings = Settings(
        app_env="test",
        anthropic_enabled=True,
        anthropic_api_key="test-key",
        anthropic_model="test-model",
    )
    result = AnthropicMessagesAdapter(settings).execute(
        input_text="Analyze this",
        instruction="Stay governed",
        max_output_tokens=90,
    )
    assert result.text == "Anthropic answer"
    assert result.input_tokens == 8
    assert result.output_tokens == 4
    assert FakeClient.requests[0]["url"].endswith("/messages")


def test_google_generate_content_adapter_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "candidates": [{"content": {"parts": [{"text": "Google answer"}]}}],
            "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 5, "thoughtsTokenCount": 3},
        })
    ]
    settings = Settings(
        app_env="test",
        google_ai_enabled=True,
        google_ai_api_key="test-key",
        google_ai_model="test-model",
    )
    result = GoogleGenerateContentAdapter(settings).execute(
        input_text="Analyze this",
        instruction="Stay governed",
        max_output_tokens=80,
    )
    assert result.text == "Google answer"
    assert result.input_tokens == 9
    assert result.output_tokens == 8
    assert result.data["visible_output_tokens"] == 5
    assert result.data["thought_tokens"] == 3
    assert FakeClient.requests[0]["url"].endswith("/models/test-model:generateContent")



def test_google_gemini3_uses_low_thinking_level(monkeypatch) -> None:
    monkeypatch.setattr("app.services.ai_provider_adapters.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Complete"}]}}],
            "usageMetadata": {"promptTokenCount": 4, "candidatesTokenCount": 2},
        })
    ]
    settings = Settings(
        app_env="test",
        google_ai_enabled=True,
        google_ai_api_key="test-key",
        google_ai_model="gemini-3.6-flash",
        google_ai_thinking_level="low",
    )
    result = GoogleGenerateContentAdapter(settings).execute(
        input_text="Give one short answer",
        instruction="Stay concise",
        max_output_tokens=80,
    )
    assert result.text == "Complete"
    assert FakeClient.requests[0]["json"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}

def paypal_settings() -> Settings:
    return Settings(
        app_env="test",
        paypal_enabled=True,
        paypal_environment="sandbox",
        paypal_client_id="client-id",
        paypal_client_secret="client-secret",
        paypal_webhook_id="webhook-id",
    )


def test_paypal_checkout_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.paypal_billing.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {"access_token": "token-123"}),
        response(201, {
            "id": "I-SUB123",
            "status": "APPROVAL_PENDING",
            "links": [{"rel": "approve", "href": "https://paypal.test/approve"}],
        }),
    ]
    result = PayPalClient(paypal_settings()).create_subscription(
        plan_id="P-PLAN123",
        custom_id="tenant-1:starter:monthly",
        return_url="https://app.test/return",
        cancel_url="https://app.test/cancel",
        request_id="request-123",
    )
    assert result.subscription_id == "I-SUB123"
    assert result.approval_url == "https://paypal.test/approve"
    assert FakeClient.requests[0]["url"].endswith("/v1/oauth2/token")
    assert FakeClient.requests[1]["url"].endswith("/v1/billing/subscriptions")
    assert FakeClient.requests[1]["headers"]["PayPal-Request-Id"] == "request-123"


def test_paypal_webhook_verification_contract(monkeypatch) -> None:
    monkeypatch.setattr("app.services.paypal_billing.httpx.Client", FakeClient)
    FakeClient.responses = [
        response(200, {"access_token": "token-123"}),
        response(200, {"verification_status": "SUCCESS"}),
    ]
    verified = PayPalClient(paypal_settings()).verify_webhook(
        headers={
            "paypal-auth-algo": "SHA256withRSA",
            "paypal-cert-url": "https://paypal.test/cert",
            "paypal-transmission-id": "tx-1",
            "paypal-transmission-sig": "signature",
            "paypal-transmission-time": "2026-07-19T00:00:00Z",
        },
        event={"id": "WH-123", "event_type": "BILLING.SUBSCRIPTION.ACTIVATED"},
    )
    assert verified is True
    assert FakeClient.requests[1]["url"].endswith("/v1/notifications/verify-webhook-signature")
    assert FakeClient.requests[1]["json"]["webhook_id"] == "webhook-id"


def test_paypal_webhook_missing_headers_fails_closed() -> None:
    with pytest.raises(PayPalBillingError, match="Missing PayPal webhook headers"):
        PayPalClient(paypal_settings()).verify_webhook(headers={}, event={"id": "WH-123"})
