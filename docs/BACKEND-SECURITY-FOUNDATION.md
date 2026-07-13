# Backend Security Foundation

## Current controls

- Argon2 password hashing.
- Signed JWT access tokens with issuer, audience and expiry validation.
- HTTP-only, SameSite=Lax browser session cookie managed by the Next.js BFF.
- Bearer token is not exposed to browser JavaScript.
- Same-origin checks for browser login, logout and API mutations when an `Origin` header is present.
- Active-user validation on authenticated requests.
- Active tenant membership validation on workspace-scoped requests.
- Tenant IDs applied to approvals, audit events and job runs.
- RBAC permission checks before governed reads/writes.
- Audit events for approval and job mutations.
- Validated job state transitions and retry limits.
- Production configuration rejects the development JWT secret.
- Real bootstrap credentials are environment-only.
- Basic application response headers: no-sniff, frame denial, strict referrer policy and restricted browser permissions.

## Important limitations before public beta

This is a stronger secure foundation, not a completed production security program. Before public beta add:

- Refresh-token rotation, token revocation or a server-side session store.
- Login throttling, lockout rules and abuse protection.
- Email verification and password reset flow.
- MFA for owner/admin accounts.
- Full CSRF token defense if cookie/session behavior expands beyond the current same-origin BFF pattern.
- Secret vault/KMS integration.
- Structured request logging with sensitive-field redaction.
- Database row-level defense strategy where appropriate.
- Backup/restore testing.
- Automated dependency scanning in CI.
- A strict Content Security Policy after final third-party asset requirements are known.
- Incident response, key rotation and session invalidation procedures.
