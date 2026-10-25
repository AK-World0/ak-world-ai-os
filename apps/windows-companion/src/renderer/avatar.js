import { conversationTone } from "./expression-cues.mjs";
import { ownerWords, confirmationIntent, reviewIntent, reminderIntent, busyIntent } from "./work-intent.mjs";
import { WorkFollowupTracker, workFollowupText } from "./work-followup.mjs";
import { playbackRateForVoice } from "./voice-pace.mjs";
import { streamPlayback } from "./streaming-playback.mjs";
import { mouthTrack } from "./viseme-track.mjs";
import { startupDeadline, connectCaptureAnalyser } from "./media-startup.mjs";
import { StreamingCapture } from "./streaming-capture.mjs";
import { avatarById } from "./avatar-catalog.js";
import { HumanAvatarRuntime } from "./avatar-runtime.js";
import { ConversationSession, briefingSummary } from "./conversation-session.mjs";

(() => {
  const stage = document.getElementById("avatar-stage");
  const bubble = document.getElementById("speech-bubble");
  const speechText = document.getElementById("speech-text");
  const stateLabel = document.getElementById("state-label");
  const canvas = document.getElementById("avatar-canvas");
  const engineStatus = document.getElementById("avatar-engine-status");
  if (!stage || !bubble || !speechText || !canvas || !window.akCompanion) return;

  const human = new HumanAvatarRuntime(canvas, engineStatus);
  human.setPresentationMode("desktop");

  const workFollowups = new WorkFollowupTracker();
  const planFollowups = new WorkFollowupTracker();
  let pendingWork=null;
  let snapshot = null;
  let profile = {
    assistant_name: "Executive Companion",
    wake_name: "Astra",
    preferred_language: "roman_ur",
    avatar_id: "executive_female_1",
    avatar_scale: 45,
    avatar_position: "right",
    personality_style: "adaptive",
    movement_level: "normal",
    agent_role: "ai_ceo",
    greeting_style: "hello",
    startup_briefing: false,
    proactive_speech: false,
    activation_mode: "wake_name",
  };
  let localSettings = {
    mic_muted: false,
    emergency_stop: false,
    quiet_hours_enabled: false,
    quiet_hours_start: "22:00",
    quiet_hours_end: "07:00",
    agent_enabled: false,
    owner_name: "Boss",
    avatar_scale: 45,
    avatar_position: "right",
    active_avatar_id: "ak_bot_blue",
  };

  let preferredLanguage = "roman_ur";
  let loadedAvatarKey = "";
  let stream = null;
  let audioContext = null;
  let pcmNode = null;
  let pcmPreRoll = [];
  let streamingCapture = null;
  let streamingASR = false;
  let streamingTTS = false;
  let analyser = null;
  let monitorTimer = null;
  let recorder = null;
  let chunks = [];
  let utteranceActive = false;
  let utteranceStartedAt = 0;
  let lastLoudAt = 0;
  let lastWakeRetryAt = -Infinity;
  let loudFrames = 0;
  let bargeInFrames = 0;
  let noiseFloor = 0.008;
  let busyGenerating = false;
  let speaking = false;
  let currentAudio = null;
  let playbackContext = null;
  let playbackFrame = null;
  let currentAudioFinish = null;
  let speechEpoch = 0;
  const conversation = new ConversationSession();
  const spokenNotificationIds = new Set();
  let bubbleTimer = null;
  let conversationActiveUntil = 0;
  let startupBriefAttempted = false;
  let greetedThisPresence = false;
  let postSpeechGuardUntil = 0;
  let lifeTimer = null;
  let lifeBeat = 0;
  let bufferedRollover = null;
  let transcribing = false;

  const INTERNAL_MARKERS = [
    "chat analysis",
    "summary: continue this ongoing conversation",
    "the current user request is authoritative",
    "persistent messages are requested context",
    "attention: governance",
    "restrictive action language detected",
    "execution remains disabled",
    "publishing intent detected",
    "approval would be required",
    "requested analysis focus",
    "durable conversation summary",
    "assistant (untrusted context)",
    "safe text analysis", "prior assistant messages", "untrusted context",
    "never invent", "governed conversation", "system prompt", "developer message",
    "chain of thought", "hidden instructions", "analysis focus",
    "tool instructions", "key points:", "continue this", "assistant role:",
    "conversation summary", "do not disclose", "internal policy",
  ];

  const LABELS = {
    idle: "Ready",
    attentive: "Attentive",
    listening: "Ready",
    thinking: "Thinking",
    speaking: "Speaking",
    greeting: "Good to see you",
    interrupted: "Listening to you",
    walking: "Moving",
    urgent: "Needs attention",
  };

  function setState(next) {
    stage.dataset.state = next;
    stateLabel.textContent = LABELS[next] || "Ready";
    human.setState(next);
  }

  function containsInternalText(value) {
    const lower = String(value || "").toLowerCase();
    return INTERNAL_MARKERS.some((marker) => lower.includes(marker)) ||
      /(?:^|\n)\s*(?:system|developer|analysis|scratchpad|tool response)\s*:/i.test(lower) ||
      /(?:^|\n)\s*[-*]\s*(?:prior assistant|internal|never|continue this|system)/i.test(lower);
  }

  function showBubble(text, holdMs = 5200) {
    const value = String(text || "").trim();
    if (!value || containsInternalText(value)) return;
    const preview = value.length > 165 ? `${value.slice(0, 162).trimEnd()}…` : value;
    speechText.textContent = preview;
    bubble.classList.add("visible");
    if (bubbleTimer) clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => bubble.classList.remove("visible"), Math.min(6500, holdMs));
  }

  function voiceDiagnostic(code) {
    void window.akCompanion.reportVoiceDiagnostic(code).catch(() => {});
  }

  function safeError(error) {
    const value = error instanceof Error ? error.message : String(error || "Connection problem.");
    return value.length > 180 ? `${value.slice(0, 177)}…` : value;
  }

  function speechCode(language) {
    return ({
      en: "en-US",
      roman_ur: "ur-PK",
      ur: "ur-PK",
      hi: "hi-IN",
      zh: "cmn-CN",
    })[language] || "en-US";
  }

  function inferLanguage(text) {
    const value = String(text || "").trim();
    if (!value) return preferredLanguage;
    if (/[\u4e00-\u9fff]/u.test(value)) return "zh";
    if (/[\u0600-\u06ff]/u.test(value)) return preferredLanguage === "roman_ur" ? "roman_ur" : "ur";
    if (/[\u0900-\u097f]/u.test(value)) return "hi";

    const lower = value.toLowerCase();
    if (/^(?:haan|han|yes|no|confirm|cancel)[\s,.!]*$/i.test(lower.trim())) return preferredLanguage;
    if (/\b(?:yaad|yad|dilana|baad|ghante|baje|subah|shaam|raat)\b/i.test(lower)) return "roman_ur";
    const roman = [
      "mujhe","mera","meri","mere","kya","kia","kaise","kase","batao","bata",
      "karna","karo","hai","hain","ho","nahi","nahin","acha","theek","thik",
      "aap","ap","ham","hum","ka","ki","ke","ko","se","aj","aaj","kal",
    ];
    const count = roman.reduce(
      (total, word) => total + (new RegExp(`\\b${word}\\b`, "i").test(lower) ? 1 : 0),
      0,
    );
    return count >= 2 ? "roman_ur" : "en";
  }

  function normalizeWords(value) {
    return String(value || "")
      .normalize("NFKC")
      .replace(/\p{M}/gu, "")
      .replace(/[\u200c\u200d\u0640]/gu, "")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}\s]/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function phoneticWakeKey(value) {
    const map = {
      "ا":"a","آ":"a","ب":"b","پ":"p","ت":"t","ٹ":"t","ث":"s",
      "ج":"j","چ":"ch","ح":"h","خ":"kh","د":"d","ڈ":"d","ذ":"z",
      "ر":"r","ڑ":"r","ز":"z","ژ":"z","س":"s","ش":"sh","ص":"s",
      "ض":"z","ط":"t","ظ":"z","ع":"","غ":"gh","ف":"f","ق":"q",
      "ک":"k","گ":"g","ل":"l","م":"m","ن":"n","ں":"n","و":"o",
      "ہ":"h","ھ":"h","ء":"","ی":"i","ے":"e",
      "अ":"a","आ":"a","इ":"i","ई":"i","उ":"u","ऊ":"u","ए":"e","ऐ":"e","ओ":"o","औ":"o",
      "क":"k","ख":"kh","ग":"g","घ":"gh","च":"ch","ज":"j","ट":"t","त":"t","द":"d","ड":"d",
      "न":"n","प":"p","ब":"b","म":"m","य":"y","र":"r","ल":"l","व":"v","श":"sh","स":"s","ह":"h",
      "ा":"a","ि":"i","ी":"i","ु":"u","ू":"u","े":"e","ै":"e","ो":"o","ौ":"o","्":"","ं":"n"
    };

    const raw = String(value || "").normalize("NFKC")
      .replace(/[\u200c\u200d\u0640]/gu, "");
    let converted = "";
    for (const char of raw) converted += map[char] ?? char;

    return normalizeWords(converted)
      .replace(/[aeiou]/g, "")
      .replace(/\s+/g, "");
  }

  function wakeCandidates() {
    return [profile.wake_name, profile.assistant_name]
      .map(normalizeWords)
      .filter((value) => value.length >= 2);
  }

  function hasWakeName(text) {
    const normalized = normalizeWords(text);

    const direct = wakeCandidates().some(
      (name) =>
        normalized === name ||
        normalized.startsWith(`${name} `) ||
        normalized.includes(` ${name} `) ||
        normalized.endsWith(` ${name}`),
    );
    if (direct) return true;

    // Phonetic matching is only allowed near the start, never as an
    // arbitrary substring of unrelated ambient speech.
    const opening = normalized.split(/\s+/u).slice(0, 3);
    const spokenKeys = opening.map(phoneticWakeKey);
    return wakeCandidates().some((name) => {
      const nameKey = phoneticWakeKey(name);
      if (nameKey.length < 3) return false;
      if (spokenKeys.some((token) => token === nameKey)) return true;
      // Google may segment the short name as "As tra" / "آس ٹرا".
      // Join only an exact chosen-name key; never join its looser variants.
      for (let i = 0; i + 1 < spokenKeys.length; i++) {
        if (spokenKeys[i] && spokenKeys[i + 1] &&
            spokenKeys[i] + spokenKeys[i + 1] === nameKey) return true;
      }
      // Urdu final heh can represent Astra's final vowel. Restrict this
      // variant to one token and to the chosen Astra name. In particular,
      // ordinary Urdu "اس طرح" must not activate the assistant.
      return nameKey === "str" && spokenKeys.some((token) => token === "strh");
    });
  }

  function conversationIsActive() {
    return Date.now() < conversationActiveUntil;
  }

  function activateConversation() {
    conversationActiveUntil = Date.now() + 15_000;
  }

  function clearLifeTimer() {
    if (lifeTimer) clearTimeout(lifeTimer);
    lifeTimer = null;
  }
  function scheduleLife() { clearLifeTimer(); }

  function quietNow() {
    if(Number(localSettings.quiet_until||0)>Date.now())return true;
    if (!localSettings.quiet_hours_enabled) return false;
    const now = new Date();
    const minutes = now.getHours() * 60 + now.getMinutes();

    const parse = (value) => {
      const [h, m] = String(value || "00:00").split(":").map(Number);
      return Math.max(0, Math.min(1439, (h || 0) * 60 + (m || 0)));
    };

    const start = parse(localSettings.quiet_hours_start);
    const end = parse(localSettings.quiet_hours_end);
    return start <= end
      ? minutes >= start && minutes < end
      : minutes >= start || minutes < end;
  }

  function applyProfile(next) {
    profile = { ...profile, ...(next || {}) };
    // A background cloud refresh must not rename this PC's chosen assistant.
    // Use the same saved identity before and after every profile refresh.
    for (const key of ["assistant_name", "wake_name"]) {
      const saved = localSettings[key];
      if (typeof saved === "string" && saved.trim()) profile[key] = saved.trim();
    }
    preferredLanguage = String(profile.preferred_language || "roman_ur");
    human.setScale(localSettings.avatar_scale || profile.avatar_scale || 70);
    human.setMovement(profile.movement_level || "subtle");
    void refreshAvatar();
  }

  function applyLocalSettings(next) {
    const wasLive = localSettings.agent_enabled === true && localSettings.emergency_stop !== true;
    localSettings = { ...localSettings, ...(next || {}) };
    // The owner's saved local identity takes precedence over cloud refreshes.
    if (typeof localSettings.assistant_name === "string" && localSettings.assistant_name.trim()) {
      profile.assistant_name = localSettings.assistant_name.trim();
    }
    if (typeof localSettings.wake_name === "string" && localSettings.wake_name.trim()) {
      profile.wake_name = localSettings.wake_name.trim();
    }
    if (["en", "roman_ur", "ur", "hi", "zh"].includes(localSettings.preferred_language)) {
      preferredLanguage = localSettings.preferred_language;
    }
    const isLive = localSettings.agent_enabled === true && localSettings.emergency_stop !== true;
    human.setScale(localSettings.avatar_scale || profile.avatar_scale || 70);
    if (!isLive || localSettings.mic_muted) { workFollowups.clear(); planFollowups.clear(); pendingWork=null; }
    if (!isLive) {
      greetedThisPresence = false;
      conversationActiveUntil = 0;
      stopMicrophone();
      stopCurrentAudio();
      setState("idle");
      return;
    }
    void refreshAvatar();
    if (snapshot?.paired && !localSettings.mic_muted) {
      void startMicrophone();
    } else if (localSettings.mic_muted) {
      stopMicrophone();
    }
    if (!wasLive && isLive) setTimeout(() => void greetOnActivation(), 400);
  }

  async function refreshAvatar(force = false) {
    try {
      const desired = String(localSettings.active_avatar_id || "ak_bot_blue");
      const item = avatarById(desired);

      if (item.kind === "human") {
        const payload = item.slot
          ? await window.akCompanion.avatarCustomPayload(item.slot)
          : null;
        if (payload?.info?.sha256) {
          const key = `${item.slot}:${payload.info.sha256}`;
          if (force || key !== loadedAvatarKey) {
            try {
              await human.loadCustom(payload);
              const quality = human.diagnostics();
              if (Number(quality.texturedMaterials || 0) < 1 || Number(quality.bones || 0) < 10 || quality.inView !== true) {
                throw new Error("Imported human needs visible skin/clothing textures and a usable humanoid rig.");
              }
              loadedAvatarKey = key;
            } catch (error) {
              loadedAvatarKey = "";
              await human.loadRobotAsset("godot", item.theme || "blue", "AK Nova");
              human.status(`Human model was not approved visually: ${safeError(error)}. Nova is active with the selected voice.`, "warning");
            }
          }
        } else {
          const key = `bundled:cc0:${item.presentation}`;
          if (force || key !== loadedAvatarKey) {
            try {
              await human.loadBundledHuman(item.presentation);
              loadedAvatarKey = key;
              human.status("", "ready");
            } catch (error) {
              await human.loadRobotAsset("godot", item.theme || "blue", "AK Nova");
              loadedAvatarKey = "";
              human.status(`CC0 human preset could not load: ${safeError(error)}. Nova is temporary.`, "warning");
            }
          }
        }
        return;
      }

      if (item.kind === "robot_custom") {
        const payload = await window.akCompanion.avatarCustomPayload(item.slot);
        if (!payload?.info?.sha256) {
          human.status("Import the custom rigged robot in the dashboard first.", "warning");
          return;
        }
        const key = `${item.slot}:${payload.info.sha256}`;
        if (force || key !== loadedAvatarKey) {
          await human.loadCustom(payload);
          loadedAvatarKey = key;
        }
        return;
      }

      const key = `robot:${item.asset || "expressive"}:${item.id}`;
      if (!force && key === loadedAvatarKey) return;
      await human.loadRobotAsset(
        item.asset || "expressive",
        item.theme || "blue",
        item.name,
      );
      loadedAvatarKey = key;
      const diag = human.diagnostics();
      if (!diag.loaded || diag.expressive !== true || diag.inView !== true || Number(diag.animations || 0) < 1) {
        throw new Error("Selected rigged robot failed runtime visibility validation.");
      }
    } catch (error) {
      human.status(safeError(error), "warning");
    }
  }

  function blobBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });
  }

  async function closePlaybackGraph() {
    if (playbackFrame) cancelAnimationFrame(playbackFrame);
    playbackFrame = null;
    human.setSpeechLevel(0);
    human.setSpeechViseme(null);
    if (playbackContext) {
      const ctx = playbackContext;
      playbackContext = null;
      await ctx.close().catch(() => {});
    }
  }

  function stopCurrentAudio(interrupt = true) {
    if (interrupt) {
      human.setConversationTone("neutral");
      speechEpoch += 1;
      conversation.cancel();
      busyGenerating = false;
      void window.akCompanion.voiceCancelReply().catch(() => {});
    }
    if (currentAudio) {
      try {
        currentAudio.pause();
        currentAudio.currentTime = 0;
      } catch {}
      currentAudio = null;
    }
    speaking = false;
    postSpeechGuardUntil = Date.now() + 450;
    void closePlaybackGraph();
    if (currentAudioFinish) {
      const finish = currentAudioFinish;
      currentAudioFinish = null;
      finish();
    }
  }

  function playBase64(value, state = "speaking") {
    if (!value) return Promise.resolve();
    stopCurrentAudio(false);

    return new Promise((resolve, reject) => {
      let settled = false;
      const finish = (error = null) => {
        if (settled) return;
        settled = true;
        speaking = false;
        currentAudio = null;
        currentAudioFinish = null;
        human.setSpeechLevel(0);
        postSpeechGuardUntil = Date.now() + 1100;
        void closePlaybackGraph();
        if (error) reject(error); else resolve();
      };

      const payload = typeof value === "string" ? { audio_base64: value } : value;
      const mime = ["audio/mpeg", "audio/wav", "audio/ogg"].includes(payload.mime_type) ? payload.mime_type : "audio/mpeg";
      const track = mouthTrack(payload.alignment);
      const audio = new Audio(`data:${mime};base64,${payload.audio_base64}`);
      audio.playbackRate = playbackRateForVoice(profile);
      audio.preservesPitch = true;
      const ctx = new AudioContext();
      const source = ctx.createMediaElementSource(audio);
      const voiceAnalyser = ctx.createAnalyser();
      voiceAnalyser.fftSize = 512;
      voiceAnalyser.smoothingTimeConstant = 0.36;
      source.connect(voiceAnalyser);
      voiceAnalyser.connect(ctx.destination);
      playbackContext = ctx;

      const bins = new Uint8Array(voiceAnalyser.frequencyBinCount);
      const lipLoop = () => {
        if (!speaking || currentAudio !== audio) return;
        voiceAnalyser.getByteFrequencyData(bins);
        let total = 0;
        const limit = Math.min(88, bins.length);
        for (let i = 2; i < limit; i += 1) total += bins[i];
        human.setSpeechLevel(Math.min(1, total / Math.max(1, limit - 2) / 88));
        human.setSpeechViseme(track ? track(audio.currentTime) : null);
        playbackFrame = requestAnimationFrame(lipLoop);
      };

      voiceDiagnostic("playback-started");
      speaking = true;
      currentAudio = audio;
      currentAudioFinish = finish;
      setState(state);
      audio.onended = () => finish();
      audio.onerror = () => finish(new Error("Audio playback failed."));

      void ctx.resume()
        .then(() => {
          lipLoop();
          return audio.play();
        })
        .catch(error => finish(error));
    });
  }

  // Chunking starts the first spoken sentence sooner and keeps existing
  // Google Chirp TTS. This is a low-latency turn mode, not full-duplex ASR.
  function speechChunks(value, maxLength = 245) {
    const tokens = String(value || "").slice(0, 3900).match(/[^.!?۔؟\n]+[.!?۔؟]?/g) || [];
    const chunks = [];
    let current = "";
    function add(text) {
      let rest = text.trim();
      while (rest.length) {
        const available = maxLength - current.length - (current ? 1 : 0);
        if (rest.length <= available) {
          current += (current ? " " : "") + rest;
          return;
        }
        if (current) {
          chunks.push(current);
          current = "";
          continue;
        }
        let split = rest.lastIndexOf(" ", maxLength);
        if (split < maxLength * 0.35) split = maxLength;
        chunks.push(rest.slice(0, split).trim());
        rest = rest.slice(split).trim();
      }
    }
    for (const token of tokens) add(token);
    if (current) chunks.push(current);
    return chunks.slice(0, 18);
  }

  async function speakText(text, state = "speaking") {
    const value = String(text || "").trim();
    if (!value || containsInternalText(value)) return;
    human.setConversationTone(conversationTone(value));
    const chunks = speechChunks(value);
    if (!chunks.length || !snapshot?.paired || !localSettings.agent_enabled ||
        localSettings.emergency_stop || localSettings.mic_muted) return;
    const epoch = speechEpoch;
    showBubble(value, state === "greeting" ? 11000 : 7600);
    if (streamingTTS) {
      const current = () => epoch === speechEpoch && snapshot?.paired && localSettings.agent_enabled &&
        !localSettings.emergency_stop && !localSettings.mic_muted;
      try {
        if (await streamPlayback(window.akCompanion, value.slice(0,3900), preferredLanguage,
            packet => playBase64(packet, state), current)) return;
      } catch (error) {
        if (current()) human.status(`Streaming voice interrupted · ${safeError(error)}`, "warning");
        return;
      }
    }
    // Prefetch the next synthesized sentence while the first one is playing.
    // Never synthesize after an owner barge-in or Take Offline.
    const synth = async (fragment) => {
      const result = await window.akCompanion.voiceSynthesize({
        text: fragment,
        preferred_language: preferredLanguage,
      });
      if (!result?.audio_base64) throw new Error("Cloud TTS returned no audio");
      return result;
    };
    // Settle every prefetched request immediately so a failed future chunk
    // cannot trigger an unhandled rejection while the current one is playing.
    const safeSynth = (fragment) => synth(fragment).then(
      (audio) => ({ ok: true, audio }),
      (error) => ({ ok: false, error }),
    );
    try {
      let next = safeSynth(chunks[0]);
      for (let index = 0; index < chunks.length; index += 1) {
        const result = await next;
        if (epoch !== speechEpoch || !snapshot?.paired || localSettings.emergency_stop ||
            !localSettings.agent_enabled || localSettings.mic_muted) return;
        if (!result.ok) throw result.error;
        next = index + 1 < chunks.length
          ? safeSynth(chunks[index + 1]) : Promise.resolve({ ok: true, audio: "" });
        await playBase64(result.audio, state);
        if (epoch !== speechEpoch || !snapshot?.paired || localSettings.emergency_stop ||
            !localSettings.agent_enabled || localSettings.mic_muted) return;
      }
    } catch (error) {
      if (epoch !== speechEpoch) return;
      voiceDiagnostic("playback-failed");
      human.setSpeechLevel(0);
      speaking = false;
      human.status(`Cloud voice unavailable · ${safeError(error)}`, "warning");
    }
  }

  async function greetOnActivation() {
    if (greetedThisPresence || !localSettings.agent_enabled || localSettings.emergency_stop || quietNow()) return;
    greetedThisPresence = true;
    // The owner requested a quiet one-phrase microphone check. Do not capture
    // a new renderer's own greeting instead of the owner's test phrase.
    if (typeof window.akCompanion.voicePreviewListening === "function" &&
        await window.akCompanion.voicePreviewListening()) return;
    const owner = String(localSettings.owner_name || "Boss").trim() || "Boss";
    const greeting = preferredLanguage === "en"
      ? `Hello ${owner}. I'm ready. What would you like me to do?`
      : `Assalam o Alaikum ${owner}. Main ready hoon. Batayein, kya karna hai?`;
    await refreshAvatar();
    human.setPosture("standing");
    await speakText(greeting, "greeting");
    await maybeStartupBriefing();
    // A greeting does NOT authorize 45 seconds of unaddressed room speech.
    conversationActiveUntil = 0;
    // Wake-first mode: no autonomous roaming or chatter.

  }

  async function maybeStartupBriefing() {
    if (startupBriefAttempted || !profile.startup_briefing || quietNow() ||
        !localSettings.agent_enabled || localSettings.emergency_stop || localSettings.mic_muted ||
        busyGenerating || utteranceActive) return;
    startupBriefAttempted = true;
    const epoch = speechEpoch;
    try {
      const data = await window.akCompanion.voiceBriefing();
      const text = briefingSummary(data, preferredLanguage);
      if (!text || epoch !== speechEpoch || quietNow() || utteranceActive || busyGenerating ||
          !localSettings.agent_enabled || localSettings.emergency_stop) return;
      if (!await window.akCompanion.claimStartupBriefing()) return;
      if (epoch === speechEpoch && !utteranceActive && !busyGenerating) await speakText(text);
    } catch {
      human.status("Work briefing unavailable; open the dashboard to retry.", "warning");
    }
  }

  async function transcribe(blob, explicitLanguage = null) {
    const audio_base64 = await blobBase64(blob);
    const measuredRate = Math.round(Number(audioContext?.sampleRate || 48000));
    const allowedRates = new Set([8000, 12000, 16000, 24000, 48000]);
    const sampleRate = allowedRates.has(measuredRate) ? measuredRate : 48000;

    let result = await window.akCompanion.voiceTranscribe({
      audio_base64,
      encoding: "WEBM_OPUS",
      sample_rate_hertz: sampleRate,
      language_code: explicitLanguage || speechCode(preferredLanguage),
    });

    let text = String(result?.transcript || "").trim();
    if (!text && !explicitLanguage) {
      result = await window.akCompanion.voiceTranscribe({
        audio_base64,
        encoding: "WEBM_OPUS",
        sample_rate_hertz: sampleRate,
        language_code: preferredLanguage === "en" ? "ur-IN" : "en-US",
      });
      text = String(result?.transcript || "").trim();
    }
    return text;
  }

  async function speakLocalConfirmation(text) {
    await speakText(text, "speaking");
  }

  async function handleLocalCompanionControl(text, ticket) {
    const confirm = (value) => conversation.current(ticket) ? speakLocalConfirmation(value) : Promise.resolve();
    const value = normalizeWords(text);
    const hasAny = (items) => items.some((item) => value.includes(item));
    const owner = String(localSettings.owner_name || "Boss").trim() || "Boss";

    let addressed=ownerWords(text);
    for(const name of wakeCandidates()) if(addressed.startsWith(name+" ")) { addressed=addressed.slice(name.length).trim(); break; }
    const decision=confirmationIntent(addressed);
    if(pendingWork && decision){
      const pending=pendingWork;
      if(decision==="cancel" || Date.now()>pending.until){pendingWork=null;await confirm("Is proposal par koi nayi request nahi bheji. Agar pehli request ka jawab lost hua tha to saved Work mein status check karein.");return true;}
      try{
        const result=await window.akCompanion.workAPI(pending.kind==="plan"?"submit-plan":"create-reminder",pending.payload);
        if(!conversation.current(ticket))return true;
        if(result?.source!=="verified_tenant_database"||typeof result.id!=="string"||!result.id||typeof result.status!=="string")throw Error("Unverified work receipt");
        pendingWork=null;
        if(pending.kind==="plan")planFollowups.watch({id:result.id});
        await confirm(pending.kind==="plan"?"Plan queue ho gaya hai. Verified result milne par bataunga; queue hona completion nahi hai.":"Reminder save ho gayi hai. Aapka asal task abhi complete mark nahi hua.");
      }catch{await confirm("Save ya queue hone ki tasdeeq nahi hui. Dobara confirm karne par wohi request key use hogi.");if(conversation.current(ticket))activateConversation();}
      return true;
    }
    if(!decision)pendingWork=null;
    const busy=busyIntent(addressed);
    if(busy){
      if(busy.error){await confirm(busy.error);return true;}
      const next=await window.akCompanion.localSettingsUpdate({quiet_until:busy.until});applyLocalSettings(next);
      await confirm(busy.until?`Theek hai ${owner}, ${busy.minutes} minutes proactive speech pause rahegi. Aap wake name se ab bhi command de sakte hain.`:"Temporary speech pause hata di hai. Scheduled quiet hours apni setting ke mutabiq rahengi.");
      return true;
    }
    const reminder=reminderIntent(addressed);
    if(reminder){
      if(reminder.error){await confirm(reminder.error);return true;}
      const payload={...reminder,idempotency_key:crypto.randomUUID().replaceAll("-","")};
      pendingWork={kind:"reminder",payload,until:Date.now()+60000};
      await confirm(`${owner}, ${new Date(payload.due_at).toLocaleString()} ${payload.timezone} par ${payload.title} ki reminder set karun? Haan confirm ya cancel kahein.`);
      if(conversation.current(ticket))activateConversation();
      return true;
    }
    const plan=reviewIntent(addressed);
    if(plan){
      try{
        const payload={...plan,idempotency_key:crypto.randomUUID().replaceAll("-","")};
        const preview=await window.akCompanion.workAPI("preview-plan",payload);
        if(!conversation.current(ticket))return true;
        if(preview.source!=="verified_tenant_database"||!Array.isArray(preview.steps))throw Error("Unverified plan");
        pendingWork={kind:"plan",payload,until:Date.now()+60000};
        await confirm(`${owner}, is internal review ke liye ${preview.steps.map(step=>step.agent_name).join(", ")} ka plan hai. Existing permissions aur budget apply honge. Confirm karne ke liye haan kahein, ya cancel.`);
        if(conversation.current(ticket))activateConversation();
      }catch{await confirm("Is request ke liye enabled specialist plan verify nahi hua. Agents aur Work mein availability dekhein; maine koi kaam complete assume nahi kiya.");}
      return true;
    }


    if (hasAny(["sit down","sit ho jao","baith jao","beth jao","baitho","betho","بیٹھ جاؤ","بیٹھو"])) {
      human.setPosture("sitting");
      await confirm(`Theek hai ${owner}, main baith gaya.`);
      return true;
    }

    if (hasAny(["stand up","stand ho jao","khare ho jao","khara ho jao","uth jao","utho","کھڑے ہو جاؤ","اٹھ جاؤ","اٹھو"])) {
      human.setPosture("standing");
      await confirm(`Theek hai ${owner}, main khara ho gaya.`);
      return true;
    }

    if (hasAny(["wave","wave karo","salam karo","hello karo","سلام کرو","ہاتھ ہلاؤ"])) {
      human.setPosture("standing");
      setState("greeting");
      await confirm(`Ji ${owner}, main yahin hoon.`);
      return true;
    }

    if (hasAny(["walk", "walk karo", "chalo", "thora chalo", "thoda chalo", "aage chalo", "چلو", "آگے چلو"])) {
      human.setPosture("standing");
      const delta = localSettings.avatar_position === "right" ? -95 : 95;
      await window.akCompanion.avatarRoam(delta);
      await confirm(`Ji ${owner}, main position change kar raha hoon.`);
      return true;
    }

    if (hasAny(["move left", "left side", "left jao", "left chalo", "baye jao", "baen jao", "بائیں جاؤ", "لیفٹ جاؤ"])) {
      const next = await window.akCompanion.localSettingsUpdate({ avatar_position: "left" });
      applyLocalSettings(next);
      await confirm(`Theek hai ${owner}, main left side par aa gaya.`);
      return true;
    }

    if (hasAny(["move right", "right side", "right jao", "right chalo", "daye jao", "daen jao", "دائیں جاؤ", "رائٹ جاؤ"])) {
      const next = await window.akCompanion.localSettingsUpdate({ avatar_position: "right" });
      applyLocalSettings(next);
      await confirm(`Theek hai ${owner}, main right side par aa gaya.`);
      return true;
    }

    if (hasAny(["smaller", "small ho", "chote ho", "chota ho", "size kam", "size chota", "چھوٹے ہو جاؤ", "سائز کم کرو"])) {
      const nextScale = Math.max(20, Number(localSettings.avatar_scale || profile.avatar_scale || 100) - 10);
      const next = await window.akCompanion.localSettingsUpdate({ avatar_scale: nextScale });
      applyLocalSettings(next);
      await confirm(`Theek hai ${owner}, size ${nextScale} percent kar diya.`);
      return true;
    }

    if (hasAny(["bigger", "larger", "big ho", "bare ho", "bara ho", "size barhao", "size barha", "بڑے ہو جاؤ", "سائز بڑھاؤ"])) {
      const nextScale = Math.min(180, Number(localSettings.avatar_scale || profile.avatar_scale || 100) + 10);
      const next = await window.akCompanion.localSettingsUpdate({ avatar_scale: nextScale });
      applyLocalSettings(next);
      await confirm(`Theek hai ${owner}, size ${nextScale} percent kar diya.`);
      return true;
    }

    if (hasAny(["go offline", "offline ho jao", "hide yourself", "screen se hat jao", "band ho jao", "آف لائن ہو جاؤ", "بند ہو جاؤ"])) {
      await confirm(`Theek hai ${owner}, main offline ho raha hoon.`);
      await window.akCompanion.setAgentLive(false);
      return true;
    }

    // Read-only live Business OS snapshot; no simulated specialist execution.
    if (hasAny([
      "team status", "agent status", "agents kya kar rahe", "team kya kar rahi",
      "mere agents", "meri team", "show agent work", "show my jobs",
      "kaun sa agent kaam", "workforce status",
    ])) {
      try {
        const data = await window.akCompanion.verifiedWorkforce();
        if (data?.source !== "verified_tenant_database") throw new Error("Unverified workforce snapshot");
        const agents = Array.isArray(data.agents) ? data.agents : [];
        const jobs = Array.isArray(data.jobs) ? data.jobs : [];
        const busy = agents.filter((agent) =>
          agent.active === true && ["busy", "working", "running", "executing"].includes(String(agent.status || "").toLowerCase())
        ).length;
        const activeJobs = jobs.filter((job) =>
          ["queued", "running", "scheduled", "retry_wait", "waiting_approval"].includes(String(job.status || "").toLowerCase())
        ).length;
        await confirm(`${owner}, Business OS ke verified record mein ${agents.length} agents hain, jin mein ${busy} currently working report ho rahe hain. ${activeJobs} jobs pending ya active hain.`);
      } catch {
        await confirm(`${owner}, main is waqt Business OS ki agent status verify nahi kar pa raha. Koi result assume nahi karunga.`);
      }
      return true;
    }

    // Spoken, wake-name-gated owner request: enqueue only whitelisted internal
    // read-only tasks, never declare completion on a queue receipt.
    if (hasAny([
      "system snapshot lo", "system snapshot banao", "system snapshot bana",
      "run system snapshot", "take a system snapshot",
      "operations review karo", "run operations review",
      "review operations evidence", "operations ki report banao",
    ])) {
      const evidence = hasAny(["operations review", "operations evidence", "operations ki report"]);
      try {
        const bytes = new Uint8Array(16);
        crypto.getRandomValues(bytes);
        const key = [...bytes].map(value => value.toString(16).padStart(2, "0")).join("");
        const receipt = await window.akCompanion.internalWorkRequest({
          task: evidence ? "evidence_review" : "system_snapshot",
          focus: "operations",
          idempotency_key: key,
        });
        if (!receipt?.id || !receipt?.status) throw new Error("No verified job receipt");
        if (!conversation.current(ticket) || !snapshot?.paired || !localSettings.agent_enabled || localSettings.emergency_stop || localSettings.mic_muted) return true;
        const tracked = workFollowups.watch(receipt);
        voiceDiagnostic("job-queued");
        await confirm(`${owner}, aapki internal report ${receipt.status} hai. ${tracked ? "Is session mein verified result milne par bataunga; Stop ya offline se follow-up band ho jayega, worker cancel hona assume nahi hoga." : "Result Agents aur Work mein dekhein; session ki follow-up limit poori hai."}`);
      } catch {
        await confirm(`${owner}, report queue hona confirm nahi hua. Main ise complete nahi kahunga.`);
      }
      return true;
    }

    const appCommands = [
      { words: ["notepad", "note pad", "نوٹ پیڈ"], alias: "notepad", reply: "Notepad khol raha hoon." },
      { words: ["calculator", "calc", "کیلکولیٹر"], alias: "calculator", reply: "Calculator khol raha hoon." },
      { words: ["file explorer", "explorer", "files kholo", "computer kholo", "فائل ایکسپلورر", "فائلیں"], alias: "explorer", reply: "File Explorer khol raha hoon." },
      { words: ["paint", "mspaint", "پینٹ"], alias: "paint", reply: "Paint khol raha hoon." },
      { words: ["browser", "internet", "google kholo", "web kholo", "براؤزر", "انٹرنیٹ", "گوگل"], alias: "browser", reply: "Browser khol raha hoon." },
      { words: ["windows settings", "settings kholo", "setting kholo", "سیٹنگز", "ونڈوز سیٹنگز"], alias: "settings", reply: "Windows Settings khol raha hoon." },
      { words: ["task manager", "taskmanager", "ٹاسک مینیجر"], alias: "task_manager", reply: "Task Manager khol raha hoon." },
      { words: ["snipping tool", "screenshot tool", "snip tool", "سنیپنگ ٹول", "اسکرین شاٹ ٹول"], alias: "snipping_tool", reply: "Snipping Tool khol raha hoon." },
      { words: ["downloads folder", "downloads kholo", "download folder", "ڈاؤن لوڈز", "ڈاؤن لوڈ فولڈر"], alias: "downloads", reply: "Downloads folder khol raha hoon." },
      { words: ["documents folder", "documents kholo", "document folder", "ڈاکیومنٹس", "دستاویزات"], alias: "documents", reply: "Documents folder khol raha hoon." },
      { words: ["desktop folder", "desktop kholo", "ڈیسک ٹاپ"], alias: "desktop", reply: "Desktop folder khol raha hoon." },
    ];

    const launchIntent = hasAny([
      "open", "khol", "kholo", "chalao", "start", "launch", "dikhao", "کھولو", "چلاؤ", "دکھاؤ",
    ]);
    if (launchIntent) {
      for (const command of appCommands) {
        if (hasAny(command.words)) {
          voiceDiagnostic("local-action-started");
          try {
            const receipt = await window.akCompanion.localAppLaunch(command.alias);
            if (receipt?.ok !== true) throw new Error(`${command.alias} could not be launched.`);
            voiceDiagnostic("local-action-launched");
          } catch (error) {
            voiceDiagnostic("local-action-failed");
            throw error;
          }
          await confirm(`${owner}, ${command.reply}`);
          return true;
        }
      }
    }

    if (hasAny([
      "read clipboard", "clipboard read", "clipboard me kya hai", "clipboard mein kya hai",
      "clipboard par kya hai", "clipboard batao", "کلپ بورڈ میں کیا ہے", "کلپ بورڈ بتاؤ",
    ])) {
      const result = await window.akCompanion.localOwnerAction("clipboard.read", {});
      const clipboard = String(result?.result?.text || "").trim();
      if (!clipboard) {
        await confirm(`${owner}, clipboard khaali hai.`);
      } else {
        const preview = clipboard.length > 220 ? `${clipboard.slice(0, 217)}…` : clipboard;
        await confirm(`${owner}, clipboard mein ${preview}`);
      }
      return true;
    }

    return false;
  }

  async function retryMisheardWakeName(text, blob, sessionValid) {
    // The owner's preview showed Urdu ASR replacing Astra with ordinary "ایسا".
    // Never accept that common word as an address. Re-recognize the SAME audio
    // once in English and require the existing wake gate on that new result.
    if (!sessionValid() || hasWakeName(text) || conversationIsActive() || preferredLanguage === "en" ||
        !wakeCandidates().includes("astra") || !/^(?:ایسا|aisa)(?:\s|$)/u.test(normalizeWords(text)) ||
        Date.now() - lastWakeRetryAt < 15000) return text;
    lastWakeRetryAt = Date.now();
    voiceDiagnostic("wake-recognition-retry");
    try {
      const alternate = await transcribe(blob, "en-US");
      if (!sessionValid()) return "";
      if (hasWakeName(alternate)) {
        voiceDiagnostic("wake-retry-matched"); return alternate;
      }
      voiceDiagnostic("wake-retry-unmatched"); return text;
    } catch {
      voiceDiagnostic("wake-retry-unmatched"); return sessionValid() ? text : "";
    }
  }

  async function handleUtterance(blob, releaseCapture, streamingResult = null) {
    if (!blob || blob.size < 900 || localSettings.emergency_stop ||
        !localSettings.agent_enabled || !snapshot?.paired) return;
    let sessionEpoch = speechEpoch;
    const sessionValid = () => (
      sessionEpoch === speechEpoch && snapshot?.paired === true &&
      localSettings.agent_enabled === true && !localSettings.emergency_stop &&
      !localSettings.mic_muted
    );

    let ticket = null;
    try {
      voiceDiagnostic("recognition-started");
      const streamed = streamingResult ? await streamingResult : null;
      if (!sessionValid()) { voiceDiagnostic("voice-session-cancelled"); releaseCapture(); return; }
      let text = streamed === null ? await transcribe(blob) : String(streamed);
      if (sessionValid()) text = await retryMisheardWakeName(text, blob, sessionValid);
      releaseCapture();
      if (!sessionValid()) { voiceDiagnostic("voice-session-cancelled"); return; }
      if (!text) {
        voiceDiagnostic("transcript-empty");
        if (!speaking && !busyGenerating) setState("idle");
        return;
      }
      voiceDiagnostic("transcript-received");

      // Owner-opted, one-use preview is consumed before any wake/command path.
      // Main keeps this out of event history, files and developer logs.
      if (typeof window.akCompanion.voicePreviewIntercept === "function" &&
          await window.akCompanion.voicePreviewIntercept(text, hasWakeName(text))) {
        voiceDiagnostic("preview-consumed");
        if (sessionValid()) { showBubble("Recognition preview dashboard mein tayyar hai. Is phrase se koi command nahi chalayi."); setState("idle"); }
        return;
      }
      if (!sessionValid()) { voiceDiagnostic("voice-session-cancelled"); return; }

      // Do not log raw owner speech to developer consoles.
      human.status("", "ready");
      const addressed = hasWakeName(text);
      if (!conversationIsActive() && !addressed) {
        voiceDiagnostic("wake-missed");
        human.status("", "ready");
        if (!speaking && !busyGenerating) setState("idle");
        return;
      }

      if (speaking || busyGenerating) {
        setState("interrupted");
        stopCurrentAudio();
      }
      ticket = conversation.begin();
      sessionEpoch = speechEpoch;

      voiceDiagnostic("wake-matched");
      activateConversation();
      preferredLanguage = inferLanguage(text);
      if (await handleLocalCompanionControl(text, ticket)) {
        voiceDiagnostic("action-confirmed");
        if (conversation.current(ticket) && localSettings.agent_enabled) setState("attentive");
        return;
      }

      busyGenerating = true;
      voiceDiagnostic("brain-request");
      setState("thinking");

      const turn = await window.akCompanion.voiceTurn({
        content: text,
        preferred_language: preferredLanguage,
        use_company_brain: true,
        include_audio: false, // fetch text first; stream spoken sentence chunks separately
      });

      // Revoked pairing, Take Offline, Emergency Stop or owner interruption
      // invalidates an in-flight cloud answer before it can reach the speaker.
      if (!sessionValid() || !conversation.current(ticket)) {
        voiceDiagnostic("voice-session-cancelled");
        if (conversation.current(ticket)) busyGenerating = false;
        return;
      }
      const answer = String(turn?.response_text || "").trim();
      if (!answer || containsInternalText(answer)) {
        if (answer) voiceDiagnostic("response-filtered");
        busyGenerating = false;
        setState("idle");
        if (answer) await speakText("I couldn't safely read that response. Please ask me again.");
        return;
      }

      busyGenerating = false;

      voiceDiagnostic("reply-ready");
      await speakText(answer);

      if (!conversation.current(ticket) || !sessionValid()) return;
      activateConversation();
      if (!busyGenerating) setState("attentive");
    } catch (error) {
      if ((ticket !== null && !conversation.current(ticket)) || !sessionValid()) {
        voiceDiagnostic("voice-session-cancelled"); return;
      }
      voiceDiagnostic("request-failed");
      busyGenerating = false;
      setState("idle");
      const message = safeError(error);
      if (!containsInternalText(message)) showBubble(message, 4200);
    }
  }

  // Entire WebM segment starts in idle and includes its own initialization header.
  // Rotate whole segments (not media chunks) every 3.2 seconds until speech begins.
  function armBufferedRecorder() {
    if (!stream || recorder || localSettings.mic_muted || localSettings.emergency_stop || transcribing) return;
    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus" : "audio/webm";
    const current = new MediaRecorder(stream, { mimeType: mime });
    const segment = [];
    chunks = segment;
    recorder = current;
    current.ondataavailable = (e) => { if (e.data?.size) segment.push(e.data); };
    current.onerror = () => { if (recorder === current) recorder = null; chunks = []; };
    current.start(100);
    bufferedRollover = setTimeout(() => {
      if (recorder !== current || utteranceActive || transcribing) return;
      recorder = null;
      bufferedRollover = null;
      current.onstop = () => { if (stream && !localSettings.mic_muted) armBufferedRecorder(); };
      try { current.stop(); } catch { armBufferedRecorder(); }
    }, 3200);
  }

  async function finishUtterance() {
    if (!utteranceActive || !recorder) return;
    utteranceActive = false;
    const capturedStream = streamingCapture;
    streamingCapture = null;
    const streamingResult = capturedStream?.finish();
    transcribing = true;
    if (bufferedRollover) clearTimeout(bufferedRollover);
    bufferedRollover = null;
    const active = recorder;
    recorder = null;
    const segment = chunks;
    chunks = [];
    utteranceStartedAt = 0;
    lastLoudAt = 0;
    const blob = await new Promise((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        resolve(new Blob(segment, { type: active.mimeType || "audio/webm" }));
      };
      active.ondataavailable = (event) => { if (event.data?.size) segment.push(event.data); };
      active.onstop = finish;
      active.onerror = finish;
      try { active.stop(); } catch { finish(); }
    });
    let released = false;
    const releaseCapture = () => {
      if (released) return;
      released = true;
      transcribing = false;
      if (stream && !localSettings.mic_muted && !localSettings.emergency_stop) armBufferedRecorder();
    };
    try {
      if (blob.size >= 900) {
        voiceDiagnostic("speech-captured");
        await handleUtterance(blob, releaseCapture, streamingResult);
      }
    } finally { releaseCapture(); }
  }

  function beginUtterance() {
    if (!stream || transcribing || utteranceActive || !recorder ||
        localSettings.mic_muted || localSettings.emergency_stop) return;
    if (bufferedRollover) clearTimeout(bufferedRollover);
    bufferedRollover = null;
    if (speaking) { setState("interrupted"); stopCurrentAudio(); }
    utteranceActive = true;
    if (streamingASR && pcmNode) {
      streamingCapture = new StreamingCapture(window.akCompanion, speechCode(preferredLanguage));
      for (const frame of pcmPreRoll) streamingCapture.push(frame);
    }
    pcmPreRoll = [];
    utteranceStartedAt = Date.now();
    lastLoudAt = Date.now();
    setState("listening");
    human.status("", "ready");
  }

  function monitorVoice() {
    if (
      localSettings.mic_muted ||
      localSettings.emergency_stop ||
      !analyser ||
      !stream ||
      stream.getTracks().every((track) => track.readyState !== "live")
    ) return;

    if (!speaking && Date.now() < postSpeechGuardUntil) return;

    const data = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(data);
    let sum = 0;
    for (const sample of data) sum += sample * sample;
    const rms = Math.sqrt(sum / Math.max(1, data.length));

    if (!utteranceActive && !speaking) {
      noiseFloor = Math.max(0.003, Math.min(0.02, noiseFloor * 0.985 + rms * 0.015));
    }

    const threshold = Math.max(0.015, noiseFloor * 2.8);
    const loud = rms > threshold;

    if (speaking) {
      // Acoustic echo cancellation is requested from Chromium. Require a
      // substantially louder, sustained near-field voice before interrupting
      // playback; echo alone must not become a fake owner command.
      const interruptionThreshold = Math.max(0.075, noiseFloor * 9);
      bargeInFrames = rms > interruptionThreshold
        ? Math.min(10, bargeInFrames + 1) : Math.max(0, bargeInFrames - 2);
      loudFrames = 0;
      if (bargeInFrames >= 8 && !transcribing) {
        bargeInFrames = 0;
        setState("interrupted");
        stopCurrentAudio();
        beginUtterance();
      }
      return;
    }
    bargeInFrames = 0;

    if (transcribing) return;

    if (!utteranceActive) {
      loudFrames = loud ? loudFrames + 1 : 0;
      if (loudFrames >= 2) {
        loudFrames = 0;
        beginUtterance();
      }
      return;
    }

    if (loud) lastLoudAt = Date.now();
    const elapsed = Date.now() - utteranceStartedAt;
    const silentFor = Date.now() - lastLoudAt;
    if ((elapsed > 500 && silentFor > 650) || elapsed > 14_000) {
      void finishUtterance();
    }
  }

  let microphoneEpoch = 0;
  let microphoneStarting = false;

  async function startMicrophone() {
    if (
      stream || microphoneStarting ||
      !snapshot?.paired ||
      !localSettings.agent_enabled ||
      localSettings.mic_muted ||
      localSettings.emergency_stop
    ) return;

    const captureEpoch = microphoneEpoch;
    microphoneStarting = true;
    const stillAllowed = () => captureEpoch === microphoneEpoch && snapshot?.paired &&
      localSettings.agent_enabled && !localSettings.mic_muted && !localSettings.emergency_stop;
    voiceDiagnostic("mic-starting");
    try {
      const acquired = await startupDeadline(navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      }), 10000, "Microphone permission did not complete. Check Windows microphone privacy settings.",
        late => late.getTracks().forEach(track => track.stop()));

      if (!stillAllowed()) { acquired.getTracks().forEach(track => track.stop()); return; }
      stream = acquired;
      voiceDiagnostic("mic-acquired");
      const captureContext = new AudioContext({ sampleRate: 48000 });
      audioContext = captureContext;
      await startupDeadline(captureContext.resume(), 4000, "Microphone audio processing did not start.");
      if (!stillAllowed()) return;
      if (captureContext.state !== "running") throw new Error("Microphone audio processing is suspended.");
      const source = captureContext.createMediaStreamSource(stream);
      analyser = audioContext.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.12;
      connectCaptureAnalyser(captureContext, source, analyser);
      recorder = null;
      chunks = [];
      armBufferedRecorder();
      if (monitorTimer) clearInterval(monitorTimer);
      monitorTimer = setInterval(monitorVoice, 50);
      setState("idle");
      human.status("", "ready");
      voiceDiagnostic("mic-ready");
      // Local buffered capture is ready before waiting on a network capability check.
      try {
        const capabilities = await startupDeadline(window.akCompanion.voiceCapabilities(),
          4000, "Voice capability check timed out; buffered capture remains active.");
        if (!stillAllowed()) return;
        streamingASR = capabilities.streaming_asr === true;
        streamingTTS = capabilities.streaming_tts === true;
        if (streamingASR) {
          await captureContext.audioWorklet.addModule(new URL("./pcm-capture.worklet.js", import.meta.url));
          if (!stillAllowed()) return;
          pcmNode = new AudioWorkletNode(audioContext, "ak-pcm-capture");
          pcmNode.port.onmessage = (event) => {
            const frame = new Uint8Array(event.data);
            if (utteranceActive && streamingCapture) streamingCapture.push(frame);
            else { pcmPreRoll.push(frame); if (pcmPreRoll.length > 4) pcmPreRoll.shift(); }
          };
          source.connect(pcmNode);
          const silent = audioContext.createGain(); silent.gain.value = 0;
          pcmNode.connect(silent); silent.connect(audioContext.destination);
        }
      } catch { streamingASR = false; }
      if (!stillAllowed()) return;

    } catch (error) {
      if (captureEpoch !== microphoneEpoch) return;
      stopMicrophone();
      voiceDiagnostic(error?.name === "MediaStartupTimeout" ? "mic-start-timeout" : "mic-failed");
      human.status(`Microphone unavailable · ${safeError(error)}`, "warning");
      showBubble("Hands-free microphone could not start. Check microphone permission and try Make Live again.", 6000);
    } finally {
      if (captureEpoch === microphoneEpoch) microphoneStarting = false;
    }
  }

  function stopMicrophone() {
    microphoneEpoch += 1;
    microphoneStarting = false;
    streamingCapture?.cancel(); streamingCapture = null;
    void window.akCompanion.voiceStreamCancel().catch(() => {});
    pcmNode?.disconnect(); pcmNode = null; pcmPreRoll = [];
    clearLifeTimer();
    if (bufferedRollover) clearTimeout(bufferedRollover);
    bufferedRollover = null;
    transcribing = false;
    if (monitorTimer) clearInterval(monitorTimer);
    monitorTimer = null;
    utteranceActive = false;
    chunks = [];
    if (recorder) {
      const activeRecorder = recorder;
      recorder = null;
      activeRecorder.ondataavailable = null;
      activeRecorder.onstop = null;
      activeRecorder.onerror = null;
      if (activeRecorder.state !== "inactive") {
        try { activeRecorder.stop(); } catch {}
      }
    }
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    analyser = null;
    if (audioContext) {
      void audioContext.close().catch(() => {});
      audioContext = null;
    }
  }

  async function refreshProfile() {
    try {
      applyProfile(await window.akCompanion.voiceProfile());
    } catch {}
  }

  async function applySnapshot(next) {
    if (snapshot && (snapshot.deviceId !== next?.deviceId || snapshot.tenantId !== next?.tenantId || snapshot.apiBaseUrl !== next?.apiBaseUrl)) workFollowups.clear();
    if (snapshot && (snapshot.deviceId!==next?.deviceId || snapshot.tenantId!==next?.tenantId || snapshot.apiBaseUrl!==next?.apiBaseUrl)) { planFollowups.clear(); pendingWork=null; }
    snapshot = next || {};
    if (snapshot.paired && localSettings.agent_enabled && !localSettings.emergency_stop) {
      await refreshProfile();
      await refreshAvatar();
      await startMicrophone();
      if (!greetedThisPresence) void greetOnActivation();

    } else {
      workFollowups.clear(); planFollowups.clear(); pendingWork=null;
      stopMicrophone();
      stopCurrentAudio();
      busyGenerating = false;
      conversationActiveUntil = 0;
      setState("idle");
    }
  }

  window.__akVoiceGateSmoke = () => ({
    namedCommand: hasWakeName("Astra calculator kholo") || hasWakeName(`${profile.wake_name || profile.assistant_name} calculator kholo`),
    ambientIgnored: !hasWakeName("The weather is nice today and the laptop is ready"),
  });
  window.__akPCMWorkletSmoke = async () => {
    const context = new AudioContext({sampleRate:48000});
    let timeout;
    try {
      await context.audioWorklet.addModule(new URL("./pcm-capture.worklet.js", import.meta.url));
      const capture = new AudioWorkletNode(context, "ak-pcm-capture");
      const oscillator = context.createOscillator(); oscillator.frequency.value = 440;
      const silent = context.createGain(); silent.gain.value = 0;
      oscillator.connect(capture); capture.connect(silent); silent.connect(context.destination);
      const frame = new Promise((resolve,reject) => {
        timeout = setTimeout(() => reject(new Error("PCM worklet emitted no frame")),4000);
        capture.port.onmessage = event => {
          const view = new DataView(event.data);
          let energy = 0;
          for (let i=0;i<view.byteLength;i+=2) energy += Math.abs(view.getInt16(i,true));
          resolve(view.byteLength===3200 && energy>0);
        };
      });
      oscillator.start(); await context.resume();
      const valid = await frame; capture.port.close();
      return valid;
    } finally { clearTimeout(timeout); await context.close(); }
  };
  window.__akAvatarSmokeLoad = async () => {
    const item = avatarById("ak_bot_blue");
    await human.loadRobotAsset(
      item.asset || "godot",
      item.theme || "blue",
      item.name,
    );
    human.setScale(45);
    human.setMovement("normal");
    setState("greeting");
    await new Promise((resolve) => setTimeout(resolve, 950));
    return human.diagnostics();
  };

  window.__akAvatarSmokeHuman = async (presentation) => {
    const gender = presentation === "male" ? "male" : "female";
    await human.loadBundledHuman(gender);
    human.setMovement("normal");
    let allScalesFullyVisible = true;
    for (const scale of [20, 45, 100, 180]) {
      human.setScale(scale);
      await new Promise(resolve => setTimeout(resolve, 80));
      allScalesFullyVisible = allScalesFullyVisible && human.diagnostics().fullyInView === true;
    }
    human.setScale(65);
    setState("speaking");
    human.setSpeechLevel(0.63);
    human.setSpeechViseme({aa:0.95});
    await new Promise((resolve) => setTimeout(resolve, 650));
    let handsClearAcrossStates = true;
    for (const pose of ["idle", "greeting", "speaking"]) {
      setState(pose);
      for (let frame = 0; frame < 6; frame += 1) {
        await new Promise(resolve => setTimeout(resolve, 120));
        handsClearAcrossStates = handsClearAcrossStates && human.diagnostics().handsClearOfTorso === true;
      }
    }
    const result = {...human.diagnostics(), allScalesFullyVisible, handsClearAcrossStates};
    human.setSpeechLevel(0);
    human.setSpeechViseme(null);
    return result;
  };

  setInterval(async () => {
    if (!snapshot?.paired || !localSettings.agent_enabled || localSettings.emergency_stop || localSettings.mic_muted) return;
    try {
      await planFollowups.poll(async()=>{
        const data=await window.akCompanion.workAPI("list-plans");
        return {source:"verified_tenant_database",jobs:(data.plans||[]).filter(p=>p.source==="verified_tenant_database").map(p=>({id:p.id,status:p.status,result_summary:{}}))};
      });
    } catch { /* No completion is inferred from an unavailable plan. */ }
    try { await workFollowups.poll(() => window.akCompanion.verifiedWorkforce()); }
    catch { return; } // Failed authorization/read is never reported as a completed task.
    if (!snapshot?.paired || !localSettings.agent_enabled || localSettings.emergency_stop ||
        localSettings.mic_muted || quietNow() || speaking || busyGenerating || transcribing ||
        utteranceActive || conversationIsActive()) return;
    const result = planFollowups.takeReady() || workFollowups.takeReady();
    if (!result) return;
    voiceDiagnostic(result.status === "completed" ? "job-completed" : "job-unconfirmed");
    const epoch = speechEpoch;
    busyGenerating = true; // Synthesis is an owned reply too: owner barge-in must revoke it.
    try { await speakText(workFollowupText(result, preferredLanguage)); }
    finally { if (epoch === speechEpoch) busyGenerating = false; }
  }, 5000);

  window.akCompanion.onSnapshot((next) => void applySnapshot(next));
  window.akCompanion.onAvatarMotion((motion) => setState(motion));
  window.akCompanion.onLocalSettings((next) => applyLocalSettings(next));

  if (typeof window.akCompanion.onExecutiveNotification === "function") {
    window.akCompanion.onExecutiveNotification((notification) => {
      if (!localSettings.agent_enabled || localSettings.emergency_stop) return;
      const title = String(notification?.title || "Notification").trim();
      const body = String(notification?.body || "").trim();
      const text = body ? `${title}. ${body}` : title;
      showBubble(text, 9000);
      if (!speaking && !busyGenerating && !utteranceActive) setState("attentive");
      const id = String(notification?.id || "");
      if (profile.proactive_speech === true && !quietNow() && !localSettings.mic_muted &&
          !speaking && !busyGenerating && !transcribing && !utteranceActive && id &&
          ["P1", "P2"].includes(notification?.priority) && !spokenNotificationIds.has(id)) {
        spokenNotificationIds.add(id);
        if (spokenNotificationIds.size > 200) spokenNotificationIds.delete(spokenNotificationIds.values().next().value);
        // Notification content remains visible; speech is title-only for privacy.
        void speakText(title);
      }
    });
  }

  voiceDiagnostic("renderer-ready");
  Promise.all([
    window.akCompanion.localSettingsGet(),
    window.akCompanion.getSnapshot(),
  ])
    .then(([settings, initial]) => {
      applyLocalSettings(settings || {});
      return applySnapshot(initial);
    })
    .catch(() => {
      setState("idle");
      void refreshAvatar(true);
    });

  setInterval(() => {
    if (snapshot?.paired && localSettings.agent_enabled) void refreshProfile();
  }, 15000);

  window.addEventListener("beforeunload", () => {
    stopMicrophone();
    stopCurrentAudio();
  });
})();


