# Phase 3 — Backend Foundation Sprint 1

## Scope completed

This sprint establishes the first real backend platform foundation without connecting paid AI providers or external business integrations.

### Implemented

- FastAPI application under `apps/api`.
- Configurable SQLAlchemy 2 database layer.
- PostgreSQL-first environment example plus SQLite smoke-development fallback.
- Alembic migration system and initial schema migration.
- Tenant model with **AK World reserved as Tenant 001 (`TNT-001`, slug `ak-world`)**.
- User accounts and Argon2 password hashing.
- JWT access-token authentication.
- Tenant membership checks on every workspace-scoped request.
- Data-driven roles and permissions.
- Built-in Owner, Admin, Manager, Member and Viewer roles.
- Approval request primitive with approve/reject decisions.
- Audit event primitive.
- Job/run primitive for future background workers and autonomous agents.
- Audit emission for approval and job mutations.
- Bootstrap script for Tenant 001 and the first owner account.
- PostgreSQL development Docker Compose file.
- Automated API tests covering health, authentication, Tenant 001, tenant isolation, RBAC, approvals, audit events and jobs.
- OpenAPI contract export for later typed frontend client generation.

## Current API surface

```text
GET  /api/v1/health
POST /api/v1/auth/login
GET  /api/v1/auth/me
GET  /api/v1/workspaces
GET  /api/v1/workspaces/{workspace}/context

GET  /api/v1/workspaces/{workspace}/approvals
POST /api/v1/workspaces/{workspace}/approvals
POST /api/v1/workspaces/{workspace}/approvals/{approval_id}/decision

GET  /api/v1/workspaces/{workspace}/audit

GET  /api/v1/workspaces/{workspace}/jobs
POST /api/v1/workspaces/{workspace}/jobs
```

## Tenant isolation rule

A workspace URL is never treated as authority. The API resolves the authenticated user, then checks an active membership for the requested workspace. An existing tenant without membership returns 404 to avoid leaking workspace existence.

## Authentication rule

The access token identifies the user. Tenant authority is **not** trusted from token claims. Workspace role and permissions are loaded from the database on tenant-scoped requests so revoked memberships or changed permissions take effect without minting a new tenant-specific token.

## Password and secret rule

- No real admin password is committed.
- Tenant 001 bootstrap requires `AK_ADMIN_EMAIL` and `AK_ADMIN_PASSWORD` environment variables.
- Passwords are hashed with Argon2.
- Production rejects the built-in development JWT secret.
- `.env` files remain ignored by Git.

## Initial permission catalog

```text
workspace.view
users.manage
permissions.manage
approvals.view
approvals.manage
audit.view
jobs.view
jobs.manage
integrations.manage
billing.manage
ai.execute
```

These are foundation permissions only. Module-level and action-level permissions will expand as real modules become data-backed.

## What is intentionally not connected yet

- Frontend login to live backend session handling.
- PostgreSQL production/staging instance.
- Redis queue and worker runtime.
- AI model providers.
- Gmail, WhatsApp, social or other external connectors.
- Billing processor.
- Real autonomous execution.
- Company Brain document/vector ingestion.

## Next recommended backend slice

1. Connect frontend login and secure session handling.
2. Add workspace bootstrap/context loading to the Next.js shell.
3. Make Command Center the first data-backed module slice.
4. Add AI Employee Registry persistence.
5. Add Projects & Tasks persistence.
6. Add Company Brain metadata/sources foundation.
7. Introduce Redis/worker only when the first true background job needs it.
