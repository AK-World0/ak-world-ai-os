# Android voice work-plan orchestration

Source implementation, not an installed-device acceptance result.

- Existing foreground voice capture/transcription is wake-name gated. Supported project,
  sales, existing lead evidence, inbox/calendar and daily company review requests use the
  existing specialist plan preview API instead of a generic conversational claim.
- The actual enabled specialist names are previewed. Only an explicit bounded confirmation
  can submit the plan; a queue receipt is never described as successful completion.
- Confirmations expire after 60 seconds; response-loss retries keep the same request key.
- A paired owner-bound session renews every 15 seconds, with the existing 45-second worker
  lease. Expired/revoked sessions cannot resume old work automatically.
- Actual saved plan states are polled and displayed. The owner can ask “work status” to hear
  the verified result. Only IDs returned to this voice session are tracked, up to eight.
- Stop voice/work is available on screen and by an addressed command. The local epoch
  revokes before network I/O; failed remote Stop remains visibly unconfirmed. An in-flight
  provider call may finish, while no new phase is authorized after Stop/lease expiry.
- Background, disposal, changed paired identity or microphone revocation stop local work.
  Resume is explicit; previous proposals/jobs are not replayed. Voice turns also discard
  late replies after Stop. Microphone capture is serialized across lifecycle changes.
- Spoken proposals/results use the existing authenticated speech relay; no new provider,
  credential, Android permission, signing key or pairing reset is introduced.

Pure coordinator tests cover confirmation, unrelated yes/cancel, response-loss retry,
late preview/start after Stop, expired leases, unclear Stop status and supported languages.
The API integration test exercises an actual paired Android plan preview/dispatch/status/
Stop against isolated test database records. Android compile/tests and real paired phone
microphone/background/network acceptance remain distinct verification gates.

No deployment, production data changes, specialist/provider activation or installer/APK
publication was performed by this source change.

## Verified engineering evidence (2026-10-15)

Android source checkpoint: `0aab4fa30e30406e7472bce1c1c2669bb276be1b`.
- Android quality run 38787642925: successful; actual JUnit evidence reports
  12 coordinator tests, zero errors, failures or skips; debug build successful.
- Combined run 38787642895, Android job 116604057182: successful unit tests,
  debug APK and unsigned release APK compilation. This is not a signed update release.
- Five local API plan tests passed, including paired Android preview, duplicate-safe
  dispatch, actual status and Stop/worker cancellation.
- The same combined run found a Windows browser Stop cleanup race. A separate
  targeted fix and deterministic regression are committed in `55258ec15d0ced9af74d3ac0d31e8683d505ef93`;
  its fresh combined run is 38789088066. Do not describe the earlier combined run
  as successful.

Remaining release gates: isolated matching API/worker staging deployment, existing-signer
APK packaging, and real paired Android/Windows acceptance including microphone, background,
network loss, spoken confirmations, actual result evidence and Stop. No physical PASS is claimed.
