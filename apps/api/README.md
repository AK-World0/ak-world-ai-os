# AK World AI OS API

FastAPI foundation for authentication, Tenant 001, RBAC, departments, human and AI workforce, organization relations, governed work handoffs, projects/tasks, Company Brain ingestion/retrieval, approvals, audit events, controlled workers, provider-neutral AI routing, token/cost metering, Revenue OS persistence for intelligence, leads and CRM, Customer Experience and Unified Inbox persistence, plus the Integration Connector Foundation.

## Local development

### Option A — PostgreSQL (recommended)

1. Start PostgreSQL from `infra/docker-compose.dev.yml`.
2. Copy `.env.example` to `.env` and replace secrets/passwords.
3. Install dependencies in a virtual environment.
4. Run migrations.
5. Bootstrap Tenant 001.
6. Start FastAPI.

```bash
python -m venv .venv
# Activate the virtual environment for your OS.
pip install -e ".[dev]"
alembic upgrade head
python scripts/seed_tenant_001.py
uvicorn app.main:app --reload --port 8000
```

API docs: `http://localhost:8000/docs`

### Option B — SQLite smoke development

For a quick local smoke test only:

```env
DATABASE_URL=sqlite:///./data/ak_world_os.db
```

PostgreSQL remains the planned shared development/staging/production database.

## Frontend BFF connection

The browser does not store the FastAPI bearer token. Next.js receives it server-side and stores it in an HTTP-only cookie. Set this in `apps/web/.env.local`:

```env
AK_API_URL=http://127.0.0.1:8000
AK_SESSION_MAX_AGE_SECONDS=3600
```

Keep `AK_SESSION_MAX_AGE_SECONDS` aligned with `ACCESS_TOKEN_MINUTES`.

## Safe demo data

`python scripts/seed_tenant_001.py` seeds idempotent department, human/AI workforce, organization, handoff, project/task, Company Brain, approval, job Revenue OS, Customer Experience and Unified Inbox records when `AK_SEED_DEMO_DATA=true`. These records demonstrate the live UI and never execute an external action.

## Security rules

- No production default password is stored in source.
- Production refuses the built-in development JWT secret.
- Passwords are hashed with Argon2.
- Access tokens contain user identity, not tenant authority.
- Tenant access is resolved from active membership on every workspace request.
- Permissions are data-driven through roles and permission records.
- Department, human/AI workforce, organization, handoff, project, task, Company Brain, approval and job mutations emit audit events.
- Tenant-scoped endpoints always filter by `tenant_id`.
- Job state transitions are validated before mutation.
- Company Brain document content uses a private storage adapter, upload and worker malware checks, allowlisted extraction, structured source access policies, BM25 retrieval and persisted citations. OCR and external embeddings are not enabled.

## Workforce endpoints added in Backend Sprint 4

```text
GET/POST   /api/v1/workspaces/{workspace}/workforce/departments
PATCH      /api/v1/workspaces/{workspace}/workforce/departments/{department_id}
GET/POST   /api/v1/workspaces/{workspace}/workforce/humans
PATCH      /api/v1/workspaces/{workspace}/workforce/humans/{human_id}
GET        /api/v1/workspaces/{workspace}/workforce/organization
POST       /api/v1/workspaces/{workspace}/workforce/organization/relations
DELETE     /api/v1/workspaces/{workspace}/workforce/organization/relations/{relation_id}
GET/POST   /api/v1/workspaces/{workspace}/workforce/handoffs
POST       /api/v1/workspaces/{workspace}/workforce/handoffs/{handoff_id}/action
```

Workforce records are registry and governance primitives. They do not automatically message a person, run an AI model or execute an external action.


## Provider-neutral AI gateway endpoints

```text
GET  /api/v1/workspaces/{workspace}/ai/status
GET  /api/v1/workspaces/{workspace}/ai/providers
GET  /api/v1/workspaces/{workspace}/ai/models
GET  /api/v1/workspaces/{workspace}/ai/routes
POST /api/v1/workspaces/{workspace}/ai/execute
GET  /api/v1/workspaces/{workspace}/ai/executions
GET  /api/v1/workspaces/{workspace}/ai/usage
```

`text.safe_analysis` and `text.company_brain_analysis` are enabled. It runs through an internal no-network adapter and cannot call tools or perform external actions. OpenAI, Anthropic and Google adapter records are disabled placeholders; no provider credentials are stored or used.


## Company Brain ingestion and retrieval endpoints

```text
GET/POST /api/v1/workspaces/{workspace}/brain/sources
POST     /api/v1/workspaces/{workspace}/brain/documents/upload
GET      /api/v1/workspaces/{workspace}/brain/documents
GET      /api/v1/workspaces/{workspace}/brain/documents/{document_id}/chunks
POST     /api/v1/workspaces/{workspace}/brain/documents/{document_id}/reingest
POST     /api/v1/workspaces/{workspace}/brain/retrieve
GET      /api/v1/workspaces/{workspace}/brain/retrievals
```

Uploads are limited by configuration, exact duplicates are blocked per tenant, malware checks run before storage and again in the controlled worker, and storage is provider-neutral. Retrieval uses deterministic BM25 ranking with persisted citations and repeatable tenant-scoped evaluation cases.


## Company Brain hardening endpoints

```text
GET  /api/v1/workspaces/{workspace}/brain/status
GET  /api/v1/workspaces/{workspace}/brain/evaluations/cases
POST /api/v1/workspaces/{workspace}/brain/evaluations/cases
GET  /api/v1/workspaces/{workspace}/brain/evaluations/runs
POST /api/v1/workspaces/{workspace}/brain/evaluations/run
```

