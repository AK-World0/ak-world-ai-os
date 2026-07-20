from __future__ import annotations

from app.services.job_runtime import SAFE_HANDLER_KEYS


def test_company_brain_embedding_job_is_controlled_worker_handler() -> None:
    assert "brain.embed_document" in SAFE_HANDLER_KEYS
