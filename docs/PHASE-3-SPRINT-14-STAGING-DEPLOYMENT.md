# Phase 3 Sprint 14 — Staging Deployment Foundation

Implemented:

- Multi-stage/non-root Docker images for Next.js, FastAPI and controlled worker
- Production-like Compose stack for PostgreSQL, authenticated Redis, MinIO, ClamAV, migrations, Tenant 001 bootstrap, API, worker, web and Caddy
- Private internal network; only reverse proxy exposes host ports
- API liveness/readiness checks for database, Redis, private storage and malware scanner
- Worker heartbeat health check and web-to-backend readiness check
- Structured JSON API request logs, Caddy JSON access logs and Docker rotation
- Environment placeholder/secret/HTTPS preflight validation
- PostgreSQL custom-format backup, checksum, retention and guarded restore scripts
- Public and optional authenticated staging smoke tests
- Runbook for deployment, backups, rollback and safety boundaries

Not performed in this sprint:

- No VPS credentials were provided, so no remote deployment was attempted.
- No DNS/TLS certificate was issued.
- No live Gmail/Calendar OAuth credentials were added.
- No outbound integration or paid AI provider was enabled.
