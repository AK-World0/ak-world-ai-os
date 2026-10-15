# AK World Executive Companion — Reference Lock & Continuation Handoff
**Locked:** 2026-10-09 | **Owner language:** Roman Urdu | **Status:** PRODUCT NOT YET ACCEPTED
**Source of truth:** original `AK_WORLD_EXECUTIVE_COMPANION_MASTER_SPEC_20260925.md` plus the original 19 and two additional user video references (21 total). This document ADDS the video benchmarks; it does not overwrite previously locked requirements.

## Non-negotiable continuity
- Any new ChatGPT session must read THIS document, the original locked master spec, and exact latest commit/CI status first. NEVER ask the owner to explain the 19 videos again. Never rebuild the architecture from zero just because the chat changed.
- The user has explicitly rejected the earlier unprofessional dashboard, white mannequin/T-pose avatar, robotic/broken voice, unverified claimed actions and endless owner-side retests.
- Dashboard FIRST upon installation/opening; floating/desktop companion is a separate window that appears only after explicit owner selection/configuration and `Make Live`. An app opening must not be taken as new approval. Remember user-configured name, presentation, voice/language, personality, permissions and desktop placement.
- Preserve AK World AI Business OS, Company Brain, Astra AI, CINEON, tenant-scoped databases, secure device pairing, Android signing key, notifications/FCM path and working releases. Before ANY mutation: read-only diff, targeted backup, isolated branch, automated tests, rollback plan. No blind migrations, destructive cleanup, reset pairing or main merge.
- Do not declare PASS for build/test presence or videos' marketing claims. Human-quality Windows/Android physical acceptance remains separate and mandatory.

## 19 video reference evidence (VISUAL interpretation, not verified spoken audio)
1. Stonic core/HUD with Memory, Skills, Character, Settings, owner personalization.
2. Stonic THINKING/START states, Agent Town pixel art, Windows shutdown scene; no verified unrestricted control.
3. Phone + PC, 3D wireframe figure, File Explorer and messaging app; phone-to-PC action benchmark, exact execution unknown.
4. Distant hands-free voice, `Desktop/Main Folder` initially empty and later `Hobbies`; before/after is not independently verified autonomous file creation.
5. Stonic Voice/Agent/Notes tabs, natural-feeling personal banter, Memory/Skills/Voices/Setting, states and Agent Town.
6. Ambient desk room demonstration; later distinct JARVIS course promo. Presence detection not established.
7. Specialist Agent Town Alice/Bob/Carol with seats, tasks/queues; three `agent_town_assign_task` operations visibly FAILED. MUST display true success/failure.
8. Command ChatGPT to create two images, Windows app opened/prompt entered; final delivery of two images not demonstrated.
9. GUI/shell task steps 13/50→14/50, move mouse to pause and Ctrl+Alt+Esc stop; not proof all 50 completed.
10. Sleeping owner / ambient desktop presentation and promotional course; unattended real work not verified.
11. NOTES/TASKS list, 0/3 complete, categories/priority, TikTok/YouTube/apartment reminders. LIST alone not scheduling.
12. Futuristic particle core, SYSTEM ACTIVE, TERMINATE, Memory/Skills/Soul/Setting, named agents + Gesture/Visual Hub.
13. MJ personal assistant screen alongside cooking owner; owner familiarity/personality cue but exact memory unseen.
14. Cinematic Stonic glowing thinking core, chats/logs/notes/tasks, promotional futuristic UI; not independent execution proof.
15. Remote smartphone near car and PC Stonic/WhatsApp desktop opening; final delivery/causation not confirmed.
16. JARVIS GitHub/setup/tutorial creator, Claude Code, ElevenLabs webpage and Notion/Mail examples; shows tool OPTION not proof of Stonic's actual voice provider.
17. 'Eleven' emotional AI persona cinematics; no proven working, physically emotional or lipsynced avatar.
18. Zara anime female and male scripted conversation, changing facial poses/hands/subtitles; believable expressive animation target, not verified realtime generation.
19. Laptop animated anime female with eye/face/hand poses speaking to man; reactive customizable character direction; not evidence of Windows tool automation.
**All MP4s were visually examined by frames; AAC tracks exist for videos #16–19 but exact dialogue/accent/voice provider was NOT reliably transcribed.** Video author/provider claims should not be treated as verification.

## Agreed product
A personal, owner-controlled, humanlike executive companion for Windows + Android integrated with Business OS and real specialist sub-agents. Professional premium dashboard separate from desktop companion. Selectable male, female, robot/humanoid, compact styles. Licensed rigged assets with full-body movement, natural idling, head, hands, eyes, blink, gestures, lipsync and emotional-style EXPRESSIONS; never claim literal human feelings or use static PNG/T-pose as active avatar. Roman Urdu, Urdu and English speech, custom wake name, barge-in, no self-triggering. Durable owner preference/Company Brain memory. Real file/browser/app/computer operations through permissioned broker, actions and results audited. Remote Android→Windows authorized actions and push. Main agent decomposes a request, assigns specialists, monitors status, reviews evidence, reports with accurate failure/success; Agent Town statuses must be BACKEND-BOUND, no made-up busy agents. Pause/kill/permissions/privacy, approval before sensitive operations.

