# Sprint 12 — Gmail Read-Only Connector & Staging Hardening

## Scope

This sprint adds the first provider-specific, production-shaped connector while preserving the platform's no-outbound-action boundary.

### Implemented

- Provider-neutral Gmail read-only adapter using the Gmail REST API.
- OAuth 2.0 authorization-code flow with state validation and PKCE.
- Encrypted access/refresh-token credential references with rotation evidence.
- Automatic access-token refresh through the encrypted credential vault.
- Bounded first sync using Gmail message listing and message detail retrieval.
- Incremental sync using Gmail history cursors, with safe fallback when a cursor expires.
- Controlled-worker handler: `integration.gmail_sync`.
- Provider request budgeting, rate-limit evidence, sync cursor/history, retries, and audit events.
- Unified Inbox ingestion for inbound Gmail messages only.
- Attachment metadata persistence without downloading attachment bodies.
- Gmail connection status, OAuth initiation/callback, sync queueing, and attachment metadata UI.
- Staging preflight validation and secure environment templates.

## Safety Boundaries

The connector cannot:

- Send, reply to, forward, archive, label, delete, or modify email.
- Download attachment bodies.
- Execute an outbound provider action.
- Start live mode without explicit environment configuration and OAuth credentials.
- Bypass tenant membership, role permissions, approval controls, or audit logging.

The only requested Gmail scope is:

`https://www.googleapis.com/auth/gmail.readonly`

## Validation Completed

- Backend test suite: 77 passing tests across three controlled groups.
- Gmail connector/API tests: 16 passing tests.
- Python compile validation: passed.
- Fresh Alembic migration: passed; head `3b4c5d6e7f80`.
- Tenant 001 bootstrap: passed.
- OpenAPI export: passed; 105 total paths.
- Frontend architecture validation: passed.
- 24/24 modules and 26/26 workspace route files preserved.
- Frontend static lint: passed.
- TypeScript strict typecheck: passed.
- Authenticated integration-page smoke test: HTTP 200.
- Gmail staging preflight with secure sample configuration: passed.
- Next.js optimized compilation and type validation passed; the sandbox stopped during the later page-data/build-trace stage, so a complete build exit-code is not claimed.

## Deployment Note

Live Gmail synchronization remains disabled by default. Enable it only in staging after providing a Google OAuth client, an approved HTTPS callback URL, a secure credential-encryption key, PostgreSQL, Redis, and the worker service.
