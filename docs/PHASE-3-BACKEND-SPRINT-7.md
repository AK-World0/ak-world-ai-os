# Phase 3 — Backend Sprint 7

## Company Brain Ingestion, Retrieval and Citation Foundation

This sprint upgrades Company Brain from source metadata only to a controlled content pipeline.

### Implemented

- Tenant-isolated file storage outside the web root.
- Upload allowlist: TXT, Markdown, CSV, JSON, PDF and DOCX.
- 5 MB default upload limit, safe filename handling and SHA-256 duplicate control.
- `brain.ingest_document` controlled worker handler.
- Machine-readable extraction for text formats, DOCX XML and PDF text.
- Deterministic chunking with overlap, content hashes and token estimates.
- Source → document → chunk traceability.
- Permission-aware lexical retrieval with source sensitivity and access-scope filtering.
- Persisted retrieval evidence and citation records.
- Query hash and short preview storage; full retrieval query persistence is disabled.
- Company Brain context injection into the provider-neutral AI gateway.
- AI responses expose citation metadata while all external actions remain disabled.

### Security boundaries

- No executable file types.
- No file is served from the application public directory.
- No OCR for scanned images/PDFs.
- No vector embeddings or external embedding provider.
- No external AI provider or tool execution.
- No raw document content in audit events or job evidence.
- Restricted sources are available only to owner/admin/manager.
- Confidential sources are available only to owner/admin.

### New core endpoints

```text
POST /api/v1/workspaces/{workspace}/brain/documents/upload
GET  /api/v1/workspaces/{workspace}/brain/documents
GET  /api/v1/workspaces/{workspace}/brain/documents/{document_id}/chunks
POST /api/v1/workspaces/{workspace}/brain/documents/{document_id}/reingest
POST /api/v1/workspaces/{workspace}/brain/retrieve
GET  /api/v1/workspaces/{workspace}/brain/retrievals
```

### AI task

```text
text.company_brain_analysis
```

This task requires both `ai.execute` and `brain.retrieve`. It refuses to run when no permitted indexed evidence matches.
