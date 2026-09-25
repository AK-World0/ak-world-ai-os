import { RiggedAvatarRuntime } from "./avatar-runtime.js";

(() => {
  const stage = document.getElementById("avatar-stage");
  const bubble = document.getElementById("speech-bubble");
  const speechText = document.getElementById("speech-text");
  const canvas = document.getElementById("avatar-canvas");
  const engineStatus = document.getElementById("avatar-engine-status");
  if (!stage || !bubble || !speechText || !canvas || !window.akCompanion) return;

  const avatar3d = new RiggedAvatarRuntime(canvas, engineStatus);
  let snapshot = null;
  let profile = {
    assistant_name: "Executive Companion",
    wake_name: "Astra",
    preferred_language: "roman_ur",
    avatar_scale: 100,
    personality_style: "adaptive",
    movement_level: "normal",
    proactive_speech: false,
    activation_mode: "wake_name",
  };

  let preferredLanguage = "roman_ur";
  let stream = null;
  let audioContext = null;
  let analyser = null;
  let monitorTimer = null;
  let recorder = null;
  let chunks = [];
  let utteranceStartedAt = 0;
  let lastLoudAt = 0;
  let loudFrames = 0;
  let noiseFloor = 0.008;
  let busyGenerating = false;
  let speaking = false;
  let currentAudio = null;
  let playbackContext = null;
  let playbackFrame = null;
  let currentAudioFinish = null;
  let bubbleTimer = null;
  let conversationActiveUntil = 0;
  let lastModelSha = "";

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
  ];

  function setState(next) {
    stage.dataset.state = next;
    avatar3d.setState(next);
  }

  function showBubble(text, holdMs = 7200) {
    const value = String(text || "").trim();
    if (!value || containsInternalText(value)) return;
    speechText.textContent = value;
    bubble.classList.add("visible");
    if (bubbleTimer) clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => bubble.classList.remove("visible"), holdMs);
  }

  function containsInternalText(value) {
    const lower = String(value || "").toLowerCase();
    return INTERNAL_MARKERS.some((marker) => lower.includes(marker));
  }

  function safeError(error) {
    const value = error instanceof Error ? error.message : String(error || "Voice connection problem.");
    return value.length > 180 ? `${value.slice(0, 177)}…` : value;
  }

  function speechCode(language) {
    return ({
      en: "en-US",
      roman_ur: "ur-IN",
      ur: "ur-IN",
      hi: "hi-IN",
      zh: "cmn-CN",
    })[language] || "en-US";
  }

  function inferLanguage(text) {
    const value = String(text || "").trim();
    if (!value) return preferredLanguage;
    if (/[\u4e00-\u9fff]/u.test(value)) return "zh";
    if (/[\u0600-\u06ff]/u.test(value)) return "ur";
    if (/[\u0900-\u097f]/u.test(value)) return "hi";

    const lower = value.toLowerCase();
    const words = [
      "mujhe","mera","meri","mere","kya","kia","kaise","kase","batao","bata",
      "karna","karo","hai","hain","ho","nahi","nahin","acha","theek","thik",
      "aap","ap","ham","hum","ka","ki","ke","ko","se",
    ];
    const matches = words.reduce(
      (count, word) => count + (new RegExp(`\\b${word}\\b`, "i").test(lower) ? 1 : 0),
      0,
    );
    return matches >= 2 ? "roman_ur" : "en";
  }

  function normalizeWords(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}\s]/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function wakeCandidates() {
    return [profile.wake_name, profile.assistant_name]
      .map(normalizeWords)
      .filter((value) => value.length >= 2);
  }

  function hasWakeName(text) {
    const normalized = normalizeWords(text);
    return wakeCandidates().some(
      (name) =>
        normalized === name ||
        normalized.startsWith(`${name} `) ||
        normalized.includes(` ${name} `),
    );
  }

  function conversationIsActive() {
    return Date.now() < conversationActiveUntil;
  }

  function activateConversation() {
    conversationActiveUntil = Date.now() + 45_000;
  }

  function applyProfile(next) {
    profile = { ...profile, ...(next || {}) };
    preferredLanguage = String(profile.preferred_language || "roman_ur");
    avatar3d.setOwnerScale(profile.avatar_scale || 100);
    avatar3d.setMovementLevel(profile.movement_level || "normal");
  }

  async function refreshRiggedModel(force = false) {
    try {
      const info = await window.akCompanion.avatarModelInfo();
      const sha = String(info?.sha256 || "");

      if (info?.installed) {
        if (!force && sha && sha === lastModelSha) return;
        const payload = await window.akCompanion.avatarModelPayload();
        if (payload) {
          await avatar3d.loadCustomPayload(payload);
          lastModelSha = sha;
          return;
        }
      }

      lastModelSha = "";
      await avatar3d.loadBundledReference();
    } catch (error) {
      avatar3d.setStatus(safeError(error), "warning");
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
    avatar3d.setSpeechLevel(0);
    if (playbackContext) {
      const context = playbackContext;
      playbackContext = null;
      await context.close().catch(() => {});
    }
  }

  function stopCurrentAudio() {
    if (currentAudio) {
      try {
        currentAudio.pause();
        currentAudio.currentTime = 0;
      } catch {}
      currentAudio = null;
    }
    speaking = false;
    void closePlaybackGraph();
    if (currentAudioFinish) {
      const finish = currentAudioFinish;
      currentAudioFinish = null;
      finish();
    }
  }

  function playBase64(value) {
    if (!value) return Promise.resolve();
    stopCurrentAudio();

    return new Promise((resolve) => {
      let settled = false;
      const finish = () => {
        if (settled) return;
        settled = true;
        currentAudio = null;
        currentAudioFinish = null;
        speaking = false;
        avatar3d.setSpeechLevel(0);
        void closePlaybackGraph();
        resolve();
      };

      const audio = new Audio(`data:audio/mpeg;base64,${value}`);
      const context = new AudioContext();
      const source = context.createMediaElementSource(audio);
      const voiceAnalyser = context.createAnalyser();
      voiceAnalyser.fftSize = 512;
      voiceAnalyser.smoothingTimeConstant = 0.35;
      source.connect(voiceAnalyser);
      voiceAnalyser.connect(context.destination);
      playbackContext = context;

      const lipData = new Uint8Array(voiceAnalyser.frequencyBinCount);
      const driveLips = () => {
        if (!speaking || currentAudio !== audio) return;
        voiceAnalyser.getByteFrequencyData(lipData);
        let total = 0;
        const limit = Math.min(lipData.length, 80);
        for (let i = 2; i < limit; i += 1) total += lipData[i];
        const average = total / Math.max(1, limit - 2);
        avatar3d.setSpeechLevel(Math.min(1, average / 95));
        playbackFrame = requestAnimationFrame(driveLips);
      };

      currentAudio = audio;
      currentAudioFinish = finish;
      speaking = true;
      setState("speaking");
      audio.onended = finish;
      audio.onerror = finish;

      void context.resume()
        .then(() => {
          driveLips();
          return audio.play();
        })
        .catch(finish);
    });
  }

  async function transcribeUtterance(blob) {
    const audio_base64 = await blobBase64(blob);
    let result = await window.akCompanion.voiceTranscribe({
      audio_base64,
      encoding: "WEBM_OPUS",
      sample_rate_hertz: 0,
      language_code: speechCode(preferredLanguage),
    });

    let text = String(result.transcript || "").trim();
    if (!text) {
      const fallbackCode = preferredLanguage === "en" ? "ur-IN" : "en-US";
      result = await window.akCompanion.voiceTranscribe({
        audio_base64,
        encoding: "WEBM_OPUS",
        sample_rate_hertz: 0,
        language_code: fallbackCode,
      });
      text = String(result.transcript || "").trim();
    }
    return text;
  }

  async function handleUtterance(blob) {
    if (!blob || blob.size < 900 || busyGenerating) return;

    try {
      const text = await transcribeUtterance(blob);
      if (!text) {
        setState("idle");
        return;
      }

      const addressed = hasWakeName(text);
      if (!conversationIsActive() && !addressed) {
        setState("idle");
        return;
      }

      if (speaking) {
        setState("interrupted");
        stopCurrentAudio();
      }

      activateConversation();
      busyGenerating = true;
      setState("thinking");
      preferredLanguage = inferLanguage(text);

      const turn = await window.akCompanion.voiceTurn({
        content: text,
        preferred_language: preferredLanguage,
        use_company_brain: true,
      });

      const answer = String(turn.response_text || "").trim();
      if (!answer || containsInternalText(answer)) {
        busyGenerating = false;
        setState("idle");
        return;
      }

      showBubble(answer);
      busyGenerating = false;

      if (turn.audio_base64) await playBase64(String(turn.audio_base64));

      activateConversation();
      if (!busyGenerating) setState("listening");
    } catch (error) {
      busyGenerating = false;
      setState("idle");
      const message = safeError(error);
      if (!containsInternalText(message)) showBubble(message, 4200);
    }
  }

  async function finishUtterance() {
    if (!recorder || recorder.state === "inactive") return;
    const active = recorder;
    recorder = null;

    const blob = await new Promise((resolve) => {
      active.addEventListener(
        "stop",
        () => resolve(new Blob(chunks, { type: active.mimeType || "audio/webm" })),
        { once: true },
      );
      active.stop();
    });

    chunks = [];
    utteranceStartedAt = 0;
    lastLoudAt = 0;
    void handleUtterance(blob);
  }

  function beginUtterance() {
    if (!stream || busyGenerating || recorder) return;
    if (speaking) {
      setState("interrupted");
      stopCurrentAudio();
    }

    const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
      ? "audio/webm;codecs=opus"
      : "audio/webm";

    chunks = [];
    recorder = new MediaRecorder(stream, { mimeType: mime });
    recorder.ondataavailable = (event) => {
      if (event.data.size) chunks.push(event.data);
    };
    recorder.start(180);
    utteranceStartedAt = Date.now();
    lastLoudAt = Date.now();
    setState("listening");
  }

  function monitorVoice() {
    if (!analyser || !stream || stream.getTracks().every((track) => track.readyState !== "live")) return;

    const data = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(data);
    let sum = 0;
    for (const sample of data) sum += sample * sample;
    const rms = Math.sqrt(sum / Math.max(1, data.length));

    if (!recorder && !busyGenerating && !speaking) {
      noiseFloor = Math.max(0.003, Math.min(0.02, noiseFloor * 0.985 + rms * 0.015));
    }

    const threshold = Math.max(0.022, noiseFloor * 3.2);
    const loud = rms > threshold;

    if (speaking) {
      loudFrames = loud && rms > threshold * 1.9 ? loudFrames + 1 : 0;
      if (loudFrames >= 8) {
        loudFrames = 0;
        beginUtterance();
      }
      return;
    }

    if (busyGenerating) return;

    if (!recorder) {
      loudFrames = loud ? loudFrames + 1 : 0;
      if (loudFrames >= 4) {
        loudFrames = 0;
        beginUtterance();
      }
      return;
    }

    if (loud) lastLoudAt = Date.now();

    const elapsed = Date.now() - utteranceStartedAt;
    const silentFor = Date.now() - lastLoudAt;
    if ((elapsed > 650 && silentFor > 1050) || elapsed > 16_000) void finishUtterance();
  }

  async function startMicrophone() {
    if (stream || !snapshot?.paired || snapshot?.status !== "online") return;

    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      });

      audioContext = new AudioContext();
      const source = audioContext.createMediaStreamSource(stream);
      analyser = audioContext.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.12;
      source.connect(analyser);

      if (monitorTimer) clearInterval(monitorTimer);
      monitorTimer = setInterval(monitorVoice, 50);
      setState("idle");
    } catch {
      setState("idle");
      showBubble("Windows microphone access is needed for voice activation.", 5200);
    }
  }

  function stopMicrophone() {
    if (monitorTimer) clearInterval(monitorTimer);
    monitorTimer = null;

    if (recorder && recorder.state !== "inactive") {
      try { recorder.stop(); } catch {}
    }

    recorder = null;
    chunks = [];
    stream?.getTracks().forEach((track) => track.stop());
    stream = null;
    analyser = null;

    if (audioContext) {
      void audioContext.close().catch(() => {});
      audioContext = null;
    }

    stopCurrentAudio();
    conversationActiveUntil = 0;
    setState("idle");
  }

  async function refreshProfile() {
    try {
      applyProfile(await window.akCompanion.voiceProfile());
    } catch {}
  }

  async function applySnapshot(next) {
    snapshot = next || {};
    if (snapshot.paired && snapshot.status === "online") {
      await refreshProfile();
      await refreshRiggedModel();
      await startMicrophone();
    } else {
      stopMicrophone();
      await refreshRiggedModel();
    }
  }

  window.akCompanion.onSnapshot((next) => void applySnapshot(next));

  window.akCompanion.getSnapshot()
    .then((initial) => applySnapshot(initial))
    .catch(() => {
      setState("idle");
      void refreshRiggedModel(true);
    });

  if (typeof window.akCompanion.onAvatarModelChanged === "function") {
    window.akCompanion.onAvatarModelChanged(() => {
      lastModelSha = "";
      void refreshRiggedModel(true);
    });
  }

  setInterval(() => {
    if (snapshot?.paired && snapshot?.status === "online") void refreshProfile();
  }, 12_000);

  window.addEventListener("beforeunload", stopMicrophone);
  void refreshRiggedModel(true);
})();
