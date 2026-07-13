# AK World AI Business Operating System

Unified production foundation based on the audited TailAdmin and Dreams AI reference packages.

## Current status

- All 24 core frontend module workspaces are implemented.
- TailAdmin-inspired business shell and Dreams AI-inspired specialist patterns use one design system.
- FastAPI, SQLAlchemy, Alembic, Tenant 001, RBAC, approvals, audit and job primitives are implemented.
- **Phase 3 Sprint 14 is complete:** the full application foundation now includes secure login/session/workspace controls, persistent business modules, controlled workers, provider-neutral AI execution, hardened Company Brain, Revenue OS, Customer Experience, read-only connector foundations, and a production-like staging deployment stack with health checks, TLS reverse proxy, backups and rollback controls.
- The AI Workspace now runs safe internal text analysis and permission-aware Company Brain analysis with traceable citations. No paid/external AI provider, business integration, payment processor or autonomous external action is connected yet.

## Local start

### 1. Backend

```bash
cd apps/api
python -m venv .venv
# Activate the environment.
pip install -e ".[dev]"
cp .env.example .env
# Replace JWT_SECRET, AK_ADMIN_EMAIL and AK_ADMIN_PASSWORD.
alembic upgrade head
python scripts/seed_tenant_001.py
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend

In a second terminal:

```bash
npm install
cp apps/web/.env.example apps/web/.env.local
npm run dev
```

Open `http://localhost:3000/login` and use the owner credentials configured in `apps/api/.env`.

## Secure session architecture

The browser signs in through Next.js. Next.js stores the FastAPI access token in an HTTP-only, SameSite cookie and proxies authenticated API requests server-side. Browser JavaScript never receives the bearer token.

## Repository structure

```text
apps/web                 Next.js frontend + same-origin BFF session/proxy routes
apps/api                 FastAPI backend
packages/ui              Unified design system
packages/agents          Future agent definitions/tools
packages/integrations    Future connectors/adapters
packages/schemas         Future shared contracts
references/              Reference integrity hashes/read-only source policy
infra/                    Development infrastructure
docs/                     Architecture notes
```

## Non-negotiable rules

1. Do not edit the two original reference packages.
2. Do not blindly merge 212 static pages into production.
3. Rebuild selected patterns as reusable typed components.
4. Keep one token system, shell, navigation and icon strategy.
5. High-risk actions require approval gates.
6. Registry state changes must never imply that external execution is connected.
7. Never expose bearer tokens to browser JavaScript.

## Validation status

- Backend automated tests: **82/82 passed** across the complete API test suite.
- Python compile validation: passed.
- Empty-database Alembic upgrade through `4c5d6e7f8091`: passed.
- Frontend architecture validation: passed (24/24 core modules, 26/26 workspace routes).
- Static frontend lint: passed (69 source files scanned).
- TypeScript strict typecheck: passed.
- Next.js production compilation and 10/10 static-page generation: passed. The sandbox runner timed out during final build-trace collection, so no final process exit-code claim is made.
- Staging Compose YAML structure, environment validator, backup/restore shell syntax and smoke-test script compilation: passed.
- `npm audit`: 0 critical, 0 high, 2 moderate; no unsafe forced breaking update applied.

## Next recommended phase

Deploy this approved staging stack on a VPS with real DNS, generated secrets and off-server backup copying. After health/smoke validation, connect Google OAuth in read-only mode and verify real Gmail/Calendar ingestion before enabling any outbound action.

## Controlled worker runtime (Phase 3 Sprint 5)

The first background runtime is now available with Redis queueing, interval schedules, worker heartbeats, approval-gated jobs, tenant-scoped idempotency, bounded retries, and evidence timelines.

```bash
npm run runtime:dev
npm run api:migrate
npm run api:dev
npm run worker:dev
npm run dev:web
```

Only safe internal handlers are registered. External messaging, publishing, payments, production edits, browser control, and AI-provider execution remain disabled.

## Provider-neutral AI gateway + Company Brain (Phase 3 Sprints 6–7)

Governed AI execution is available for `text.safe_analysis` and `text.company_brain_analysis`. It uses an internal deterministic adapter to validate routing, idempotency, token estimates, micro-USD cost accounting, usage history and audit evidence. External provider adapters are registered as disabled placeholders and no provider credentials are accepted in this sprint.

## Company Brain ingestion, retrieval and hardening (Phase 3 Sprints 7–8)

Approved machine-readable documents can be malware-scanned, stored through a private provider-neutral adapter, queued to the controlled worker, extracted, chunked and retrieved with structured source policies and citation evidence. BM25 retrieval quality can be measured with repeatable evaluation cases. OCR, external embeddings and external model providers remain disabled.

## Revenue OS persistence (Phase 3 Sprint 9)

Revenue Intelligence, Lead Generation and CRM & Sales now use real tenant-scoped records. Exact duplicates are blocked, only qualified leads may enter the CRM pipeline, proposal commitments require Approval Center clearance, and every mutation is audited. Email, WhatsApp, calls, external calendar writes, proposal transmission and payments remain disabled.


## Customer Experience + Unified Inbox persistence (Phase 3 Sprint 10)

Customer identities, communication-channel metadata, conversations, messages, support cases, SLA state, governed AI reply drafts, escalations and customer history now use tenant-scoped records. High-risk drafts are held behind Approval Center clearance. Outbound connectors and every external delivery action remain disabled.


## Integration Connector Foundation (Phase 3 Sprint 11)

Module 23 now uses live tenant-scoped integration records. The platform includes an encrypted credential vault reference layer, OAuth 2.0 state + PKCE sessions, HMAC-signed webhook verification with replay protection and event deduplication, provider health records, per-connection rate-limit state, sync cursors/history, and read-only sandbox ingestion into Unified Inbox. No provider token exchange, outbound delivery or external write is enabled.

## Current milestone — Gmail Read-only Connector Sprint 12

The provider-neutral integration layer now includes a configuration-gated Gmail read-only adapter with OAuth PKCE, encrypted token rotation, controlled-worker incremental sync, Gmail history cursors, safe Unified Inbox ingestion, attachment metadata and staging preflight validation. All outbound Gmail actions remain disabled.

## Sprint 13

Google Calendar read-only sandbox mirror, governed routing rules and connector monitoring were added. Outbound calendar/email actions remain disabled.

## Current milestone — Staging Deployment Foundation Sprint 14

A production-like staging stack is now defined with non-root application images, PostgreSQL, authenticated Redis, MinIO private storage, ClamAV, migration/bootstrap jobs, API, controlled worker, standalone Next.js, Caddy TLS/reverse proxy, dependency readiness checks, structured JSON logs, Docker log rotation, guarded PostgreSQL backup/restore and staging smoke tests.

No VPS, DNS or external-provider credentials were supplied, so the stack has been prepared and validated locally but not deployed to a remote server. Follow `docs/STAGING-DEPLOYMENT.md`.
