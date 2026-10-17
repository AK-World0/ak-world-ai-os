# Android streaming source checkpoint — 2026-10-17

## Verified preceding VPS result
The owner terminal confirms source d035dcf is active for the isolated API/companion worker,
including the actual scoped PostgreSQL query, existing FCM relay transport, worker heartbeat
and TLS :8443 route. Copied notification history is fenced. Original services/shared proxy,
pairing and signer remain unchanged. No actual push display or physical acceptance is claimed.

## New source batch, awaiting CI and deployment
- Paired Android may use the existing ASR WebSocket only with an explicit allowed
  device.microphone.use grant and current owner/workspace membership.
  Existing Windows checks remain and authorization is rechecked per frame.
- Native voice uses bounded PCM frames during capture, retains bounded pre-roll and sends
  only completed provider transcripts to wake gating and work orchestration.
- Native TTS uses the existing streaming endpoint, validated 24 kHz mono WAV/PCM and AudioTrack,
  with bounded playback credit. No new audio file is written by the streaming path.
- Foreground/identity/Stop cancellation closes capture, streams and playback; early provider
  close, revocation, malformed packets and queue/utterance overruns cannot claim success.
- Streaming turns request text-only backend responses to avoid duplicate batch synthesis.
  Legacy transport is used only when the backend advertises streaming disabled.
  Permission denial does not silently retry through legacy batch recognition.
- Android source version 0.4.3 / versionCode 8. Existing application ID and signer are unchanged.
  This is not a signed update yet. Final packaging workflow filenames must match this version
  when all remaining source work is complete; no packaging trigger is issued here.

CI must execute the 14 native streaming protocol tests as well as prior work/wake tests,
Android compile, full API and existing Windows/relay/phonetic checks before any release.
Real microphone, speaker, echo, multilingual latency, audio focus and device receipts remain
physical acceptance gates. This transport streams successive ASR/TTS turns; simultaneous
full-duplex echo cancellation/barge-in is not claimed by source tests.
Broader planning/execution and milestone gaps from the reference audit remain tracked.
Main/product branch, Astra, CINEON, protected signer and production systems are untouched.

Initial source b222f18 Android quality run 39022841974 passed actual 13 streaming, 12 work and 3 wake tests. The next batch adds Unicode-safe long-response chunking and propagates permission revocation during capture; fresh exact-source gates are required. No owner installation/retest requested.
