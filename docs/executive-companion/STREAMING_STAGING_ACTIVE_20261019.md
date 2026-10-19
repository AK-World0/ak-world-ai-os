# Owner-confirmed isolated streaming deployment — 2026-10-19

Application source 58944e785ad688d934984e98e5d0c64ccc58d8af is ACTIVE.
API: ak-companion-api-58944e7 (loopback 18084).
Worker: ak-companion-worker-58944e7; scoped delivery cutoff preserved.
Existing isolated HTTPS :8443 routes to that API with nonce evidence.
Existing isolated proxy recovered after the confirmed host reboot; restart policy
unless-stopped now persists. Shared proxy untouched.
Image import/source, API readiness, signed existing speech relay stream, actual PostgreSQL
scoped query with no test push, companion worker heartbeat and protected-runtime checks PASS.
No migration, pairing reset, signing key change or secret disclosure.
Actual push display and physical Windows/Android acceptance NOT_TESTED.

Tools recovery source 2f32a3c532c8192a10383ce0936d6e6e04956cb2 has 33 passing safety tests.
Engineering application source has all combined gates successful in run 39023158229
after the failed summary job was rerun with billing access restored.
GitHub Actions owner-enabled monthly budget is $5; do not raise it automatically.
Keep artifact/runner usage bounded.

Consolidated delivery workflow corrects Android filename to 0.4.3/code 8, matching source.
Package is a private draft gated on exact-commit engineering checks. No physical acceptance
or final product completion is claimed. Android signing still requires the existing protected
VPS key and reference installed APK certificate/version verification; no new key is created.
Remaining implementation/acceptance gaps in the reference audit are not erased by packaging.
