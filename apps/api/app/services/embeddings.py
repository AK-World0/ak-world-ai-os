from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import Settings, get_settings


class EmbeddingProviderError(RuntimeError):
    pass


class EmbeddingGovernanceError(EmbeddingProviderError):
    def __init__(
        self,
        message: str,
        *,
        input_tokens: int = 0,
        request_count: int = 0,
        cost_microusd: int = 0,
    ) -> None:
        super().__init__(message)
        self.input_tokens = input_tokens
        self.request_count = request_count
        self.cost_microusd = cost_microusd


@dataclass(frozen=True)
class EmbeddingBatch:
    provider: str
    model: str
    dimensions: int
    vectors: list[list[float]]
    input_tokens: int
    request_count: int
    cost_microusd: int


class EmbeddingProvider(Protocol):
    key: str

    def embed(self, texts: list[str]) -> EmbeddingBatch: ...


def estimate_tokens(value: str) -> int:
    stripped = value.strip()
    return max(1, (len(stripped) + 3) // 4) if stripped else 0


def calculate_embedding_cost_microusd(*, input_tokens: int, input_rate_per_1k: int) -> int:
    return int((input_tokens * input_rate_per_1k + 999) // 1000)


class DisabledEmbeddingProvider:
    key = "disabled"

    def embed(self, texts: list[str]) -> EmbeddingBatch:
        del texts
        raise EmbeddingProviderError(
            "Company Brain embeddings are disabled until an approved provider is configured"
        )


class OpenAIEmbeddingProvider:
    key = "openai"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def embed(self, texts: list[str]) -> EmbeddingBatch:
        normalized = [str(text).strip() for text in texts]
        if not normalized or any(not text for text in normalized):
            raise EmbeddingProviderError("Embedding input must contain non-empty text")
        if len(normalized) > self.settings.brain_embedding_batch_size:
            raise EmbeddingGovernanceError(
                "Embedding batch exceeds the configured maximum batch size"
            )

        estimated_tokens = sum(estimate_tokens(text) for text in normalized)
        estimated_cost = calculate_embedding_cost_microusd(
            input_tokens=estimated_tokens,
            input_rate_per_1k=self.settings.brain_embedding_input_cost_microusd_per_1k,
        )
        if estimated_cost > self.settings.brain_embedding_max_request_cost_microusd:
            raise EmbeddingGovernanceError(
                "Estimated embedding request cost exceeds the governed request ceiling",
                input_tokens=estimated_tokens,
                request_count=0,
                cost_microusd=estimated_cost,
            )

        endpoint = f"{self.settings.openai_api_base_url.rstrip('/')}/embeddings"
        payload = {
            "model": self.settings.brain_embedding_model,
            "input": normalized,
            "encoding_format": "float",
            "dimensions": self.settings.brain_embedding_dimensions,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openai_api_key}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(timeout=self.settings.brain_embedding_timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=payload)
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            raise EmbeddingProviderError(
                f"OpenAI embeddings request failed with HTTP {status}"
            ) from exc
        except httpx.HTTPError as exc:
            raise EmbeddingProviderError("OpenAI embeddings request failed") from exc

        try:
            body = response.json()
            data = sorted(body.get("data") or [], key=lambda item: int(item.get("index", 0)))
            vectors = [
                [float(value) for value in item.get("embedding") or []]
                for item in data
            ]
            usage = body.get("usage") or {}
            input_tokens = int(
                usage.get("prompt_tokens")
                or usage.get("total_tokens")
                or estimated_tokens
            )
        except (TypeError, ValueError) as exc:
            raise EmbeddingProviderError("OpenAI embeddings response could not be parsed safely") from exc

        if len(vectors) != len(normalized):
            raise EmbeddingProviderError(
                "OpenAI embeddings response count did not match the governed input count"
            )
        if any(len(vector) != self.settings.brain_embedding_dimensions for vector in vectors):
            raise EmbeddingProviderError(
                "OpenAI embeddings response dimensions did not match the configured dimensions"
            )

        cost = calculate_embedding_cost_microusd(
            input_tokens=input_tokens,
            input_rate_per_1k=self.settings.brain_embedding_input_cost_microusd_per_1k,
        )
        if cost > self.settings.brain_embedding_max_request_cost_microusd:
            raise EmbeddingGovernanceError(
                "Actual embedding request cost exceeded the governed request ceiling",
                input_tokens=input_tokens,
                request_count=1,
                cost_microusd=cost,
            )

        return EmbeddingBatch(
            provider=self.key,
            model=self.settings.brain_embedding_model,
            dimensions=self.settings.brain_embedding_dimensions,
            vectors=vectors,
            input_tokens=input_tokens,
            request_count=1,
            cost_microusd=cost,
        )


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    settings = settings or get_settings()
    if not settings.brain_embeddings_enabled:
        return DisabledEmbeddingProvider()
    if settings.brain_embedding_provider == "openai":
        return OpenAIEmbeddingProvider(settings)
    raise EmbeddingProviderError(
        f"Unsupported Company Brain embedding provider: {settings.brain_embedding_provider}"
    )


def embedding_status() -> dict[str, object]:
    settings = get_settings()
    return {
        "enabled": settings.brain_embeddings_enabled,
        "provider": settings.brain_embedding_provider,
        "model": settings.brain_embedding_model or None,
        "dimensions": settings.brain_embedding_dimensions,
        "vector_storage": "database-json-foundation",
        "automatic_embedding_jobs": False,
        "external_calls": settings.brain_embeddings_enabled,
        "sensitive_sources_allowed": settings.brain_embedding_allow_sensitive_sources,
        "retrieval_method": settings.brain_retrieval_method,
        "hybrid_scoring": "weighted_rrf" if settings.brain_retrieval_method == "hybrid_v1_rrf" else None,
        "input_cost_microusd_per_1k": settings.brain_embedding_input_cost_microusd_per_1k,
        "max_request_cost_microusd": settings.brain_embedding_max_request_cost_microusd,
        "max_document_cost_microusd": settings.brain_embedding_max_document_cost_microusd,
    }
