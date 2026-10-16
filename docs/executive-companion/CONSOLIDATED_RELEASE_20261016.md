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

## Verified release result

- Source: 9e894a05ca5dc7f539c202d88c95fd9a8fcca232.
- Exact-source combined engineering run 38856710285: SUCCESS. Full API: 681 passed, 3 warnings; migrations passed; Windows real Electron, Android, relay and phonetic gates passed.
- Consolidated packaging run 38856710179: prepare, Windows and Android all SUCCESS.
- Draft release ID 414600124: https://github.com/AK-World0/ak-world-ai-os/releases/tag/untagged-9ae6453bf61e29ec614a
- Windows installer: AK-World-Executive-Companion-0.5.16-x64.exe (173432033 bytes), SHA-256 020c4c747ab852a2d91d025d04f47a8e5aa00c1ceb0336c08a336dbab4ff9cf2.
- Android unsigned APK: AK-World-Companion-0.4.2-UNSIGNED-NOT-INSTALLABLE.apk (9821614 bytes), SHA-256 05f438ad363c21e3ea564ebccf40cf764f750ab6dc6a653a7cfa605a5cc73d5a. Actual 12 coordinator tests and 5 signer-refusal tests passed in packaging.
- Staging source archive SHA-256 9a3b58bb5ad66797a4d4ddae9e43382f6a263c51ef764a6305287dd0d7257962.
- All nine draft assets inspected with state=uploaded. Hash files are attached.
- Existing staging HTTPS /api/v1/health/live externally returned 200 with environment=staging. This does not identify the newer source as deployed.
- Hostinger cloud-browser guidance explicitly restricts sign-in. No active VPS browser tab existed initially; plugin discovery exposed Hostinger Mail only, not VPS access. Consequently deployment and protected-key signing were NOT performed. No new credentials/access workaround was created.
- PR #127/product branch not advanced; checkpoint branch holds this work. Main/live Astra/CINEON unchanged. Physical acceptance NOT TESTED.
