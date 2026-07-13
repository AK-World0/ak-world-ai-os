# Phase 3 — Backend Sprint 5: Controlled Worker Foundation

## Delivered
- Redis-backed queue broker.
- Runnable controlled worker process.
- Database-backed worker heartbeat and stale-worker detection.
- Interval scheduler with idempotent occurrence keys.
- Job idempotency protection per tenant.
- Approval-gated jobs linked to Approval Center decisions.
- Automatic retry with bounded exponential backoff.
- Job event/evidence timeline.
- Safe internal handlers only: tenant system snapshot and controlled retry validation.
- No external APIs, messaging, publishing, payments, production edits or AI model execution.

## Run locally
```bash
npm run runtime:dev
npm run api:migrate
npm run api:dev
npm run worker:dev
npm run dev:web
```

## Safety boundary
The worker registry rejects unknown handler keys. Adding an external or destructive handler requires a separate approved sprint, explicit permissions, integration credentials, idempotency semantics, evidence collection and staging tests.
