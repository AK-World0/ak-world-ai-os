(() => {
  const stage = document.getElementById("avatar-stage");
  const bubble = document.getElementById("speech-bubble");
  const speechText = document.getElementById("speech-text");
  const avatar = document.getElementById("executive-avatar");
  if (!stage || !bubble || !speechText || !avatar || !window.akCompanion) return;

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
  let currentAudioFinish = null;
  let bubbleTimer = null;
  let conversationActiveUntil = 0;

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
    const value =
      error instanceof Error
        ? error.message
        : String(error || "Voice connection problem.");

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
    const romanUrduWords = [
      "mujhe","mera","meri","mere","kya","kia","kaise","kase","batao","bata",
      "karna","karo","hai","hain","ho","nahi","nahin","acha","theek","thik",
      "aap","ap","ham","hum","ka","ki","ke","ko","se"
    ];

    const matches = romanUrduWords.reduce(
      (count, word) =>
        count + (new RegExp(`\\b${word}\\b`, "i").test(lower) ? 1 : 0),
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

    const scale = Math.max(
      55,
      Math.min(180, Number(profile.avatar_scale || 100)),
    );

    avatar.style.setProperty("--owner-avatar-scale", String(scale / 100));
  }

  function blobBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () =>
        resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });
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
        resolve();
      };

      const audio = new Audio(`data:audio/mpeg;base64,${value}`);
      currentAudio = audio;
      currentAudioFinish = finish;
      speaking = true;
      setState("speaking");
      audio.onended = finish;
      audio.onerror = finish;
      audio.play().catch(finish);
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
      const fallbackCode =
        preferredLanguage === "en" ? "ur-IN" : "en-US";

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

      if (turn.audio_base64) {
        await playBase64(String(turn.audio_base64));
      }

      activateConversation();

      if (!busyGenerating) {
        setState("listening");
      }
    } catch (error) {
      busyGenerating = false;
      setState("error");

      const message = safeError(error);
      if (!containsInternalText(message)) {
        showBubble(message, 4200);
      }

      setTimeout(
        () =>
          setState(
            conversationIsActive() ? "listening" : "idle",
          ),
        1600,
      );
    }
  }

  async function finishUtterance() {
    if (!recorder || recorder.state === "inactive") return;

    const active = recorder;
    recorder = null;

    const blob = await new Promise((resolve) => {
      active.addEventListener(
        "stop",
        () => {
          resolve(
            new Blob(
              chunks,
              { type: active.mimeType || "audio/webm" },
            ),
          );
        },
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
      stopCurrentAudio();
    }

    const mime =
      MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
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
    if (
      !analyser ||
      !stream ||
      stream.getTracks().every((track) => track.readyState !== "live")
    ) {
      return;
    }

    const data = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(data);

    let sum = 0;
    for (const sample of data) sum += sample * sample;

    const rms = Math.sqrt(
      sum / Math.max(1, data.length),
    );

    if (!recorder && !busyGenerating && !speaking) {
      noiseFloor = Math.max(
        0.003,
        Math.min(
          0.02,
          noiseFloor * 0.985 + rms * 0.015,
        ),
      );
    }

    const threshold = Math.max(
      0.022,
      noiseFloor * 3.2,
    );

    const loud = rms > threshold;

    if (speaking) {
      loudFrames =
        loud && rms > threshold * 1.7
          ? loudFrames + 1
          : 0;

      if (loudFrames >= 7) {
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

    if (loud) {
      lastLoudAt = Date.now();
    }

    const elapsed =
      Date.now() - utteranceStartedAt;

    const silentFor =
      Date.now() - lastLoudAt;

    if (
      (elapsed > 650 && silentFor > 1050) ||
      elapsed > 16_000
    ) {
      void finishUtterance();
    }
  }

  async function startMicrophone() {
    if (
      stream ||
      !snapshot?.paired ||
      snapshot?.status !== "online"
    ) {
      return;
    }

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

      const source =
        audioContext.createMediaStreamSource(stream);

      analyser = audioContext.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.12;

      source.connect(analyser);

      if (monitorTimer) {
        clearInterval(monitorTimer);
      }

      monitorTimer =
        setInterval(monitorVoice, 50);

      setState("idle");
    } catch {
      setState("error");
      showBubble(
        "Windows microphone access is needed for voice activation.",
        5200,
      );
    }
  }

  function stopMicrophone() {
    if (monitorTimer) {
      clearInterval(monitorTimer);
    }

    monitorTimer = null;

    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch {}
    }

    recorder = null;
    chunks = [];

    stream?.getTracks()
      .forEach((track) => track.stop());

    stream = null;
    analyser = null;

    if (audioContext) {
      void audioContext.close()
        .catch(() => {});
      audioContext = null;
    }

    stopCurrentAudio();
    conversationActiveUntil = 0;
    setState("idle");
  }

  async function refreshProfile() {
    try {
      const next =
        await window.akCompanion.voiceProfile();

      applyProfile(next);
    } catch {}
  }

  async function applySnapshot(next) {
    snapshot = next || {};

    if (
      snapshot.paired &&
      snapshot.status === "online"
    ) {
      await refreshProfile();
      await startMicrophone();
    } else {
      stopMicrophone();
    }
  }

  if (
    typeof window.akCompanion.onAvatarMotion === "function"
  ) {
    window.akCompanion.onAvatarMotion(() => {
      stage.dataset.motion = "idle";
    });
  }

  window.akCompanion.onSnapshot(
    (next) => void applySnapshot(next),
  );

  window.akCompanion.getSnapshot()
    .then((initial) => applySnapshot(initial))
    .catch(() => setState("error"));

  setInterval(() => {
    if (
      snapshot?.paired &&
      snapshot?.status === "online"
    ) {
      void refreshProfile();
    }
  }, 12_000);

  window.addEventListener(
    "beforeunload",
    stopMicrophone,
  );
})();
