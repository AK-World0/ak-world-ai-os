# Windows physical acceptance: blocked

Owner installed Windows 0.5.18 / existing-key Android 0.4.4 from the verified delivery draft. Backend source 6e2865ac4c04f299858368c4051986e2412eeb68 remains active and qualified.

Owner reports no command response after minimizing; microphone mute is off. Voice API connectivity succeeds but activity says no voice events. Uploaded 103-second video visually confirms desktop greeting and arms occluding the female model's dress/body. Audio was not listened to or transcribed. No claim of exact hardware failure is made.

Windows 0.5.19 changes:
- Report renderer-ready, permission requested, stream acquired and permission/audio timeout stages without recording raw audio or speech.
- Bound permission/audio/capability waits. Stop streams returned after the permission deadline.
- Arm buffered capture/VAD before awaiting cloud streaming capabilities; keep the analyser connected through a zero-gain output graph even without streaming worklet support.
- Open arm rest pose, forward speaking/greeting forearms and disable static-frustum culling on animated skinned meshes.
- Actual renderer startup tests cover blocked cloud capability response and permission denial. Existing real Electron smoke now samples female/male hand projections in idle/greeting/speaking states.

Geometric projection checks do not prove pixel-level visibility, natural gesture quality, microphone hardware capture, wake recognition or physical command execution. Those remain NOT_TESTED until the owner retests the update. The existing combined ZIP still contains 0.5.18; the new 0.5.19 EXE is a separately labelled private update using the same 6e2865a backend and existing Android APK. No VPS rollout, signing identity/pairing changes or production modifications are included.

## Owner 0.5.19 retest: still blocked

Owner confirms 0.5.19 installation and no voice activity. Read-only Windows process audit found two main processes (PID 8008 and 376), both version 0.5.19.0; HKCU/HKLM microphone consent both Allow. Multiple instances are confirmed; they may explain separate dashboard/avatar event histories, but physical microphone root cause is not yet proven.

0.5.20 acquires the Electron single-instance lock before initialization. A losing launch quits before registering IPC, opening identity/voice sessions or creating windows. Subsequent launches reveal the existing owner dashboard. Diagnostics now always include the main app version and process ID even before avatar activation. Existing 0.5.19 processes must be closed once because they did not participate in the new lock. No user-data removal, pairing reset or microphone registry edits.
