from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings


class EmbeddingProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class EmbeddingBatch:
    provider: str
    model: str
    dimensions: int
    vectors: list[list[float]]


class EmbeddingProvider(Protocol):
    key: str

    def embed(self, texts: list[str]) -> EmbeddingBatch: ...


class DisabledEmbeddingProvider:
    key = "disabled"

    def embed(self, texts: list[str]) -> EmbeddingBatch:
        del texts
        raise EmbeddingProviderError("Company Brain embeddings are disabled until an approved provider is configured")


def get_embedding_provider() -> EmbeddingProvider:
    # Provider-neutral contract is intentionally present before any billable/external provider is activated.
    return DisabledEmbeddingProvider()


def embedding_status() -> dict[str, object]:
    settings = get_settings()
    return {
        "enabled": settings.brain_embeddings_enabled,
        "provider": settings.brain_embedding_provider,
        "model": settings.brain_embedding_model or None,
        "vector_storage": "database-json-foundation",
        "automatic_embedding_jobs": False,
        "external_calls": False,
    }
