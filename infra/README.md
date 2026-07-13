# Infrastructure

## Development services

```bash
npm run runtime:dev
```

Starts local PostgreSQL and Redis from `docker-compose.dev.yml`.

## Staging stack

`docker-compose.staging.yml` is a production-like staging definition containing:

- PostgreSQL
- password-protected Redis
- MinIO private object storage
- ClamAV
- Alembic migration job
- Tenant 001 bootstrap job
- FastAPI API
- controlled worker
- standalone Next.js web app
- Caddy TLS/reverse proxy
- manual backup and guarded restore profiles

Use `docs/STAGING-DEPLOYMENT.md`; never commit `.env.staging`.
