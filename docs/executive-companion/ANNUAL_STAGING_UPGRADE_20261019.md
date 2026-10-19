# Bounded annual-reminder staging upgrade

Application source: df885a1c29b4f63193181c0792aca8b4b06cea56.
Required prior runtime: owner-verified 58944e785ad688d934984e98e5d0c64ccc58d8af,
with its persisted streaming-image-58944e7/rollout/runtime-ready.private.json.
This tooling has not been executed on the owner's VPS. It is not deployment proof.

The builder accepts exactly the three reviewed API service/route/test changes and rejects
schema/dependency or unrelated API changes. It reuses the pinned local 58944e7 image,
builds without network, validates UID/import/source hash and saves a private baseline.
The runtime uses new df885a1 API/worker names and loopback 18085, the existing isolated
PostgreSQL/Redis/Brain/ClamAV and existing signed speech and FCM relays. It preserves
all previous delivery scope/cutoff settings and verifies the PostgreSQL delivery query with
sending prohibited. No sample personal reminder or notification is created by the probes.

Only the old isolated companion worker is stopped, after new API health. The previous API
stays available for rollback. Only the isolated :8443 proxy is restarted after validated
configuration, TLS nonce routing proof and protected-original checks. Failure restores the
prior worker/route. Shared proxy, Astra, CINEON, source DB/storage, pairing and Android
signing files are not changed. No migrations or new purchases.

The optional expected_source parameter added to the shared continuity verifier preserves
the original d035dcf default; the annual adapter pins 58944e7 explicitly. Existing reboot,
DNS-empty/mount-order normalization and genuine-change refusals remain unchanged.

Run this only after the application engineering gate and runtime-tool CI have passed,
using the published exact script SHA-256 values. A future final Windows package must be
built from the annual application tree; the older 0.5.16/0.4.3 private draft predates it.
Broader general planning/execution and physical acceptance are still tracked in the
21-reference comparison; this upgrade does not claim they are complete.
