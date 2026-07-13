# Phase 3 Sprint 6 Validation

## Automated results

- Backend automated tests: **36 passed**.
- Python compile validation: **passed**.
- Editable API installation (`pip install -e ".[dev]"`): **passed** after explicit setuptools package discovery was added.
- Empty-database Alembic upgrade: **passed**.
- Migration head: `d6e7f8a9b0c1`.
- Tenant 001 bootstrap plus provider/model/route seed: **passed**.
- FastAPI OpenAPI export: **passed**.
- Frontend architecture validation: **passed**.
- Core numbered modules: **24/24**.
- Workspace page files: **26/26**.
- Frontend static lint: **passed**.
- TypeScript strict typecheck: **passed**.
- Next.js optimized compilation: **passed**.
- Next.js static page generation: **8/8 passed**.
- Build manifest and `BUILD_ID` were produced. The available command runner timed out after the final route table was emitted, so no process exit-code claim is made.
- npm audit: **0 critical, 0 high, 2 moderate**. No unsafe forced breaking update was applied.

## Integrated BFF/runtime smoke results

- Secure login through Next.js BFF: **HTTP 200**.
- Authenticated AI Workspace page: **HTTP 200**.
- Session endpoint: **HTTP 200**.
- AI gateway status through BFF proxy: **HTTP 200**.
- Safe text execution through BFF proxy: **HTTP 201**.
- Routed execution status: `completed`.
- Token and cost metering: recorded.
- External actions allowed: `false`.

## Safety validation

- Only `text.safe_analysis` is accepted.
- The active adapter performs no network call.
- OpenAI, Anthropic and Google adapters remain disabled records only.
- Unknown task types are rejected by request validation.
- Disabled providers cannot be routed.
- Tenant-scoped idempotency prevents duplicate usage-ledger records.
- Full prompt text is not stored in the execution row; only SHA-256 hash and a short preview are retained.
- Successful execution writes one usage-ledger record and one audit event.
- No web, Company Brain retrieval, files, tools, messaging, publishing, payments or computer control is enabled.
