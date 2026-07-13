# Phase 3 — Backend Integration Sprint 2

## Scope completed

This sprint connects the previously static frontend shell to the FastAPI foundation through a same-origin Next.js backend-for-frontend (BFF) layer.

### Secure session flow

1. Browser submits credentials to `POST /api/session/login` on Next.js.
2. Next.js forwards the credentials server-to-server to FastAPI.
3. FastAPI verifies the Argon2 password and returns a signed access token.
4. Next.js stores that token in an **HTTP-only, SameSite=Lax cookie**.
5. Browser JavaScript never receives or stores the token.
6. Frontend data calls go through `/api/backend/*`; the BFF adds the bearer token server-side.
7. Sign-out clears the server-managed session cookie.

Cross-origin mutation requests are rejected when an `Origin` header does not match the application origin. Basic response hardening headers are configured in Next.js.

### Frontend integration

- Real login form replaces the demo-entry link.
- `/app/*` routes require the session cookie at middleware level.
- The Auth Provider verifies the token with FastAPI before rendering the workspace.
- Tenant 001 workspace context, current user, role and permissions load from the live API.
- Sidebar, header and account drawer show the authenticated owner/workspace data.
- Account drawer provides secure sign-out.
- Approval and job indicators in the global shell load live backend counts.

### First live module slices

- **Command Center** now reads real approval, job and audit counters from the database.
- **Approval Center** lists live requests and supports permission-gated approve/reject decisions.
- **Job / Run Center** lists live job records and supports validated state transitions.
- Safe local demo seeding is idempotent and creates records only; it does not execute any external action.

### New API surface

```text
GET  /api/v1/workspaces/{workspace}/command-center
POST /api/v1/workspaces/{workspace}/jobs/{job_id}/action
```

Supported governed job actions:

```text
start, pause, retry, complete, fail, cancel
```

### Important boundaries

- JWT revocation/refresh tokens are not implemented yet; the short-lived access session is currently one hour by default.
- Redis, worker execution, schedules and external integrations are still disabled.
- Job state changes update the governed registry only; they do not run tools or agents.
- The Next.js middleware checks cookie presence for fast routing, while the Auth Provider and FastAPI perform actual token/membership validation.
