# Windows 0.5.13 physical recording review — 15 October 2026

**Product acceptance: NOT ACCEPTED.** Reference baseline remains the locked master spec and REFERENCE_LOCK_20261009.md. No architecture reset, main merge, production deployment, Android signing or pairing reset is authorized by this review.

## Evidence and method

- Owner recording: `WhatsApp Video 2026-10-14 at 11.48.06 PM.mp4`, 417.82 seconds, 848×478, H.264 video and stereo AAC audio. This is the resolution of the supplied copy; it does not imply the owner's original recording was not HD.
- Inspected timestamped visual samples across the whole recording at ten-second intervals, plus full-size frames for the work error and desktop character. Camera rotation is not an avatar rotation bug.
- Recovered all nineteen original reference MP4s from the owner's existing files, and re-inspected four timestamped visual samples per reference (10%, 35%, 60%, 85%). Filenames match the nineteen-item inventory in REFERENCE_REVIEW_20261010.md. No re-upload is required. Sampling is not a claim of watching every frame or independently proving the demonstrations' advertised capabilities.
- Audio reviewed through a local multilingual Whisper small/int8 transcript, detected Urdu, covering the full recording. Transcription is approximate, particularly names and isolated English words. No claim is made of human listening or independent subjective voice-quality approval. An initial VAD dependency/telemetry attempt was blocked by automatic review; successful transcription used the downloaded model with telemetry disabled, no VAD and network calls blocked. Raw recording/transcript is not included in repository artifacts.
- Read the master specification, reference lock, earlier review and current feature source at `3a316e301cc09c113183340d37397738fecd0578` before repair.

## Owner observations and comparison

| Recording time (approx.) | Expected / owner feedback | Actual evidence and consequence |
|---|---|---|
| 00:00–00:52 | Keep the stronger blue header; improve the white boxy dashboard, coordinated card colours and useful explanations. | Dashboard opens and the core sections are present. Lower cards look largely white/repetitive. Owner asks what Natural voice / Specialist agents mean and how to use them. Visual polish is not accepted. |
| 00:52–01:20 | Agent name/wake name, owner name and language must be understandable and persistent. | Owner edits identity fields. This recording alone does not establish persistence after restart or successful cloud round-trip. |
| 01:20–02:35 | Distinguishable male/female/robot choices and meaningful character preview. | Cards use generic CSS icons; their shapes do not show the actual rigged assets. Source had preview-loader code but no `dashboard-agent-canvas` in the dashboard markup. |
| 02:35–03:35 | Explain voice options, role/personality, proactive settings and Company Brain. | Settings exist, but owner explicitly asks for use instructions and a more professional presentation. Presence of a switch does not prove its complete operational behavior. |
| 03:35–04:25 | Main executive agent with an office-style Agent Town, specialists walking/available when idle and visibly working on genuine assigned tasks. | Blank town; full-size frame shows `companion:verified-workforce` / `Voice request failed`. Jobs could not be verified. Existing initials-in-cards view was not the requested office scene. Decorative working characters must not conceal this backend failure. |
| 04:25–04:45 | Explain devices, permissions and controls. | Owner asks how permissions should be used. No approved end-to-end GUI effect is demonstrated. |
| 04:45–05:40 | Natural greeting and speech; complete visible head; convincing human presence. | Textured male character loads rather than the prior bald mannequin. Owner reports greeting is better but still slow/robotic and asks to improve the existing Google voice. This is owner quality feedback, not an independently measured provider comparison. |
| 05:40–06:25 | Natural hand/head/body reactions appropriate to conversation; no repetitive dance. | Character holds very similar arm/standing pose across the sampled sequence. Owner reports head framing and black/white clothing flicker. Phone/monitor moiré or compression may also contribute; source material changes do not prove the physical flicker resolved. |
| 06:25–06:58 | Saved wake name followed by an actual command and response/action. | Owner reports a named command is not heard/executed; only initial greeting works. **Wake-command physical acceptance FAIL.** A source wake-name test or working greeting is not acceptance of the microphone loop. |

## Existing implementation versus remaining product work

