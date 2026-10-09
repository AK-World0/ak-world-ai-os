# AK World Executive Companion — Locked Master Product Specification
**Date:** 25 September 2026  
**Project:** AK World Operating System / AK World AI Business OS  
**Status:** Authoritative product baseline for continuation across chats unless the owner explicitly changes it.

## 1. Continuity Rule — Non-Negotiable
When a chat reaches its limit and work moves to a new chat:
- Do **not** invent a new architecture, UI flow, product concept, or implementation plan.
- First recover the latest project decisions, last technical checkpoint, prior failures, user corrections, current branch/build state, and pending acceptance gate.
- Resume from the exact latest state.
- Previously accepted behavior is not to be silently replaced by a new design.
- CI/build success alone is not product acceptance. Physical behavior must match this specification before final PASS/merge.

## 2. Product Identity
AK World Executive Companion is **not just an avatar**, **not just a chatbot**, and **not just a command runner**.

It is a Windows + Android executive companion that acts like a human-like personal assistant / CEO-side companion connected to:
- AK World AI Business OS
- AI CEO / orchestrator
- Company Brain / memory
- Device action broker
- Approvals and audit
- Notifications
- Future specialist/sub-agents
- Business reporting and task execution

The product should feel like a real executive companion with a polished control center, human presence, memory, proactive assistance, governed action-taking, and multi-agent orchestration.

## 3. First-Run / Install Experience
### Required flow
1. User installs and opens the app.
2. A **professional dashboard** opens first.
3. The desktop avatar/agent must **not automatically appear** just because the app was installed or opened.
4. Owner configures:
   - avatar / human presence
   - male/female
   - name / wake name
   - voice
   - language
   - role
   - personality
   - startup behavior
   - size
   - screen side/position
   - memory behavior
   - permissions
5. Owner explicitly selects **Make Live / Enable Companion**.
6. Only after that should the companion appear on the desktop.

The dashboard and the floating/on-desktop companion are separate surfaces.

## 4. Dashboard Standard
The dashboard must look like a professionally designed commercial product, not an AI-generated admin page.

### Visual direction
- Website-grade polished UI
- Strong but tasteful color system
- Smooth motion/animations
- Good hierarchy and spacing
- Human-made feel
- Professional typography
- Premium control-center feel
- Responsive and fast
- No unnecessary clutter
- No unfinished prototype appearance

### Core dashboard areas
1. Overview
2. Agent Identity
3. Avatar Studio / Human Presence
4. Voice & Language
5. Role & Personality
6. Startup & Proactive Behavior
7. Brain & Memory
8. Work & Agents
9. Devices & Controls
10. Permissions & Approvals
11. Activity / Audit
12. Privacy & Emergency Controls

### Dashboard settings
Must support persistent settings for:
- avatar choice
- male/female
- categories/styles
- companion name / wake word
- owner name
- voice
- language
- response language behavior
- role profile: CEO / Work / Entertainment / custom
- personality
- avatar size
- default screen side/position
- proactive level
- startup greeting
- memory behavior
- agent/sub-agent access
- device permissions
- approval rules
- notification behavior
- privacy controls
- emergency pause/kill control

## 5. Human Presence / Avatar Requirements
The companion must look and move like a convincing human presence.

### Must have
- Full body
- Hair/clothes/materials/textures
- Natural standing pose
- No T-pose
- No white mannequin
- No bald unfinished model
- No static PNG as the active companion
- No unprofessional embedded face
- Natural idle motion
- Head movement
- Eye/facial expression
- Hand/arm movement
- Leg/body movement
- Walking / side-to-side movement
- Natural transition between states
- Mouth/lip movement synchronized with speech
- Emotion/tone reflected in expression and movement where appropriate

### Desktop movement
The owner should be able to say things like:
- move to the right
- move to the left
- stay here
- become smaller
- become larger

The companion should also remember its preferred/default position.

## 6. Voice / Wake / Listening Behavior
The owner sets a custom name/wake name from the dashboard, for example **Imran**.

### Direct-command behavior
When the owner says:
> "Imran, ..."

the companion should recognize that the following speech is intended as a direct command/request.

### Ambient behavior
The companion may remain context-aware where permitted, but:
- it must not randomly speak
- it must not trigger repeatedly on normal background conversation/noise
- it must not answer every sentence
- it must not use the wrong language randomly
- it must not repeat internal prompts or meta/debug text
- it must not leak internal system language such as "Analyze summary continuity conversation"

