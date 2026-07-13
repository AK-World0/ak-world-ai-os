# @ak-world/schemas

Reserved for shared frontend/backend contracts.

Current source of truth for backend request/response schemas is `apps/api/app/schemas`. The FastAPI OpenAPI contract is exported to `apps/api/openapi.json`. A later sprint can generate typed TypeScript clients from that contract instead of manually duplicating API types.
