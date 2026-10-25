# Voice continuity repair — 25 October 2026

Status: ENGINEERING PATCH, NOT RELEASED, NOT PHYSICALLY ACCEPTED.
Base: 8ceefbfc5f29f7308082576b026ea5062281845d / Windows 0.5.24.

The owner reports continued no-response commands. The reviewed screenshot has the correct :8443 candidate connection. Earlier physical logs include capture, recognized phrase and wake rejection. The latest failed attempt has no correlated per-attempt trace, so no single exact root cause is declared.

## Repair in this batch

- Separate an explicitly live runtime's lifetime from desktop avatar visibility. Before the first desktop reveal, dashboard-first behavior creates no voice renderer. Once active, opening the dashboard hides the avatar but preserves its microphone, speech session and pending requests. Minimizing reveals the same renderer without restarting greeting.
- Offline, Emergency Stop and loss of pairing still cancel and destroy the runtime. Opening the dashboard while the renderer is loading does not invalidate that load; Stop during load still destroys it.
- Add allowlisted non-content diagnostics for recognition pending, session invalidation, intentional preview consumption and local app launch dispatch/acknowledgment/failure. Keep a bounded 128-event in-memory history. No raw speech, audio, secrets, provider error text or files are added to this history.
- Local process-launch acknowledgment is explicitly not app-window/task-completion evidence. Failed receipts cannot speak success.
- Explain continued active listening in the dashboard status after owner activation; mute and Offline remain owner controls.

## Local verification

39 available renderer regression tests pass, including microphone startup, wake matching, profile identity, preview, turn interruption, reminders/quiet mode/specialist plan confirmation and seven new command-path/presence cases. New command tests run the actual wake matcher and actual local command handler together; only provider/OS boundaries are fixtures. They do not launch Windows Calculator on Linux.

Actual main-process lifecycle functions are exercised through TypeScript stripping and a fake BrowserWindow with controlled load completion. This checks lifetime logic and race outcomes, not actual Electron microphone delivery or Windows focus behavior.

The full main TypeScript source strips successfully and renderer JavaScript parses. This is syntax validation, not full repository typecheck, packaged Electron smoke or full API regression.

## Remaining before installer

- Actual recorded-audio recognition needs a reproducible authorized fixture or access to a real Windows device. No new broad wake alias is enabled, and no assertion is made that this patch fixes Google's mistranscription.
- Phrase adaptation and voice quality need separate bounded validation against existing provider configuration; no provider purchase or extra credits are requested.
- End-to-end latency, real microphone input, local launch/window result, speech reply and Android push remain unaccepted.
- Expressions and premium character quality remain governed by the master spec and reference audit; no cosmetic change is used to imply reliable task execution.

No version bump, installer upload, paid CI run, main merge, VPS deployment, shared proxy restart, pairing reset or Android signing change belongs to this patch. Commit is deliberately marked [skip ci] to avoid charging another unvalidated Windows packaging run. Source rollback is the parent commit's corresponding files; no runtime has been changed.
