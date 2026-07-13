# Phase 3 Sprint 2 — Validation Record

## Automated backend

- Python compile validation: PASS
- FastAPI tests: 11/11 PASS
- Tenant isolation and RBAC tests: PASS
- Approval lifecycle/audit tests: PASS
- Job state transition/audit tests: PASS
- Live Command Center count test: PASS

## Automated frontend

- Frontend architecture validator: PASS
- 24/24 numbered modules registered: PASS
- 26/26 workspace page files present: PASS
- Repository static lint: PASS
- TypeScript strict typecheck: PASS
- Next.js optimized compilation: PASS
- Static page generation: PASS
- Runtime window ended at `Collecting build traces`; final process exit success is not claimed.

## Integrated smoke test

- Unauthenticated `/app/ak-world/home` redirected to login: PASS (HTTP 307)
- BFF login with owner credentials: PASS (HTTP 200)
- Session cookie flags: `HttpOnly`, `SameSite=Lax`, `Path=/`, one-hour max age: PASS
- Browser-facing login response did not contain bearer token: PASS
- `/api/session/me`: PASS
- Live workspace context through BFF: PASS
- Live Command Center through BFF: PASS
- Authenticated Home, Approval Center and Job Center: PASS (HTTP 200)
- Live approval decision mutation: PASS
- Live job state mutation: PASS
- Secure logout and post-logout 401: PASS
- Cross-origin mutation rejection: PASS (HTTP 403)
- Same-origin mutation acceptance: PASS (HTTP 201)

## Dependency status

- Critical advisories: 0
- High advisories: 0
- Moderate advisories: 2
- No forced breaking dependency update was applied.
