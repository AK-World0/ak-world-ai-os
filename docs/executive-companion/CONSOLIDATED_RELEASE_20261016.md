# Consolidated candidate — 2026-10-16

Source engineering gates at 55258ec15d0ced9af74d3ac0d31e8683d505ef93 completed successfully (run 38789088066), including full API, Windows Electron, Android, relay and phonetic checks.

This batch versions Windows 0.5.16 and Android 0.4.2 (versionCode 7), retaining application IDs, pairing storage and the existing signer. A dedicated workflow waits for successful engineering gates on the exact new commit before producing a private draft candidate: Windows installer, unsigned Android release, checksums and full staging source.

## Deployment state

NOT DEPLOYED. The previously installed isolated staging API at commit 3a316e3 is not equivalent to this source. No VPS terminal/SSH connection is available in the current execution session, and the existing Android release key remains only on the protected owner VPS. No new identity or key is created.

Deployment requires the existing authorized VPS session, an isolated database/Redis and matching API plus opt-in companion worker on executive-companion-v1. Do not reuse shared live database or let the legacy worker consume companion jobs. Preserve existing device identity compatibility; do not reset pairing or copy production credentials to CI. Snapshot isolated database/config and preserve existing candidate containers for rollback before migrations or port 8443 replacement. Never alter the shared Caddy proxy, main checkout, Astra or CINEON.

Validate migrations, readiness, authenticated existing-pairing request, real specialist availability, job dispatch/result, reminder delivery, voice streaming and Stop/lease cancellation before accepting staging. Disabled specialists must remain visibly unavailable rather than being activated implicitly.

## Android handoff

The unsigned APK is not an installable owner update. The protected existing signer script verifies the known certificate a20128ef4d08c6ae79ca25e13eb1c332022e5a133f7f5988c98b990ed4dd84ed and requires a versionCode greater than the existing installed release. If the installed code is already >=7, refuse this candidate and increment/retest; never downgrade. Do not move private key/passwords into chat or GitHub. Sign only through the existing protected VPS identity, then verify package, certificate and version. No uninstall or re-pair.

## Acceptance

Draft packaging is not deployment or physical acceptance. Windows Authenticode signing is not configured. Android device microphone/background/network, Windows audio/avatar/GUI, notifications, remote actions and confirmed job outcomes remain a single consolidated real-device acceptance gate.
