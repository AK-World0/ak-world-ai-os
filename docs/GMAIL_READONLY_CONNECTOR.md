# Gmail Read-only Connector — Sprint 12

## Scope

This connector reads authorized Gmail mailbox data into AK World AI OS Unified Inbox. It does not send, modify, trash, label, archive, or delete Gmail messages. The approved OAuth scope is:

```text
https://www.googleapis.com/auth/gmail.readonly
```

## Runtime flow

```text
Google OAuth 2.0 + PKCE
→ encrypted access/refresh token reference
→ controlled worker job
→ initial messages.list or incremental history.list
→ messages.get(format=full)
→ safe message normalization
→ attachment metadata only
→ Unified Inbox persistence
→ audit and sync evidence
```

## Incremental cursor strategy

- First sync uses a bounded `messages.list` query and then stores the mailbox `historyId`.
- Later syncs use `users.history.list` with `messageAdded` events.
- If Google reports that the history cursor is no longer available, the connector performs a bounded full-sync fallback using `GMAIL_INITIAL_QUERY` and `GMAIL_SYNC_MAX_MESSAGES`.
- Duplicate Gmail message IDs are blocked by tenant + connection message identity.

## Token rotation

- OAuth token payloads are encrypted server-side.
- Raw tokens and encrypted ciphertext are never returned by API responses.
- Access tokens are refreshed before expiry using the encrypted refresh token.
- Rotation count, rotation time, expiry, fingerprint and audit evidence are stored.
- If no refresh token is available, the connection must be re-authorized.

## Attachment policy

Only attachment metadata is persisted:

- provider attachment ID
- filename
- MIME type
- byte size
- content ID
- inline/attachment flag

Attachment bodies are not downloaded in this sprint.

## Worker job

```text
handler_key = integration.gmail_sync
```

A manual sync is queued through:

```text
POST /api/v1/workspaces/{workspace}/integrations/connections/{connection_id}/gmail/sync
```

The Job / Run Center records retries, failures, result evidence and worker state.

## Safety boundaries

Disabled:

- Gmail send
- Gmail modify/label/archive/trash/delete
- attachment content download
- WhatsApp send
- social publishing
- payment actions
- browser/computer control

## Staging activation checklist

1. Configure Google OAuth consent and an HTTPS redirect URI.
2. Set `APP_ENV=staging`.
3. Set a strong `JWT_SECRET` and separate `INTEGRATION_SECRET_KEY`.
4. Use PostgreSQL and Redis.
5. Set `GMAIL_LIVE_READONLY_ENABLED=true`.
6. Set Google client ID/secret and allowed callback URI.
7. Run migrations.
8. Run `python scripts/validate_gmail_staging.py`.
9. Connect one test mailbox only.
10. Execute an initial sync and verify: no outbound action, token encryption, cursor persistence, deduplication and attachment metadata-only behavior.
