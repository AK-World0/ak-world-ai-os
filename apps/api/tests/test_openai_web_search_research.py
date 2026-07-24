from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from app.core.config import Settings
from app.services.ai_provider_adapters import OpenAIResponsesAdapter


def _settings(**overrides):
    data = {
        "app_env": "test",
        "ai_external_providers_enabled": True,
        "ai_primary_text_provider": "openai",
        "openai_enabled": True,
        "openai_api_key": "test-key",
        "openai_model": "gpt-5.6-sol",
        "openai_free_model": "gpt-5.6-sol",
        "openai_input_cost_microusd_per_1k": 5000,
        "openai_output_cost_microusd_per_1k": 30000,
        "openai_web_search_enabled": True,
        "openai_web_search_context_size": "low",
        "openai_web_search_max_tool_calls": 2,
        "openai_web_search_cost_microusd_per_call": 10000,
        "openai_web_search_max_request_cost_microusd": 250000,
    }
    data.update(overrides)
    return Settings(**data)


def test_web_search_requires_explicit_pricing():
    with pytest.raises(ValueError, match="explicit positive"):
        _settings(openai_web_search_cost_microusd_per_call=0)


def test_openai_web_search_request_and_source_parsing(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, *, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            request = httpx.Request("POST", url)
            return httpx.Response(
                200,
                request=request,
                headers={"x-request-id": "req_test_web_search"},
                json={
                    "id": "resp_web_1",
                    "output": [
                        {
                            "type": "web_search_call",
                            "status": "completed",
                            "action": {
                                "type": "search",
                                "query": "AK World market trends",
                                "sources": [
                                    {"type": "url", "title": "Primary Source", "url": "https://example.com/report"}
                                ],
                            },
                        },
                        {
                            "type": "message",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": "A current finding cites Primary Source.",
                                    "annotations": [
                                        {
                                            "type": "url_citation",
                                            "start_index": 24,
                                            "end_index": 38,
                                            "url": "https://example.com/report",
                                            "title": "Primary Source",
                                        }
                                    ],
                                }
                            ],
                        },
                    ],
                    "usage": {"input_tokens": 100, "output_tokens": 50},
                },
            )

    monkeypatch.setattr(httpx, "Client", FakeClient)
    adapter = OpenAIResponsesAdapter(_settings())
    result = adapter.execute(
        input_text="Research current AK World market trends",
        instruction="Use authoritative sources.",
        max_output_tokens=700,
        tool_config={"type": "web_search"},
    )

    assert captured["json"]["tools"] == [
        {"type": "web_search", "search_context_size": "low", "external_web_access": True}
    ]
    assert captured["json"]["tool_choice"] == "required"
    assert captured["json"]["max_tool_calls"] == 2
    assert captured["json"]["include"] == ["web_search_call.action.sources"]
    assert result.data["web_search_executed"] is True
    assert result.data["web_search_call_count"] == 1
    assert result.data["web_search_configured_max_tool_calls"] == 2
    assert result.data["web_search_tool_call_cap_exceeded"] is False
    assert result.data["web_search_tool_call_overrun"] == 0
    assert result.data["web_search_sources"][0]["url"] == "https://example.com/report"
    assert result.additional_cost_microusd == 10000
    assert result.safety_classification == "external_web_read_only"