The default development scanner is deterministic and network-free. Staging/production should use the ClamAV adapter and fail-closed policy. The S3-compatible storage adapter is configured only through environment variables. See `docs/COMPANY_BRAIN_HARDENING.md`.


## Revenue OS endpoints (Backend Sprint 9)

```text
GET  /api/v1/workspaces/{workspace}/revenue/overview
POST /api/v1/workspaces/{workspace}/revenue/duplicates/check

GET/POST   /api/v1/workspaces/{workspace}/revenue/accounts
PATCH      /api/v1/workspaces/{workspace}/revenue/accounts/{account_id}
GET/POST   /api/v1/workspaces/{workspace}/revenue/contacts
PATCH      /api/v1/workspaces/{workspace}/revenue/contacts/{contact_id}

GET/POST   /api/v1/workspaces/{workspace}/revenue/signals
PATCH      /api/v1/workspaces/{workspace}/revenue/signals/{signal_id}
POST       /api/v1/workspaces/{workspace}/revenue/signals/{signal_id}/convert

GET/POST   /api/v1/workspaces/{workspace}/revenue/leads
PATCH      /api/v1/workspaces/{workspace}/revenue/leads/{lead_id}
POST       /api/v1/workspaces/{workspace}/revenue/leads/{lead_id}/promote

GET/POST   /api/v1/workspaces/{workspace}/revenue/opportunities
PATCH      /api/v1/workspaces/{workspace}/revenue/opportunities/{opportunity_id}
GET/POST   /api/v1/workspaces/{workspace}/revenue/activities
GET/POST   /api/v1/workspaces/{workspace}/revenue/followups
PATCH      /api/v1/workspaces/{workspace}/revenue/followups/{followup_id}
GET/POST   /api/v1/workspaces/{workspace}/revenue/meetings
PATCH      /api/v1/workspaces/{workspace}/revenue/meetings/{meeting_id}
GET/POST   /api/v1/workspaces/{workspace}/revenue/proposals
PATCH      /api/v1/workspaces/{workspace}/revenue/proposals/{proposal_id}
GET/POST   /api/v1/workspaces/{workspace}/revenue/handoffs
```

These endpoints persist governed internal state only. They do not send messages, make calls, create external events, transmit proposals or charge payments.


## Customer Experience and Unified Inbox endpoints (Backend Sprint 10)

```text
GET       /api/v1/workspaces/{workspace}/customer-experience/overview
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/customers
PATCH     /api/v1/workspaces/{workspace}/customer-experience/customers/{customer_id}
GET       /api/v1/workspaces/{workspace}/customer-experience/customers/{customer_id}/history
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/channels
PATCH     /api/v1/workspaces/{workspace}/customer-experience/channels/{channel_id}
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/conversations
PATCH     /api/v1/workspaces/{workspace}/customer-experience/conversations/{conversation_id}
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/conversations/{conversation_id}/messages
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/cases
PATCH     /api/v1/workspaces/{workspace}/customer-experience/cases/{case_id}
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/reply-drafts
POST      /api/v1/workspaces/{workspace}/customer-experience/reply-drafts/{draft_id}/review
GET/POST  /api/v1/workspaces/{workspace}/customer-experience/escalations
POST      /api/v1/workspaces/{workspace}/customer-experience/escalations/{escalation_id}/transition
```

These endpoints persist internal governed state only. Outbound channel enablement and external message delivery are blocked. P1/P2 reply drafts require Approval Center clearance, and escalations never trigger a real message or call in this sprint.


## Integration Connector Foundation endpoints (Backend Sprint 11)

```text
GET        /api/v1/workspaces/{workspace}/integrations/overview
GET        /api/v1/workspaces/{workspace}/integrations/providers
GET/POST   /api/v1/workspaces/{workspace}/integrations/connections
PATCH      /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}
GET/POST   /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/credentials
POST       /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/oauth/start
POST       /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/oauth/callback
GET/POST   /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/webhooks
POST       /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/sandbox-ingest
POST       /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/health-check
GET        /api/v1/workspaces/{workspace}/integrations/sync-runs
GET        /api/v1/workspaces/{workspace}/integrations/health-checks
POST       /api/v1/integrations/webhooks/{endpoint_id}
```

Credential payloads are encrypted and never returned by API responses. OAuth remains sandbox-only by default; a Gmail staging connection may perform a real read-only Google OAuth exchange only when explicitly enabled by secure server configuration. Webhooks require HMAC SHA-256 signatures, short replay windows and unique event IDs. Sandbox and Gmail ingestion accept inbound records only and create internal Unified Inbox state with `external_action=false`.

## Gmail provider-specific read-only connector (Backend Sprint 12)

```text
GET  /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/gmail/status
POST /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/gmail/sync
GET  /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/attachments
```

The Gmail adapter uses the official Gmail read-only OAuth scope, encrypted refresh tokens, automatic access-token rotation, bounded initial sync, `historyId` incremental sync, duplicate control and attachment metadata-only indexing. Sync execution runs through the controlled worker (`integration.gmail_sync`). Live mode is disabled by default and requires staging configuration plus HTTPS OAuth callbacks. See `docs/GMAIL_READONLY_CONNECTOR.md`.

## Staging runtime health and logging

- `/api/v1/health/live` verifies that the API process is running.
- `/api/v1/health/ready` verifies PostgreSQL, Redis, private Company Brain storage and malware-scanner availability.
- Staging/production use structured JSON request logs with an `X-Request-ID` response header.
- API docs are disabled by default outside development/test unless `EXPOSE_API_DOCS=true` is explicitly set.
- `TRUSTED_HOSTS` and HTTPS-only CORS origins are mandatory staging controls.
