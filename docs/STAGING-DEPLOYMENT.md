# Staging Deployment Runbook

This stack is production-like but remains a **staging** environment. It runs the web app, API, worker, PostgreSQL, authenticated Redis, private S3-compatible Company Brain storage, ClamAV, Caddy TLS/reverse proxy, migrations, Tenant 001 bootstrap, health checks, log rotation and manual database backup/restore jobs.

## 1. VPS prerequisites

- Linux VPS with Docker Engine and Docker Compose v2
- Public DNS record pointing the staging hostname to the VPS
- TCP 80 and 443 open
- At least 4 GB RAM recommended because ClamAV and the application services run together
- A separate off-server location for copying database backups

Do not deploy from a laptop folder containing real `.env` files. Keep secrets on the VPS only.

## 2. Prepare the environment

```bash
cp .env.staging.example .env.staging
chmod 600 .env.staging
```

Replace every placeholder. Use separate random values for PostgreSQL, Redis, MinIO, JWT and integration encryption. PostgreSQL password characters used in a URL must be URL-encoded.

Validate before Docker starts:

```bash
npm run staging:validate
npm run staging:config
```

`staging:config` requires Docker Compose and renders the final configuration without starting it.

## 3. Start staging

```bash
npm run staging:up
npm run staging:logs
```

Startup order is controlled:

```text
PostgreSQL + Redis + MinIO + ClamAV
→ private bucket initialization
→ Alembic migrations
→ Tenant 001 bootstrap
→ API + worker
→ Next.js web
→ Caddy HTTPS reverse proxy
```

Only Caddy publishes ports. PostgreSQL, Redis, MinIO, ClamAV, API and worker remain on the internal Docker network.

## 4. Health endpoints

- `https://HOST/_health/api/live` — API process liveness
- `https://HOST/_health/api` — database, Redis, storage and malware-scanner readiness
- `https://HOST/_health/web` — Next.js plus backend readiness

Run smoke checks:

```bash
set -a; . ./.env.staging; set +a
npm run staging:smoke
```

Set `AK_SMOKE_EMAIL` and `AK_SMOKE_PASSWORD` only in a protected operator environment to include authenticated login, session and Command Center checks.

## 5. Database backups

Create a manual backup:

```bash
npm run staging:backup
```

The backup profile creates a PostgreSQL custom-format dump and SHA-256 sidecar in the `backup_data` Docker volume. Copy backups off the VPS regularly. A host cron may call the same command daily; Docker Compose itself is not used as a scheduler.

List files:

```bash
docker compose --env-file .env.staging -f infra/docker-compose.staging.yml \
  --profile maintenance run --rm --entrypoint sh backup -c 'ls -lh /backups'
```

Restore is intentionally destructive and requires an exact confirmation value:

```bash
RESTORE_FILE=/backups/ak_world_os_YYYYMMDDTHHMMSSZ.dump \
CONFIRM_RESTORE=YES_RESTORE_STAGING \
docker compose --env-file .env.staging -f infra/docker-compose.staging.yml \
  --profile restore run --rm restore
```

The restore script first creates a pre-restore safety dump.

## 6. Logging and evidence

- API application and request logs are JSON on stdout.
- Caddy access logs are JSON on stdout.
- Docker log files rotate at 10 MB with five files per service.
- Job, AI, approval, integration and business mutations continue to use database audit evidence.
- Raw OAuth tokens, passwords and integration secrets must never be written to logs.

## 7. Rollback

1. Take a database backup.
2. Record the current source archive/hash or Git commit.
3. Deploy the previous approved source image set.
4. Run migrations only forward unless an explicitly reviewed downgrade exists.
5. Restore the database only when schema/data recovery is required and after owner approval.
6. Run all three health endpoints and the staging smoke test.

## 8. Current safety boundaries

The stack does not enable external AI providers, outbound email, WhatsApp delivery, social publishing, payments, browser control or production website edits. Gmail live read-only remains disabled unless its explicit environment switch and OAuth credentials are provided.
