from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings
from app.services import embeddings


def embedding_settings(**overrides) -> Settings:
    values = {
        "app_env": "test",
        "ai_external_providers_enabled": True,
        "ai_primary_text_provider": "openai",
        "openai_enabled": True,
        "openai_api_key": "test-key",
        "openai_model": "test-text-model",
        "openai_free_model": "test-text-model",
        "openai_input_cost_microusd_per_1k": 100,
        "openai_output_cost_microusd_per_1k": 100,
        "brain_embeddings_enabled": True,
        "brain_embedding_provider": "openai",
        "brain_embedding_model": "text-embedding-3-small",
        "brain_embedding_dimensions": 64,
        "brain_embedding_batch_size": 8,
        "brain_embedding_input_cost_microusd_per_1k": 20,
        "brain_embedding_max_request_cost_microusd": 1000,
    }
    values.update(overrides)
    return Settings(**values)


def test_openai_embedding_provider_contract(monkeypatch) -> None:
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
                    "data": [
                        {"index": 0, "embedding": [1.0] + [0.0] * 63},
                        {"index": 1, "embedding": [0.0, 1.0] + [0.0] * 62},
                    ],
                    "usage": {"prompt_tokens": 100, "total_tokens": 100},
                },
            )

    monkeypatch.setattr(embeddings.httpx, "Client", FakeClient)
    result = embeddings.OpenAIEmbeddingProvider(embedding_settings()).embed(
        ["first governed chunk", "second governed chunk"]
    )

    assert captured["url"] == "https://api.openai.com/v1/embeddings"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["model"] == "text-embedding-3-small"
    assert captured["json"]["dimensions"] == 64
    assert captured["json"]["encoding_format"] == "float"
    assert result.provider == "openai"
    assert result.request_count == 1
    assert result.input_tokens == 100
    assert result.cost_microusd == 2
    assert len(result.vectors) == 2


def test_embedding_request_estimated_cost_fails_closed_before_http(monkeypatch) -> None:
    called = False

    class NeverClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True

    monkeypatch.setattr(embeddings.httpx, "Client", NeverClient)
    settings = embedding_settings(
        brain_embedding_input_cost_microusd_per_1k=1000,
        brain_embedding_max_request_cost_microusd=1,
    )

    with pytest.raises(embeddings.EmbeddingGovernanceError):
        embeddings.OpenAIEmbeddingProvider(settings).embed(["x" * 10000])

    assert called is False
