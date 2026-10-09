# Executive Companion — corrected engineering review, 9 Oct 2026

Status: NOT OWNER ACCEPTED. Isolated feature branch only.

## Recovered checkpoint and evidence

Read the master specification and all 19 reference requirements in REFERENCE_LOCK_20261009.md.
PR #127 remains draft; its base is the prior feature branch, not main.
Owner checkpoint: 7d125f5178f9c0e4c13da32775397ca686006caa.
Subsequent existing preview-trigger-only commit: 8cb85435adc335d121aed834dbc3e2e324563bc2.

The original Windows run 37970131071 and combined engineering run 37970130978 were GREEN
but their Electron log contained AK_RUNTIME_FATAL during the female VRM smoke.
They are NOT valid evidence that the female/male runtime passed.
The backend subset contained 22 successful PostgreSQL contract tests.
Android tests/debug compilation are separate from stable-key production signing.

## Targeted repairs

- Fatal smoke uses Electron app.exit(1), not process.exitCode followed by app.quit().
  Diagnostic run 37971314852 reproduced failure with actual exit code 1.
- Both local renderer CSPs now permit blob images and blob fetches used for embedded VRM textures.
  No remote origins, unsafe script execution, or broader computer permissions were added.
  Source VRMs are unchanged and still hash pinned: 25 images, 25 textures, 14 source materials each.
  Failed renderer diagnostics had a valid VRM rig, 20 bones and in-view model but zero loaded maps.
- CI requires the female, male and final smoke markers and rejects AK_RUNTIME_FATAL even if
  Electron ever returns zero again. Two smoke-contract regression tests cover false-green behavior.
- Emergency Stop revokes local command-execution tickets before tray stop waits on settings I/O.
  Realtime checks the ticket before acknowledgement and after execution lease.
  Resuming does not revive pre-stop queued commands; revoked leased commands report failure.
  Notifications/pairing transport remains available. Already completed OS side effects are not undone.
- Execution-lease listener is installed before the acknowledgement is sent.
- Two execution-gate regression tests cover revocation, resume and repeated setting synchronization.
- Preview trigger now launches Windows and combined gates on the same exact candidate commit.

## Automated candidate validation

See this commit's GitHub Actions runs. Do not infer success from workflow creation.
The preview workflow cannot package/distribute a candidate until its complete Electron smoke succeeds.
Corrected implementation source checkpoint before this packaging trigger:
611f66b1689f014a7b140e5f983db88d17dae19c.
Engineering CI is not physical product acceptance.

## Android and staging readiness

The Android remote UI and owner-scoped API contracts already exist, including explicit pending
receipts, history and queued-command cancellation. Backend tests cover permission checks,
idempotency, payload agreement, safe note filenames and unverified pending receipts.
The Android Gradle/workflow files build debug APKs; they do not integrate the existing private
production signing key. A debug APK must not replace the owner's installed production app.

Live staging was not verified: this session has no authenticated VPS/device connector, and the
available web lookup could not access staging health/API URLs. This is an access limitation,
not proof that staging is down. No deployment, migration or environment write occurred.
Before a real candidate test, the deployed API must contain the candidate device_voice routes,
existing worker/job and realtime services must be healthy, and the existing speech relay must
be available. Verify these in the authorized staging environment; preserve production and secrets.

## Remaining acceptance gates — all OPEN until evidence exists

| Area | Required evidence |
|---|---|
| Dashboard/activation | Real Windows dashboard first, explicit Make Live, immediate Take Offline/Stop |
| Human/robot presentation | Actual textured female/male/robot display, rig, idle/walk/gesture/face and owner quality acceptance |
| Placement | Real click-through, background apps usable, resizing and saved position |
| Speech | Physical mic, selected voice, Roman Urdu/Urdu/English, wake accuracy, ambient rejection, interruption |
| Lip sync | Current amplitude-driven animation is not phoneme-aligned speech |
| Duplex voice | Current segmented MediaRecorder turns are not a proven full-duplex realtime pipeline |
| Executive work | Real authorized job, specialist status/result evidence, Company Brain context and useful briefing |
| Android release | Existing signing key/certificate, compatible version, update without uninstall or pairing reset |
| Remote actions | Real phone to PC app/note action, pending and verified receipt, duplicate protection and Stop during lease/queue |
| Broader automation | Multi-app GUI work beyond current allowlisted apps/file actions is not complete |
| Staging | Authorized deployed-commit and API/worker/relay/realtime checks, separate from local PostgreSQL CI |
| Regression | Existing pairing, notifications/FCM and previous working functions on physical devices |

CC0 VRoid presets are anime-style, not photorealistic. No premium voice purchase or vendor
approval is implied. Do not merge or deploy based on this document or CI alone.

## Rollback and isolation

All changes are GitHub commits on feature/executive-companion-videos-rebuild-20261009.
Original file blobs and parent commits remain available as the targeted rollback baseline.
Revert only the repair commits on this feature branch if needed; do not move main, reset pairing,
replace Android keys, prune VPS archives, or change Astra/CINEON/production systems.

## Verified engineering baseline and Android update preparation

At 20dee8b5b88cb8a18872f7ef7878fe117cba56f0, Windows CI 37972466081,
combined engineering 37972466106, private preview packaging 37972466108 and Android CI
37972472556 succeeded. Full API/worker run 37972472368 succeeded: 641 tests passed;
Alembic single head b99a3854cc81 was validated against disposable CI PostgreSQL only.

Android candidate version is now 0.4.1 / versionCode 6. The combined gate additionally
compiles an unsigned RELEASE APK, distinct from the debug build and stable signed delivery.
The signing helper in apps/android-companion/scripts rejects wrong/multiple certificates,
debug packages, non-increasing versionCode and existing output files. It verifies both the
existing installed-release APK and signed result against the documented owner certificate
SHA256 a20128ef4d08c6ae79ca25e13eb1c332022e5a133f7f5988c98b990ed4dd84ed.
Passwords are passed by protected environment references, not command arguments. It neither
creates a key nor installs/uninstalls an app. Five refusal-path tests pass locally.

Actual stable signing and in-place device update remain OPEN: no protected keystore was
accessed and no signed Android update has been produced in this session. Version 6 must still
exceed the device's actual installed version; the helper verifies that before signing.
The newly expanded release gate must succeed on this new commit before release compilation
is reported verified. Full-duplex voice, phoneme sync, broader GUI work and all physical/staging
gates above remain OPEN. No production deployment or merge is authorized by engineering CI.