| Area | Established implementation / evidence | Still required |
|---|---|---|
| Dashboard and activation | Dashboard sections; separate desktop window; explicit Make Live observed. | Owner approval of colours, clarity, real preview, size/position persistence and click-through after this repair. |
| Character runtime | Bundled CC0 textured male/female rigged models, robot options, expression and motion infrastructure. | Framing, natural gestures, clothing stability, emotion-appropriate movement and visual quality on the actual PC. Anime/VRoid presets are not a claim of photorealistic humans. |
| Voice | Streaming ASR/TTS source, HMAC Cloud Run candidate, successful technical live TTS/STT round-trip, candidate API readiness. | Connect installed Windows app to the isolated candidate; real microphone/wake recognition, response latency, natural Urdu delivery, barge-in, playback/lip synchrony and Stop. Recording still shows a failed command. |
| Company Brain / briefing | Existing tenant-scoped services and controls retained. | Real owner-permitted memory retrieval, durable identity/profile round-trip, useful briefing and quiet-hours physical tests. |
| Agent Town / orchestration | Database roster/jobs endpoint; internal snapshot/evidence-review jobs. | Resolve installed-client endpoint/access failure, render the real roster, verify assignment → execution → receipt. Existing read-only jobs do not equal unrestricted specialist automation. |
| Governed GUI | Approval/lease/receipt implementation for Notepad, Calculator and Paint. | Actual approved Windows effects, revocation/Stop and partial-effect evidence. Broader browser/messaging/multi-app automation remains outside that implemented scope. |
| Android / notifications | Existing pairing, signer and FCM path preserved; automated build/tests previously passed. | Same-signer update where required, actual paired-phone remote action/notification flow against the accepted backend. No uninstall or new signing identity. |

No completion percentage is defensible from these records. Engineering gates and product/physical acceptance must remain separate. No compulsory new voice subscription or avatar purchase has been established; reuse the existing Google service and assets first.

## Targeted Windows 0.5.14 source repair

1. **Preserve pairing while selecting the candidate:** Devices → Backend connection offers only the existing staging server or the same staging hostname on port 8443. An unauthenticated, redirect-refusing readiness/identity check precedes a device-authenticated profile check. Save only the endpoint after verification; retain device IDs, tenant ID, device key and encrypted secret. Companion must be offline. No automatic migration or arbitrary credential destination.
2. **Explain connection failure:** Agent Town displays a recovery instruction instead of an unexplained empty room. A realtime-online indicator is not proof the voice/workforce endpoint is usable. The old default address remains port 443; source and recording make an endpoint mismatch plausible, but the owner's stored identity endpoint was not read and causation is not claimed proven.
3. **Office visualization:** Render desk/monitor/body figures from actual agent records; idle/available states may stroll. Working animation requires an active agent with a matching owned running/executing job. Unknown status, unavailable backend or missing job evidence never becomes fabricated work. Owner-facing companion heading is distinct from registered specialist records. Actual office aesthetics and dispatch still require acceptance.
4. **Dashboard clarity:** Coordinated blue/lilac/teal surfaces and concise Roman Urdu usage hints; preserve existing sections and features. Restore actual selected-character canvas with serialized model loading; remove misleading generic face icons. Dashboard preview never activates desktop presence.
5. **Character framing:** Fit camera distance to width/height/depth and aspect with margin, rather than allowing larger scale to crop the head/feet. Keep the scale preference and existing placement. Actual Windows smoke checks every model at 20/45/100/180%.
6. **Materials and movement:** Preserve authored VRM material face culling rather than forcing every material/outline double-sided; use a more relaxed arm pose and small idle/listening arm/head changes. These are targeted candidates for the reported issues, not proof of natural performance or a guaranteed flicker fix.

7. **Microphone startup:** Explicitly resume the capture AudioContext before arming VAD; serialize startup; discard/stop late permission results after Stop, mute or Take Offline. Existing code resumed playback/test contexts but not capture. Tests evaluate the actual startup function for resume order, Stop during permission and repeated status updates. This addresses a source-level failure path, not proof of the recording's sole root cause.

8. **Saved Chirp voice pace:** The existing relay omits server speaking_rate for Chirp3. Apply the saved bounded pace once during desktop and dashboard test playback with pitch preserved. Non-Chirp custom voices keep their server-side pace and are not sped twice. Phonetic cues follow audio.currentTime, so the audio timeline remains their clock. This does not by itself establish a natural human-quality voice.

Source files: `runtime/connection-target.ts`, `main.ts`, `preload.ts`, `global.d.ts`, `renderer/dashboard.js`, `index.html`, `styles.css`, `office-state.mjs`, `avatar-framing.mjs`, `avatar-runtime.js`, `avatar.js`. Regression tests cover endpoint preservation/destination rejection, office truth and frustum geometry; actual Windows smoke adds real preview and full-model visibility checks. The previous commit preserves the complete rollback source. No VPS/cloud/production change is made by this source batch.

## Local validation

TypeScript typecheck passed; 15 TypeScript runtime tests passed, one Windows-only UIA parser test skipped locally; 25 renderer/session/microphone/office tests passed. Actual Windows Electron, installer packaging and combined engineering checks must be recorded from the final commit workflow runs. These local results are not physical acceptance.

## Acceptance sequence

After CI/package validation, install the single consolidated update without uninstalling. Take Offline; verify/select the candidate in Devices (retains pairing). Verify actual voice connection and profile saving; run a short named-command recording with diagnostic state, reply, lip motion and immediate interruption/Stop. Then verify one approved GUI workflow, actual roster/assigned job receipt and paired Android flow. Do not repeat terminal provisioning or purchase instructions. Any unresolved physical item remains FAIL/NOT_TESTED, not PASS.