### Language behavior
- Human-grade STT/TTS
- Multilingual
- Prefer replying in the user's current language
- Natural interruption/resume behavior
- Clear TTS voice
- Voice profile must persist

## 7. Startup & Proactive Companion Behavior
When Windows starts and the companion is enabled/live, it should behave like a real executive assistant.

Examples:
- greet the owner naturally
- use the owner's name where appropriate
- give a short useful morning/startup summary
- mention today's important meetings
- mention important messages
- mention yesterday's unfinished work
- mention pending approvals/tasks
- remind about deadlines
- ask whether help is needed
- warn about important issues

Proactivity must be useful, not annoying. Low-value repeated chatter is not acceptable.

## 8. Executive / CEO-Side Role
The companion is intended to become the owner's executive operating layer.

It should be able to:
- remember company context
- remember personal work context
- understand goals and priorities
- answer company questions
- summarize business state
- retrieve reports
- create reminders
- surface risks/delays
- coordinate tasks
- execute authorized computer/device actions
- interact with Company Brain
- interact with AI CEO/orchestrator
- request approval for sensitive actions
- report what was done
- preserve audit evidence

## 9. Specialist / Sub-Agent Orchestration
Future agents may include:
- Facebook agent
- Instagram agent
- Website traffic agent
- Marketing agents
- Sales agents
- Research agents
- Operations agents
- Other business-specific agents

The Executive Companion must be the owner-facing orchestration layer.

Example:
> "Imran, website traffic ki report do."

Expected behavior:
1. Understand intent.
2. Route to the relevant traffic/analytics agent or service.
3. Retrieve the result.
4. Summarize it for the owner.
5. Surface important changes or risks.
6. Preserve audit/source context where appropriate.

The companion must not behave like a random group chat of agents.

## 10. Emotional / Human-Like Interaction
The companion should feel caring and socially aware without pretending to be human in a deceptive way.

Desired behavior:
- notice conversational tone
- respond empathetically
- check in when appropriate
- offer practical help
- adapt tone to the user
- show suitable expression/body language
- celebrate meaningful progress
- be calm around problems
- avoid repetitive scripted sympathy
- never make medical/mental-health diagnoses from casual behavior

## 11. Notifications
The Windows + Android companion should surface important notifications intelligently.

Example:
- If a WhatsApp message arrives and the owner is busy, the companion can say that a message has arrived and identify the sender/context where permissions allow.
- Important work notifications can be spoken and/or shown.
- Notification delivery should respect privacy, quiet mode, permission rules, and device state.
- Notification escalation should not become spam.

## 12. Device / Computer Action Model
The user wants real actions, not only spoken answers.

Examples may include:
- open an app
- open a file
- navigate to an authorized tool
- start an approved workflow
- retrieve a report
- perform a configured desktop/business action

### Governance remains mandatory
Actions must remain:
- permissioned
- auditable
- approval-aware
- scoped
- revocable
- tenant-safe

Do not equate avatar movement with unrestricted computer autonomy.
Do not add arbitrary unrestricted shell or unsafe screen control outside the governed broker model.

## 13. Memory / Company Brain
The companion should remember:
- owner preferences
- chosen identity/name
- voice/language
- role/personality
- current projects
- company context
- unfinished work
- recent tasks
- reminders
- approved operational context

Memory should support continuity without inventing facts.
Company Brain should be reused rather than rebuilt.

## 14. Current Physical Failure Observed in the 25 Sep Video
Visual review of the supplied physical recording shows:
- Owner Dashboard / Avatar Studio is open.
- The avatar is a white/bald unfinished human model.
- It remains in a T-pose/unacceptable mannequin-like presentation.
- The screen shows an error banner for:
  `companion:voice-profile-update` / `Voice request failed`.
- The current physical result therefore does **not** represent the intended final human-like companion experience.

This visual failure is a product acceptance blocker even if build/CI checks pass.

## 15. Current Technical Checkpoint — 25 Sep 2026
Latest reported build state:
- Branch: `feature/executive-companion-master-agent-20260925`
- Repair commit: `478e6803e6232a281d7c7c072647a5418902bb99`
- Windows run: `36178621676`
- Windows installer: `AK-World-Executive-Companion-0.5.1-x64.exe`
- CI avatar smoke: PASS
- Google TTS: PASS in test/CI evidence
- Google STT: PASS in test/CI evidence
- Live feature API: PASS
- Pairing reset: NO
- Android touched: NO
- CINEON touched: NO
- Merged to main: NO

