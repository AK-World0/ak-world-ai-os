# Reference re-review and conversation repair — 10 October 2026

Status: engineering work in progress; not physically accepted.

All nineteen original reference MP4s were recovered from the owner's Library, downloaded
and visually re-reviewed using four timestamped frames per video (8%, 32%, 58%, 85%).
These are sampled visual inspections, not a claim of hearing/transcribing every spoken line.
All nineteen have audio tracks. Master specification and REFERENCE_LOCK remain authoritative.
Previous conversation decisions were recovered through Personal Context; retrieval is excerpts,
not a claim that every historical chat message was available in full.

## Original media availability

| Filename | Duration (seconds) |
|---|---:|
| #StonicAi (3).mp4 | 42.11 |
| #inventorusman (1).mp4 | 76.04 |
| #inventorusman.mp4 | 63.40 |
| #stonicai (1).mp4 | 54.44 |
| #stonicai (2).mp4 | 100.16 |
| #stonicai.mp4 | 38.40 |
| AQNCTXifZlaAdxS-gVNubLflv7QLp-umdKYh5jiUSPL8V9qwaCjzys3Y4WFeDTDPJikUB9ufxYalGEqChPKJpII6FoP_lfwu.mp4 | 50.58 |
| AQNFPsq95Eq9YTD8JanMni7JSyls4AuB94fnSXDfsoRoScb-D6CY6PzlTK3YYgHbsXcBPhXwviERiP7GT_uGL-SB9D9kyVS6.mp4 | 70.40 |
| AQNu4NlrbF7qzix7TS7Qw_fuYb4EMVVL9a_B-5Q_N9u5cdPj7iW31BXZSGiXa6fVPlJ8Px0E16Mis2ZATZSPvAKqZGHMRKZo (1).mp4 | 64.57 |
| AQPPgCK5gopzNc4osH2WKCSGYR8cejGWlqi2K3q6821z7I7Um4oMLz_DPe9fOJY7zdt3kr_4axQy7EUg7Oal_bcwjzfYI8gq.mp4 | 68.73 |
| Check My highlights for similar Tool❤️_🩹....#chatgpt #viralreels #ai #explorepage.mp4 | 54.56 |
| Comment JARVIS  if you want the GitHub link and the full setup guide and Ill send it to youEv.mp4 | 71.12 |
| Computer in 2070.mp4 | 73.32 |
| Enroll Now on Inventorusman.com.mp4 | 66.13 |
| I made her with feelings ❤️❤️#foryou #explorepage #emotions.mp4 | 30.16 |
| Jarvis Ai in Real Life.mp4 | 51.20 |
| MJ knows everything about their boss..#foryou #explorepage #viralreelsvideo❤️ #instareels #nova.mp4 | 26.63 |
| This AI’s Emotional Intelligence Is insane.mp4 | 77.58 |
| Zara ruth gai❤️_🩹..Ai story,ai short film, anime..#anime #ai #virałpost #explore #reels (1).mp4 | 45.86 |

No re-upload or requirements re-explanation is needed. Visual benchmarks remain expressive
characters, owner familiarity, named specialists, honest work/step states, remote phone/PC,
notes/tasks, and immediate interruption/Stop. Promotions and staged conversations do not prove
execution or identify a verified purchased voice provider.

## Source bugs fixed in this candidate

- Renderer transcribing remained true until the complete AI reply and TTS playback returned.
  This disabled the existing barge-in check. Capture now releases immediately after STT;
  release is idempotent, so late earlier replies cannot release a newer capture accidentally.
- Accepted owner turns have generation ownership. A late superseded reply cannot play or
  restore stale UI state. Ambient transcripts do not cancel an accepted request.
- Main-process HTTP requests support cancellation. Reply/prefetch cancellation preserves the
  current STT request and other renderer; Stop/offline/window destruction abort all requests.
  Aborting client fetch is not a guarantee that a provider already processing has stopped billing.
- Startup briefing was an empty function, controls disabled and loaded toggles forced false.
  Controls now retain actual opted-in settings. One verified briefing per paired identity/local
  day is persisted, with quiet hours, microphone mute, Stop and owner-interruption guards.
  Roman Urdu/Urdu/English summaries derive from actual mirrored meetings/jobs/approvals.
- Important notifications may speak titles only when owner opted in and the companion is idle.
  P1/P2 only, quiet hours respected, notification IDs deduplicated; no private body speech.
- Custom provider voice name is retained rather than cleared on profile load/save.
- Selected movement setting now reaches the actual runtime.
- Ctrl+Alt+Esc Emergency Stop revokes execution/presence and pending voice requests.

Regression checks run locally: six renderer/session tests, two HTTP request-scope tests,
renderer syntax checks. GitHub CI and installer outcome must be recorded after completion.

## Remaining requirements and responsibility

These are not disguised as purchase/access blockers:
- Genuine streaming ASR/voice transport is not implemented by sentence-prefetch or concurrent
  capture. Existing Google relay currently exposes request/response STT/TTS. A streaming relay
  contract and deployment need implementation and authenticated existing-service access.
- Phoneme-aligned lip sync is not provided by audio amplitude/time-varying mouth shapes.
  A verified alignment source is still needed before claiming this feature complete.
- Broad multi-app GUI automation remains outside the implemented allowlisted broker.
  It needs scoped tools, explicit approvals, verified receipts and cancellation tests.
- Backend job cancellation cannot be inferred from local Stop. Existing workers may continue;
  this candidate does not change live jobs or production runtime.

Owner-only gates: authorized staging/service access, protected existing Android signer and
real Windows/Android microphone/pairing/remote acceptance. Existing identity/certificate must
be reused. No new signing key or uninstall is allowed. Source Android unsigned release is
verified on 486b73ef4baa6bc5903e0511f7bcce28e4a9bdf5. Full backend 641-test baseline and the
subsequent full Backend Quality run 37976869330 succeeded. This batch changes Windows only.

Purchase status: no compulsory avatar/voice purchase established by this work. Bundled CC0
models and existing Google path are retained. Photorealistic custom licensed assets remain an
optional owner quality choice; do not claim anime presets meet that quality target.

No main merge, deployment, migration, key access, pairing reset, Astra/CINEON or live change.
Parent commit 486b73ef4baa6bc5903e0511f7bcce28e4a9bdf5 preserves all affected original blobs
as targeted rollback baseline. Do not delete previous release/backup archives.