## Verified technical baseline at lock (GitHub CONNECTED and READ)
Repo: `AK-World0/ak-world-ai-os` (private)
Base feature: `feature/executive-companion-master-agent-20260925`
Head: `35884aa2830d8331a30e2572a9fbd0528e202a25`
Windows: v0.5.10, Electron + Three.js + @pixiv/three-vrm; `src/renderer/avatar-runtime.js` has rigged GLB/VRM motion/blink/basic amplitude lipsync.
Male/Female: `avatar-catalog.js` says licensed textured human GLB/VRM still absent, with AK Nova temporary robot visual. Animated 3D framework exists; REAL human visual acceptance pending.
Voice: `device_voice.py` Google Chirp 3 TTS + relay STT and AI workspace text reply. `avatar.js` MediaRecorder segments and audio playback. Realtime natural full-duplex pipeline and nuanced lipsync not yet proven. External voice vendor MUST NOT be declared purchased or final without actual access/license/owner approval.
Windows permissions: `runtime/actions.ts` allowlisted app launch/clipboard/file actions; complex multi-app GUI automation not complete/proven.
Business OS backend: `jobs.py` / `job_runtime.py` / `agents.py` / `device_commands.py` / `operating_agent_provider_execution.py` have guarded job, agent and action foundations. Some internal modes are expressly read-only/outbound disabled; never report those as completed actions.
Windows dashboard `Agents & Work` was static agent descriptions rather than real job-linked Agent Town as of base commit.
Current VPS: `srv1909543`, 8 GB RAM/100 GB advertised storage, Ubuntu 24.04 LTS, 96 GiB root usable. 2026-10-09 disk after authorized V15-V19 extracted artifact cleanup: 52 GB used / 44 GB free; archives preserved. 11 services were up/mostly healthy incl Astra and CINEON. Do not resume storage pruning.
Original V21 Windows CI passed; REAL MIC, voice, physical character and end-user workflow acceptance still pending. V21 is not merged to main.
Existing on-VPS feature checkout points to `/opt/ak-world-ai-os/current`→`releases/sprint-14`; `git` under user `akadmin` to avoid root dubious ownership.

## Implementation priority / acceptance
P0: No fake statuses, no uncontrolled main deploy. Dashboard-first/Make Live truth; fix early cloud-dependency blocking activation, verify physical desktop click-through.
P1: Upgrade actual premium visual assets with licensing; human/robot selectable and persistent; rig, face, hands, body, idle/walking and owner-controlled resizing/position, reliable overlay transparency.
P2: Natural responsive multilingual voice. Reuse existing working Cloud relay where justified, require reliable wake/turn-taking and barge-in, synthesis-to-animation sync, owner-selected voice ID; do not waste subscription budget on unvalidated premium service.
P3: Real agent orchestrator bound to Jobs API and Company Brain; permissions; scheduler; specialist task execution with real status/progress/errors/retries. Agent Town is LIVE DATA, not mere decorative names.
P4: Windows/Android remote end-to-end physical tests; no signing key reset, no pairing reset.
Quality gate: unit/integration/electron/smoke + real PC mic, live approved task and real phone remote result; fail visibly and do not call fully finished prematurely.

## Mandatory new-chat opening instruction
"Continue AK World Executive Companion at the latest exact feature branch and read docs/executive-companion/REFERENCE_LOCK_20261009.md plus master spec. The user supplied and discussed 19 reference videos, no re-explanation required. Check latest commit/CI/PR first. Continue approved isolated batch; do not ask for terminal audits or purchases by default; no destructive actions; report exact done/pending."

## Scope/owner preferences
Avoid repetitive one-by-one small audits and owner retests. Work in coherent engineering batches and only deliver a consolidated owner acceptance candidate after internal testing. Communicate plainly in Roman Urdu, report failures. Customer expectation is stronger than demo videos but quality needs evidence, licensing and hardware fit; never guarantee zero bugs or fake a finished installer.


## Addendum — 21-reference set, 2026-10-15
References 20 and 21 are now included. Read `REFERENCE_REVIEW_21_20261015.md` for media hashes, timestamped observations, review limitations and the consolidated gap matrix. Original semantic references 1–19 above stay unchanged.
- #20: `Autonomous mode on 💀#viral #reels #aiassistant #eraaiagent #fyp.mp4` (79.36 s): real-time activity/transcription, team/automation/mobile controls, owner-requested project-check banter. “Already checked” is not execution evidence; autonomy stays permissioned and receipt-bound.
- #21: `DecfTS1o3Ig.mp4` (72.23 s): milestone/birthday familiarity, digital cake and dramatic uninstall/memory deletion. Require considerate contextual personality and owner-approved memory/reminders; do not copy coercive behavior or autonomous deletion.
All 21 media files are available for continuation. Do not request the original nineteen again. Earlier visual-only review limitations remain historical; newer local audio review has ASR uncertainty and must not be represented as a perfect spoken transcript.