### Important
0.5.1 is **ready for physical retest**, not automatically accepted as the final companion.

## 16. Physical Acceptance Gate
Before merge/final PASS, physically verify:
- dashboard opens cleanly
- first-run agent does not appear until explicitly made live
- polished dashboard quality
- real textured avatar
- no T-pose
- natural idle motion
- body/hands/legs/head/face movement
- mouth/lip movement with speech
- avatar switching works
- size/position persist
- voice profile saves
- role/personality saves
- wake name works
- normal background speech does not randomly trigger
- correct language behavior
- startup greeting/proactive behavior
- real STT command
- real TTS reply
- no internal/debug/meta text leak
- device action flow works through permissions
- Windows–Android pairing remains intact
- notifications still work
- no regression in previously passed functions

## 17. Things That Must Not Be Repeated
- Do not rebuild the product from scratch in a new chat.
- Do not change the concept into a simple avatar.
- Do not make the avatar auto-show immediately on install.
- Do not merge because CI passed while physical UX is still wrong.
- Do not accept white mannequin/T-pose as a valid avatar.
- Do not let the agent randomly babble.
- Do not allow wrong-language/random wake behavior.
- Do not leak internal prompts/debug text.
- Do not destroy pairing.
- Do not create a new Android signing identity.
- Do not touch CINEON.
- Do not rebuild Company Brain unnecessarily.
- Do not bypass approvals/governance just to demonstrate autonomy.

## 18. Recommended Product Architecture
Use a layered architecture:

### Layer A — Owner Control Center
Dashboard, identity, settings, permissions, devices, agents, audit, privacy.

### Layer B — Human Presence Runtime
Avatar renderer, animation state machine, lip sync, facial state, desktop positioning, movement.

### Layer C — Conversation Runtime
Wake detection, STT, language detection, context, response generation, TTS, interruption handling.

### Layer D — Executive Brain
Company Brain, memory, goals, priorities, pending work, proactive reasoning.

### Layer E — Agent Orchestrator
Routes work to specialist agents, collects outputs, validates, reports back.

### Layer F — Action Broker
Executes approved device/business actions safely.

### Layer G — Notification & Realtime
Windows/Android presence, messages, push/FCM, escalations, acknowledgements.

### Layer H — Governance
Permissions, approvals, audit, tenant isolation, cost controls, kill/pause, privacy.

## 19. Recommended Implementation Order From This Point
Do not add more random features before closing the physical UX gap.

### Phase A — Lock Product Contract
Treat this document as the source of truth.

### Phase B — Physical 0.5.1 Retest
Test the current installer without uninstalling/pairing reset.

### Phase C — Gap Report
For every failed item, record:
- expected
- actual
- evidence
- source file/module
- smallest safe repair

### Phase D — Human Presence Repair
Fix avatar/animation/lip-sync/position only where physical evidence shows failure.

### Phase E — Dashboard / Activation Flow
Ensure dashboard-first and explicit Make Live behavior.

### Phase F — Conversation/Wake Repair
Fix wake gating, wrong-language/random-speech/meta-leak issues.

### Phase G — Executive Behavior
Wire startup briefing, pending work, memory, reminders, notifications, and Company Brain.

### Phase H — Sub-Agent Control Layer
Expose specialist-agent tasks/reports through the Companion.

### Phase I — Full Windows + Android E2E
Run real-device testing.

### Phase J — Acceptance / Merge
Only after physical product acceptance, merge the exact accepted commit.

---
**Owner intent:** Build a real executive companion that feels like a professional human-designed product and a useful CEO-side operating partner, not a demo avatar.


## 20. Physical Retest Addendum — 26 September 2026
The owner physically installed and opened Windows `0.5.1`. The physical result is **NOT ACCEPTED** and must not be merged to `main`.

