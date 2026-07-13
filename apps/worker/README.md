# Controlled Worker

This process executes only handlers registered in `SAFE_HANDLER_KEYS`. It does not send email, WhatsApp messages, publish social content, spend money, modify production websites, or call external AI providers.

Run after PostgreSQL/SQLite migrations and Redis are available:

```bash
PYTHONPATH=apps/api python apps/worker/run.py
```

Environment:
- `DATABASE_URL`
- `REDIS_URL`
- `WORKER_KEY` (optional)
- `WORKER_QUEUE` (optional, default `default`)

## Gmail read-only sync handler

```text
integration.gmail_sync
```

The handler requires a staging Gmail connection, encrypted OAuth token credential and `GMAIL_LIVE_READONLY_ENABLED=true`. It performs inbound read-only synchronization only. Attachment bodies and all outbound actions are disabled.
