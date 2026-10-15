# Completion work checkpoint — 15 October 2026

WIP engineering recovery, not an installer or physical-acceptance candidate.
Parent product branch checkpoint: 952563ea42fda0b134367f379850c23d390eb934.
The previous uncommitted local batch disappeared after interruption; this source checkpoint
preserves recovered work in GitHub before continuing.

Recovered specialist plans use existing WorkTask/JobRun records and existing operating-team
handlers, permissions, provider quality/spend controls. No automatic specialist activation,
provider enablement, outbound sends, migrations, deployment or production changes.
A database evidence review is explicitly distinct from provider-authored analysis.
Owner/session authorization is checked before work and before each new AI pass.
A running provider request may finish after cancellation; no instant remote-abort claim.

Syntax checked. Fresh route/worker regression tests are included and must pass after recovery.
Earlier four integration tests passed in the lost local batch; that is not a fresh test result
for this recovered adapter. Dashboard/voice adapters, reminders, session lease expiry,
contextual avatar behavior and broader GUI integration remain unfinished.

No physical retest requested. Do not publish another installer until the consolidated
implementation and regression gates are complete. Preserve original pairing/signing,
main, Astra, CINEON and the existing isolated staging boundary.

## Recovered implementation continuation
- Specialist plans now have dashboard preview/confirm/results and voice proposals with explicit confirmation.
- Persistent reminders reuse scheduled jobs and the current notification fanout; edit/cancel/acknowledge and owner-marked task completion are separate. Firing or acknowledging a reminder does not mark the actual task done.
- Backend worker session renewals expire after 45 seconds if contact is lost. Stop-before-start, late responses, identity binding and pre-phase authorization are guarded. Failed remote Stop is visibly unconfirmed.
- New API adapter is registered alongside existing routers, preserving the original voice-router contract.
- Fresh local validation: 5 plan/reminder integration tests passed; 17 plan/provider/voice regressions passed before the additional reminder adapter. Work client race tests and work-console tests passed. Final consolidated regression and voice-intent checks are still required.
- No candidate installer/version bump or physical acceptance is claimed by this checkpoint. Broader GUI, contextual avatar/busy behavior, Android UI and isolated staging readiness remain active development tasks.

## Connection-loss recovery and Android continuation
GitHub head 55a2113 and the local source files were recovered after the owner laptop interruption.
A later repair discards definitively expired/revoked work sessions without replaying old plans.
Only a new explicit owner request can create a fresh session. Network errors remain unconfirmed.

Implemented in source after the initial recovery:
- Bounded response-tone face/gesture cues, a temporary busy/proactive-speech pause, and persisted quiet settings.
- Scoped inspection/focus/read support for Explorer, Office and Chrome/Edge; these are NOT general web navigation/click/fill automation.
- Android reminder create/edit/cancel/acknowledge/owner-complete with explicit confirmation; exact due time/zone shown, retry request identity retained.
- Android reads actual same-owner plans/results and can request remaining-work cancellation. It does not claim queued work or reminder delivery is task completion.
- Phone identity changes discard pending UI state. Existing pairing/signing settings are unchanged.
- Automated CI now also checks the isolated completion branch, without publishing or deploying it.

Fresh local checks: Windows runtime 21 passed, one Windows-specific parser check skipped on Linux;
renderer 41 passed; TypeScript noEmit passed. Plan/reminder/GUI backend integration 13 passed,
including Android reading a Windows-created owner reminder and confirming only the owner's task.
Android compilation and full combined CI are separate pending gates, not implied by these results.

Remaining: fully governed browser actions, Android voice-to-work orchestration where required,
consolidated release and isolated staging readiness verification, and physical acceptance.
No new user purchase or repeated partial-device test has been requested.


### Worker isolation requirement
Companion plan children and scheduled reminders now use `executive-companion-v1`, not the existing default queue.
`apps/worker/companion.py` is an opt-in worker using the existing atomic job claim, retry, owner/lease checks and notification models.
It promotes only this queue, and never materializes unrelated schedules or runs Astra attachment cleanup.
Generic job/schedule creation cannot use the reserved queue. A legacy default worker cannot execute these new jobs.
The worker requires `COMPANION_WORKER_ENABLED=1`; nothing in this source change starts or deploys it.
Isolated staging must use an authorized isolated database/Redis configuration plus this matching worker.
Do not point a candidate worker at the shared production/staging database or silently enable existing agents/providers.

Android build `38776481122` completed successfully (debug compile/unit tests only).
At commit 3f04a30, combined run `38776846060` passed real Windows Electron/VRM smoke, speech tools and relay compatibility;
full API regression and Android unsigned release were still running at this checkpoint. Those results do not cover later worker changes.

The worker implementation ships inside the existing candidate API image as `app.companion_worker`;
`apps/worker/companion.py` is only the repository entry-point wrapper. No Docker build-context change is required.
Latest full local selected API regression: 28 passed, including provider/voice contracts and companion-only worker delivery.
