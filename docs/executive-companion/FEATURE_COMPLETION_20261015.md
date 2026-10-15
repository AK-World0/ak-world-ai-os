# Reminders, quiet mode, expressions and specialist plans

Engineering implementation checkpoint. Not deployed and not physically accepted.
The older recovery notes describe intermediate states; this file states the current scope.

| Feature | Implemented behavior | Acceptance still excluded |
|---|---|---|
| Reminders | Wake-gated voice proposal with explicit confirmation; durable scheduled job/task; dashboard and Android create/edit/cancel/acknowledge/owner-complete; actual notification-delivery receipts; stable retry identity | Actual installed phone/PC notification timing and delivery on the updated isolated backend |
| Quiet mode | Persisted proactive-speech schedule, including overnight windows; temporary 1–240 minute pause by voice/dashboard; explicit resume; direct wake commands remain available | Installed microphone and real-language usability; this setting suppresses proactive speech, not visual OS notifications |
| Expressions | Bounded response-tone face/gesture cues; concern takes precedence over celebration; idle/Stop clears cues; audio-clock phonemes remain authoritative | Owner judgement of natural appearance, voice and mouth synchronization on the actual display |
| Specialist plans | Real enabled tenant specialists; read-only preview; explicit owner confirmation; persistent per-agent jobs; existing provider budget/quality/permission checks; actual per-step results; Stop/expiry enforcement and honest in-flight caveat | Matching isolated worker/backend configuration and real provider/device acceptance |

## Targeted repair
The voice plan/reminder block had been placed inside startup greeting instead of the actual
command handler. This could cause a greeting ReferenceError and leave spoken work requests
unhandled even while parser-only tests passed. It is now inside the command handler.
New tests execute the actual greeting and handler bodies, including proposal/confirm,
response-loss retry, Stop during preview, malformed receipts, and busy preference updates.

Ambiguous reminder times are rejected: conflicting AM/PM, negative/fractional duration,
multiple duration fragments, unclear morning/evening and invalid local clock times.
Quiet mode also recognizes supported hour durations and Urdu/Arabic/Hindi digits instead
of silently substituting a 30-minute default for an unrecognized duration.

## Evidence
- Unchanged backend at `0517a47c2f00ef5f98e3fd490d6b9903d401c520`: 670 tests passed; PostgreSQL migration/head check passed.
- That commit's combined engineering run: https://github.com/AK-World0/ak-world-ai-os/actions/runs/38777919218 — SUCCESS.
- Local updated renderer regression: 48 tests passed. Windows runtime: 21 passed, one Windows-only parser test skipped on Linux. TypeScript noEmit passed.
- Code commit `2078a9bffcd3c7745734af4f71f82d377e5ca906`: Windows job `116583255247` SUCCESS in run https://github.com/AK-World0/ak-world-ai-os/actions/runs/38781695836 .
- Actual Windows runner: 22 runtime tests and 48 renderer tests passed with zero failures. Greeting, spoken reminder retry and specialist confirmation integration tests are included.
- Real Electron checks: `AK_VOICE_WAKE_GATE_SMOKE=PASS`, `AK_PCM_WORKLET_CSP_SMOKE=PASS`, `AK_AVATAR_SMOKE=PASS`, `AK_RUNTIME_SMOKE=PASS`.
- The backend and Android source trees are unchanged from the previously successful full 670-test combined baseline. The new redundant full combined run was still running when this Windows result was recorded; no new whole-run success is inferred.

## Deployment boundary
No default/shared worker may execute the new jobs. Use the matching companion-only worker
and queue against an authorized isolated staging database/Redis configuration.
Do not silently activate paused specialists/providers. Database evidence is not provider analysis.
No main merge, production change, shared-proxy restart, pairing reset, Android signing change,
new purchase, installer publication or final physical PASS is authorized by this document.

Governed browser click/fill/navigation is now implemented in the separate controlled-session scope documented in `BROWSER_AUTOMATION_20261015.md`. Additional Android voice orchestration, final consolidated packaging and isolated staging/device acceptance remain separate project work.