### Confirmed physical gaps from the supplied recording
- Opening the dashboard immediately presents the current large mannequin-style avatar instead of preserving the intended dashboard-first / explicit Make Live flow.
- The rendered body is still an unfinished white/bald mannequin and remains in a T-pose-like pose rather than a polished human/humanoid companion.
- Across the supplied ~26 second recording, the avatar does not demonstrate meaningful idle, walking, hand/leg/head/body or natural conversational movement.
- Voice interaction is not functioning as the intended real companion experience; the dashboard visibly reports a `companion:voice-profile-update` / voice request error state.
- The owner cannot meaningfully wake, command, converse with, or delegate work to the visible agent in the demonstrated state.
- The visible companion/window behavior does not provide the required usable background-desktop interaction; the companion must not prevent the owner from opening/clicking apps behind it.

### Locked avatar families / style direction
The supplied reference images establish additional allowed product directions. These are style references, not exact copies:
1. **Compact Desktop Bot** — friendly small assistant/mascot that can occupy very little screen space.
2. **Human-like Humanoid Robot** — realistic male/female human face/head with a polished robotic/mechanical body.
3. **Realistic Human / Android Companion** — high-quality human-like executive presence.
4. Existing corporate male/female human avatar families may remain as additional choices if they meet the same quality bar.

All active choices must be fully rigged/animated and may not fall back to a white mannequin or T-pose.

### Size and positioning
- The owner must be able to reduce the companion to a genuinely small desktop size, not only a large preview.
- Size should persist after restart.
- Position should persist.
- Voice commands such as move left/right, stay here, smaller/larger should be supported when the companion is live.

### Desktop click-through / non-blocking requirement
The live floating companion must behave like a desktop companion rather than a blocking full-window overlay:
- Transparent areas must allow normal mouse interaction with applications behind the companion.
- Only intentional avatar/control hit regions should capture pointer input.
- Provide a drag/reposition interaction or explicit edit mode without permanently blocking the desktop.
- The user must remain able to open and use background applications while the companion is visible.
- Always-on-top behavior, if enabled, must not make normal desktop use impractical.

### Acceptance consequence
`0.5.1` physical acceptance = **FAIL**.
Do not merge this build to `main`.
The next engineering action is a read-only source audit followed by the smallest coherent repair batch covering:
dashboard-first activation, real avatar asset/runtime, animation, voice/wake path, desktop click-through, size/position persistence, and governed action execution.

## 21. Physical Retest Addendum — Windows 0.5.2 FAIL and V15 Recovery Direction
The owner physically tested Windows `0.5.2` (commit `1ef168711bd0db1a3edb55c88e6d0231cededda7`). Physical acceptance remains **FAIL** and the build must not be merged to `main`.

Confirmed physical failures:
- Make Live shows the agent, but taking it offline does not reliably remove the desktop agent.
- Dashboard remains essentially the prior unprofessional/confusing design; controls and their purposes are not clear enough.
- Default avatar is still an unacceptable white mannequin/human figure. Arms moved down compared with 0.5.1, but the visual quality is still not acceptable.
- Natural body movement is still absent/inadequate; intermittent multi-arm/visual artifact behavior was observed.
- No reliable greeting/welcome occurs on Make Live.
- Voice listening/command/reply flow is still not operational in the physical test and a request error remains visible/reported.
- The owner considers the original product requirements unmet; no cosmetic-only patch is acceptable.

### V15 recovery strategy
V15 is a structural recovery rather than another cosmetic tweak:
- Do not use the broken starter human VRMs as the default visible agent.
- Default to a purpose-built procedural 3D robot family (`AK Bot Blue`, `AK Executive Bot`, `AK Night Bot`) with custom licensed VRM/GLB import retained.
- Create the avatar window only after explicit Make Live; destroy the window on Take Offline instead of merely hiding it.
- Rebuild the dashboard into a professional Owner Control Center with clear sections, descriptions, setup flow, status cards, and voice tests.
- Add owner name and explicit greeting on each live activation.
- Keep live activation local-first so a cloud profile validation error cannot prevent the desktop presence from going live.
- Provide TTS fallback for greeting/replies, wake-name listening while live, and safe voice actions for Notepad, Calculator, File Explorer and Paint.
- Bridge important desktop notifications into the live agent when permitted.
- Keep size range 20–180%, position persistence, click-through, governed actions, pairing identity, Android signing state, Company Brain, and CINEON isolation intact.
- Version target: Windows `0.5.3`.
- Base guard: feature branch `feature/executive-companion-master-agent-20260925` at commit `1ef168711bd0db1a3edb55c88e6d0231cededda7` with clean worktree.
- Physical acceptance is mandatory after CI; do not merge to `main` until the real Windows experience passes.