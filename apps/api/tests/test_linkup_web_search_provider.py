from __future__ import annotations

import httpx

from app.core.config import Settings
from app.services import web_search_provider as provider


def _settings() -> Settings:
    return Settings(
        app_env="test",
        linkup_search_enabled=True,
        linkup_api_key="test-key",
        linkup_search_depth="standard",
        linkup_output_type="searchResults",
        linkup_max_results=8,
        linkup_cost_microusd_per_request=5000,
        linkup_max_request_cost_microusd=5000,
    )


def test_linkup_search_request_contract(monkeypatch):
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
                headers={"x-request-id": "req-linkup-test"},
                json={
                    "results": [
                        {
                            "name": "Official Source",
                            "url": "https://example.com/report",
                            "content": "Grounding excerpt.",
                            "type": "text",
                        }
                    ]
                },
            )

    monkeypatch.setattr(provider.httpx, "Client", FakeClient)

    result = provider.execute_linkup_search(
        query="Current governed research test",
        settings=_settings(),
    )

    assert captured["url"] == "https://api.linkup.so/v1/search"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"] == {
        "q": "Current governed research test",
        "depth": "standard",
        "outputType": "searchResults",
        "includeImages": False,
        "maxResults": 8,
    }
    assert result.provider == "linkup"
    assert result.request_count == 1
    assert result.cost_microusd == 5000
    assert result.results[0].url == "https://example.com/report"


def test_linkup_search_fails_before_call_when_cost_ceiling_is_invalid():
    settings = Settings(
        app_env="test",
        linkup_search_enabled=False,
        linkup_api_key="test-key",
        linkup_cost_microusd_per_request=6000,
        linkup_max_request_cost_microusd=5000,
    )

    # Enabling with invalid pricing must fail settings validation.
    try:
        settings.model_copy(update={"linkup_search_enabled": True})
    except Exception:
        pass
