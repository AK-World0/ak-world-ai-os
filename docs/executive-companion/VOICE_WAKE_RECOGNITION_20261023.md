# Owner-observed wake recognition checkpoint

Owner video `WhatsApp Video 2026-10-23 at 3.13.38 AM.mp4` visibly shows Windows 0.5.23, process 4704. One-use preview returns saved wake name Astra, a Google transcript beginning with Urdu `ایسا`, and `Wake matched: NO`. The preview now captures and returns successfully; ordinary command acceptance remains unverified. No claim is made to have listened to the audio track.

0.5.24 retries the identical buffered audio once with Google en-US recognition only when the selected Astra name is absent, no conversation is active, non-English recognition starts with the observed `ایسا`/`aisa` substitution, and a 15-second retry cooldown permits it. It does not add that common word as a wake alias. Only a newly recognized transcript passing the existing wake gate replaces the first result. Stop, stale sessions, provider errors, ambiguous alternatives, custom names and unrelated room speech remain gated. Preview remains read-only and opt-in. Existing Urdu voice settings, pairing, backend and signing keys are unchanged.

Local tests cover retry selection, same-blob reuse, one-call alternate recognition, spending bounds, fail-closed alternatives, interruption and existing preview/startup lifecycle. Windows build/installer and owner hardware result must be verified separately. Physical command acceptance is NOT_TESTED for 0.5.24.
