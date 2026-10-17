# Isolated runtime activation checkpoint — 2026-10-17

## Verified VPS inputs
The owner reported successful isolated PostgreSQL migration and scoped read-only copy:
75 tables / 5,528 rows, pairing/grants preserved, pending effects quarantined.
The owner subsequently reported successful Company Brain copy:
1 document / 986 bytes, all checksums verified, no source database/storage writes.
These are terminal-reported VPS results; they do not constitute physical acceptance.

## Next executable boundary
`scripts/companion_activate_runtime.py` with `companion_runtime_policy.py`:
- Requires the recorded database container, private guard token, source image, and storage volume.
- Creates a nonsuperuser application role in the isolated PostgreSQL only.
- Starts new password-protected Redis and new ClamAV using independent volumes.
  ClamAV signatures are copied from the original definitions volume mounted read-only.
  Normal image startup retains signature updating; malware checking remains fail-closed.
- Starts the tested API source ed0db86 and matching opt-in companion worker.
  Neither joins the original backend network; the worker consumes only executive-companion-v1.
- Verifies all API dependencies, signed speech infrastructure readiness, and new worker heartbeat.
- Validates the existing isolated HTTPS configuration offline with its existing Caddy binary/certificates.
- Switches only the existing :8443 proxy upstream, preserving the bind-mounted file inode.
  Uses a TLS-verified request and nonce in the new API access log as routing proof.
- Restores the old isolated route on failure; shared proxy is never reloaded or restarted.

The driver refuses to overwrite existing resources or preparation folders. Failed attempts retain
private evidence and state for a targeted recovery script. Do not rerun blindly.

## Acceptance boundaries
This activation script is not yet a VPS success until its actual terminal output is reviewed.
FCM fallback is deliberately disabled in the isolated environment pending its device gate.
No specialist/provider is automatically enabled or unpaused and no budgets are relaxed.
Commercial/social/payment external actions remain disabled in the isolated copy.
This worker does not materialize default schedules or process global notifications.
Speech readiness sends silence only; it is not an audible TTS/lip-sync/real microphone acceptance.
Existing signing identity is not changed. A consolidated signed installer is not released here.
Windows + paired Android physical acceptance remains NOT_TESTED.
Remaining source/acceptance gaps must be reconciled with the locked reference requirements;
this document does not declare the entire product finished.
