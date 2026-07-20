from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import KnowledgeEvaluationCase, KnowledgeEvaluationRun
from app.services.knowledge_retrieval import RetrievalActor, retrieve_chunks


def run_retrieval_evaluation(
    db: Session,
    *,
    tenant_id: str,
    triggered_by_user_id: str,
) -> KnowledgeEvaluationRun:
    settings = get_settings()
    cases = db.scalars(
        select(KnowledgeEvaluationCase)
        .where(
            KnowledgeEvaluationCase.tenant_id == tenant_id,
            KnowledgeEvaluationCase.enabled.is_(True),
        )
        .order_by(KnowledgeEvaluationCase.created_at)
    ).all()
    results: list[dict[str, object]] = []
    reciprocal_rank_total = 0.0
    recalled = 0
    passed = 0
    external_calls = False
    total_query_embedding_tokens = 0
    total_query_embedding_requests = 0
    total_query_embedding_cost_microusd = 0
    observed_methods: set[str] = set()

    for case in cases:
        actor = RetrievalActor(
            user_id=triggered_by_user_id,
            role_code=case.role_code,
            permission_codes=frozenset(str(item) for item in (case.permission_codes or [])),
        )
        diagnostics: dict[str, object] = {}
        _, ranked = retrieve_chunks(
            db,
            tenant_id=tenant_id,
            actor=actor,
            query=case.query,
            purpose="retrieval_evaluation",
            limit=case.top_k,
            persist=False,
            diagnostics=diagnostics,
        )
        actual_method = str(
            diagnostics.get("actual_retrieval_method")
            or settings.brain_retrieval_method
        )
        observed_methods.add(actual_method)
        query_requests = int(diagnostics.get("query_embedding_request_count") or 0)
        query_tokens = int(diagnostics.get("query_embedding_input_tokens") or 0)
        query_cost = int(diagnostics.get("query_embedding_cost_microusd") or 0)
        external_calls = external_calls or query_requests > 0
        total_query_embedding_requests += query_requests
        total_query_embedding_tokens += query_tokens
        total_query_embedding_cost_microusd += query_cost

        expected_rank: int | None = None
        expected_terms = [
            str(item).lower()
            for item in (case.expected_terms or [])
            if str(item).strip()
        ]
        terms_found = not expected_terms
        for rank, item in enumerate(ranked, start=1):
            identity_match = True
            if case.expected_source_id:
                identity_match = item.source.id == case.expected_source_id
            if case.expected_document_id:
                identity_match = identity_match and item.document.id == case.expected_document_id
            if identity_match and expected_rank is None:
                expected_rank = rank
            combined = f"{item.chunk.content}\n{item.excerpt}".lower()
            if expected_terms and all(term in combined for term in expected_terms):
                terms_found = True
                if (
                    expected_rank is None
                    and not case.expected_source_id
                    and not case.expected_document_id
                ):
                    expected_rank = rank

        identity_required = bool(case.expected_source_id or case.expected_document_id)
        identity_found = expected_rank is not None if identity_required else True
        case_passed = identity_found and terms_found and bool(ranked)
        if case_passed:
            passed += 1
        if expected_rank is not None:
            recalled += 1
            reciprocal_rank_total += 1 / expected_rank
        elif not identity_required and terms_found and ranked:
            recalled += 1
            reciprocal_rank_total += 1

        results.append(
            {
                "case_id": case.id,
                "name": case.name,
                "query_preview": case.query[:160],
                "passed": case_passed,
                "expected_rank": expected_rank,
                "result_count": len(ranked),
                "top_source_id": ranked[0].source.id if ranked else None,
                "top_document_id": ranked[0].document.id if ranked else None,
                "top_score": ranked[0].score if ranked else 0.0,
                "terms_found": terms_found,
                "role_code": case.role_code,
                "top_k": case.top_k,
                "actual_retrieval_method": actual_method,
                "semantic_status": diagnostics.get("embedding_status"),
                "query_embedding_request_count": query_requests,
                "query_embedding_cost_microusd": query_cost,
            }
        )

    count = len(cases)
    recall = recalled / count if count else 0.0
    mrr = reciprocal_rank_total / count if count else 0.0
    run = KnowledgeEvaluationRun(
        tenant_id=tenant_id,
        triggered_by_user_id=triggered_by_user_id,
        retrieval_method=settings.brain_retrieval_method,
        case_count=count,
        passed_count=passed,
        recall_at_k_millis=round(recall * 1000),
        mrr_millis=round(mrr * 1000),
        run_metadata={
            "pass_rate": passed / count if count else 0.0,
            "embedding_status": (
                "enabled"
                if settings.brain_embeddings_enabled
                else "disabled"
            ),
            "external_calls": external_calls,
            "observed_retrieval_methods": sorted(observed_methods),
            "query_embedding_request_count": total_query_embedding_requests,
            "query_embedding_input_tokens": total_query_embedding_tokens,
            "query_embedding_cost_microusd": total_query_embedding_cost_microusd,
        },
        results=results,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run
