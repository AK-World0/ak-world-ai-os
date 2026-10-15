# Existing Google speech relay integration — 2026-10-13

## Recovered deployment
Project `ak-world-executive-companion` (815360133258), speech service `ak-world-speech-relay`, region `asia-south1`. Owner supplied original source archive from Cloud Run Source. Existing VPS API has SPEECH_RELAY_URL and uses the existing FCM HMAC-file configuration to authenticate speech requests. Google credentials remain on Cloud Run; no service-account JSON private key belongs on the VPS.

The original three-file Flask source implements /health, /stt and /tts, with no streaming routes. Original main.py is preserved byte-for-byte (SHA256 0cffafc4f92c66a917e949465a5a00615354db28ce4dee6ddfd2d4673ae91f19).

## Targeted extension
`infra/companion-speech-relay` retains Flask HTTP routes under an ASGI wrapper and adds /stream/stt, /stream/tts and /stream/capabilities. Provider algorithms retain bounded PCM input, asynchronous Google SDK streams and playback credits. Streaming authentication signs timestamp, unique nonce, route and canonical payload using the existing secret. Thirty-second freshness, bounded replay rejection, five-second handshake, no browser Origin, 32 sessions per instance and one ASGI worker bound request handling. Raw audio/user text are not persisted or put in logs. Existing secret reference, service account, project and service URL must be preserved at deployment; FCM relay is a separate service and must not change.

The API defaults to the existing relay when SPEECH_RELAY_URL is configured, forwarding authorized microphone frames/credits only after checking paired-device authorization. Stop/disconnection closes the upstream socket. Device credentials are never sent to Cloud Run. Rhubarb analysis remains on the API/VPS, not the speech relay. SPEECH_STREAMING_TRANSPORT=google_adc is available for explicitly provisioned direct-identity deployments. SPEECH_STREAMING_ENABLED remains disabled until staging is configured and the relay revision verified.

## Verification and deployment boundary
Local tests cover actual WebSocket forwarding before finish, credit flow, revocation before frame send, socket cleanup, HMAC route binding/replay/freshness, original HTTP health/auth behavior and sanitized errors. A dedicated combined-CI job builds the isolated relay image and tests ASGI behavior without a live provider call. Full API regression and existing Windows/Android gates are retained.

No live service deployment has been performed by source preparation. Before deployment recover current revision name, image digest, runtime service account, source location, traffic mapping and Cloud Run concurrency/timeout metadata without secret values. Prepare an immutable replacement revision with zero main traffic, retaining current revision for rollback. Only after authenticated probes of that candidate should traffic be moved under the owner's staging authorization. Do not reset pairing, alter Android signing, merge main, run production migrations, or modify Astra/CINEON/FCM. Staging API rollout must use targeted backups and preserve the current 35884aa deployment until candidate checks pass.

The readiness script recognizes relay transport and tests a silence-only authenticated recognition stream; it explicitly reports live streaming TTS and physical speech content as NOT_TESTED. It is not final acceptance evidence. Actual Windows/Android microphone, Urdu voice, phonetic lip quality, approved GUI effects and Emergency Stop remain open.
