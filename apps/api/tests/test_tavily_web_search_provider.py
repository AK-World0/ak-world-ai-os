from __future__ import annotations

import httpx

from app.core.config import Settings
from app.services import web_search_provider as provider


def _settings() -> Settings:
    return Settings(
        app_env="test",
        tavily_search_enabled=True,
        tavily_api_key="tvly-test",
        tavily_search_depth="basic",
        tavily_max_results=8,
        tavily_max_credits_per_request=1,
    )


def test_tavily_basic_search_is_deterministic(monkeypatch):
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
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={
                    "query": json["query"],
                    "results": [
                        {
                            "title": "Primary source",
                            "url": "https://example.com/report",
                            "content": "Current source excerpt.",
                            "score": 0.91,
                        }
                    ],
                    "response_time": "0.50",
                    "usage": {"credits": 1},
                    "request_id": "req-tavily-1",
                },
            )

    monkeypatch.setattr(provider.httpx, "Client", FakeClient)
    result = provider.execute_tavily_search(
        query="Current market research",
        settings=_settings(),
    )

    assert captured["json"]["search_depth"] == "basic"
    assert captured["json"]["auto_parameters"] is False
    assert captured["json"]["include_answer"] is False
    assert captured["json"]["include_raw_content"] is False
    assert captured["json"]["include_usage"] is True
    assert captured["json"]["max_results"] == 8
    assert result.request_count == 1
    assert result.credits_used == 1
    assert result.results[0].url == "https://example.com/report"


def test_tavily_credit_overrun_fails_closed(monkeypatch):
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
                    "query": json["query"],
                    "results": [
                        {
                            "title": "Source",
                            "url": "https://example.com",
                            "content": "Excerpt",
                            "score": 0.8,
                        }
                    ],
                    "usage": {"credits": 2},
                    "request_id": "req-overrun",
                },
            )

    monkeypatch.setattr(provider.httpx, "Client", FakeClient)
    try:
        provider.execute_tavily_search(
            query="governance test",
            settings=_settings(),
        )
    except provider.WebSearchGovernanceError as exc:
        assert exc.credits_used == 2
        assert exc.request_id == "req-overrun"
    else:
        raise AssertionError("Expected fail-closed Tavily credit governance")
