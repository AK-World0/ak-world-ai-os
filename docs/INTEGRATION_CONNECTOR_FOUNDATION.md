# Integration Connector Foundation — Sprint 11

## Scope

This sprint creates the governed connector control plane for AK World AI Business OS. It does not enable live provider writes.

## Runtime boundaries

- Environment is forced to `sandbox`.
- Connection mode is forced to `read_only`.
- Provider outbound capabilities are disabled.
- Sandbox ingestion can only create internal customer, conversation and inbound message records.
- Every imported message stores `external_action=false`.
- No OAuth provider token exchange is performed.

## Credential security

Credential payloads are encrypted server-side with a key derived from `INTEGRATION_SECRET_KEY`. API responses expose only:

- Credential reference ID
- Credential key and kind
- SHA-256 fingerprint
- Key version
- Status and expiry metadata

Raw secret values and encrypted ciphertext are never returned. Staging and production reject the development integration secret.

## OAuth state and PKCE

OAuth-capable providers use:

- Cryptographically random state
- SHA-256 state hash at rest
- PKCE verifier hash at rest
- S256 code challenge
- Ten-minute expiry
- One-time callback consumption

The current callback validates the flow and marks a sandbox connection as connected. It deliberately does not exchange or persist a live provider access token.

## Webhook verification

Signed webhook endpoints use:

- HMAC SHA-256 over `<timestamp>.<raw_body>`
- Configurable 30–1800 second replay window
- Constant-time signature comparison
- Unique external event ID per endpoint
- Payload SHA-256 evidence
- Duplicate delivery acknowledgement without reprocessing

## Sync and rate limits

Every connection stores:

- Cursor
- Rate-limit limit and remaining allowance
- Last sync and last health check
- Error state

Every sync run stores read/imported/skipped/failed counts, before/after cursors and evidence. The safe ingestion adapter blocks execution when the connection allowance is insufficient.

## Unified Inbox handoff

Read-only sandbox events are normalized into:

1. Customer identity
2. Communication channel
3. Conversation
4. Inbound message
5. Customer activity evidence

External message IDs are namespaced by connection and deduplicated.

## Disabled capabilities

- Email send
- WhatsApp send
- Social publishing
- Provider record updates
- Live OAuth token exchange
- External calendar writes
- Payments
- Browser/computer actions
- Automatic outbound AI actions
