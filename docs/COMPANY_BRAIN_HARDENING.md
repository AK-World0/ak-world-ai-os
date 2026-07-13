# Company Brain Hardening and Retrieval Evaluation

## Scope

Phase 3 Sprint 8 hardens the document and retrieval boundary without enabling OCR, paid embeddings, web crawling, external models or business actions.

## Private storage adapter

`app.services.brain_storage` defines one provider-neutral contract:

- `local`: private filesystem storage for development/testing.
- `s3`: S3-compatible object storage for staging/production, with private objects and AES-256 server-side encryption requested on upload.

Database records store a provider-neutral object key rather than a public URL. The object key is tenant/source/document namespaced and path traversal is rejected.

## Malware policy

Every upload is scanned before storage and is scanned again by the controlled ingestion worker.

Supported scan adapters:

- `signature`: deterministic development scanner that blocks EICAR and executable PE magic.
- `clamav`: ClamAV INSTREAM adapter.
- `disabled`: permitted only outside staging/production.

Production configuration validation requires fail-closed scanning. A blocked upload is not persisted as a knowledge document. A file that fails the worker re-scan is marked `quarantined` and is excluded from retrieval.

## Source access policy

The legacy `access_scope` remains supported. A structured source policy can additionally define:

```json
{
  "allow_roles": ["owner", "admin"],
  "allow_users": [],
  "deny_roles": ["viewer"],
  "deny_users": [],
  "require_permission_codes": ["brain.retrieve"]
}
```

Deny rules take precedence. Sensitivity rules, required permissions, explicit allow rules and legacy scope are evaluated for every retrieval.

## Retrieval v2

`lexical_v2_bm25` replaces the earlier simple frequency scorer. The score combines:

- BM25 term relevance
- source/document/section title matches
- query-term coverage
- exact phrase bonus

Retrieval remains deterministic, tenant-scoped and citation-first. Full queries are not written to audit logs.

## Quality evaluation

Tenant-scoped evaluation cases define:

- a known question
- expected source/document (optional)
- expected terms
- simulated role and permissions
- top-K threshold

An evaluation run calculates:

- pass rate
- recall@K
- mean reciprocal rank (MRR)
- case-level evidence

No external provider is called during evaluation.

## Embeddings foundation

The chunk schema and provider-neutral adapter contract now include embedding status, provider, model, dimensions and vector storage fields. The only active provider is `disabled`. Automatic embedding jobs and external vector calls remain off until privacy, cost and quality approval.

## New endpoints

```text
GET  /api/v1/workspaces/{workspace}/brain/status
GET  /api/v1/workspaces/{workspace}/brain/evaluations/cases
POST /api/v1/workspaces/{workspace}/brain/evaluations/cases
GET  /api/v1/workspaces/{workspace}/brain/evaluations/runs
POST /api/v1/workspaces/{workspace}/brain/evaluations/run
```

## Production checklist

1. Choose a private S3-compatible bucket and restricted service credentials.
2. Configure ClamAV and set `BRAIN_MALWARE_FAIL_CLOSED=true`.
3. Keep bucket public access disabled.
4. Run the retrieval evaluation suite before and after ranking/chunking changes.
5. Do not enable embeddings until a provider/privacy/cost decision is approved.
