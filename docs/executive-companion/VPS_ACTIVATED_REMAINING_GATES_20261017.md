# VPS activation verified — 2026-10-17

Owner terminal output confirms the ed0db86 API and companion worker activated successfully:
isolated PostgreSQL runtime role, Redis, Company Brain local volume, ClamAV, signed speech
infrastructure probe, companion heartbeat, TLS-verified :8443 route to the new API.
Original runtime/shared proxy, original database/storage and Android signer unchanged.
The existing HTTPS proxy uses directory bind /candidate with config /candidate/Caddyfile.
No main/product-branch merge or final installer release has been performed.

## Active source gap being repaired
FCM was deliberately left disabled in the isolated environment. The companion worker
does not run the legacy worker's general notification loop.
companion_delivery.py adds an explicitly activated, fixed tenant/owner/time-cutoff fallback
for new completed companion reminder jobs only, reusing existing encrypted token/HMAC relay
and durable delivery identities. It checks current owner/device/membership/task authorization,
does not replay copied history, does not materialize default jobs or run global notifications,
and does not treat a relay acknowledgement as visible delivery.
No real push is sent by the tests; fixtures intercept the HTTP relay.

This is source implementation only until CI passes and a matching isolated image/config is
deployed with a persisted activation cutoff. Existing staging remains on ed0db86 with FCM off.
Required environment for future authorized activation:
COMPANION_NOTIFICATION_DELIVERY_ENABLED=1,
COMPANION_DELIVERY_TENANT_ID, COMPANION_DELIVERY_OWNER_ID,
COMPANION_DELIVERY_NOT_BEFORE (timezone-aware persisted cutoff), plus existing FCM settings.
Actual scope values stay in root-only VPS environment files, never GitHub or chat.

Remaining implementation scope still includes Android continuous streaming and the
reference comparison's broader planning/execution and milestone flow.
Existing-key Android update, consolidated exact-source installer and one final physical
acceptance remain required. No final product PASS is claimed.

## Verified source engineering result
Source d035dcf5c4e76da3ec65556a0d79abf8bc453c1c:
combined engineering run 39019288687 completed SUCCESS.
Full API: 694 passed, 3 warnings, 805.42 seconds. Alembic single head and disposable
PostgreSQL migrations passed. Windows Electron/VRM, Android debug/unsigned release,
existing relay compatibility and phonetic/provider-contract jobs all passed.
The 13 additional fallback cases cover scope/history, current authorization, relay failure
retry, bounded-batch fairness and send-vs-display semantics using intercepted HTTP only.

The guarded VPS rollout builds that pinned API source over the verified local ed0db86 base,
checks unchanged dependencies/schema, imports and hashes the actual new module, then
preflights the actual isolated PostgreSQL query with relay sending disabled. It switches
only isolated companion services and :8443, retains the previous API for rollback, and
restores the previous companion worker on failure. Actual rollout output is still required.
No FCM send/display, Android signing, final consolidated installer or physical PASS is inferred.
