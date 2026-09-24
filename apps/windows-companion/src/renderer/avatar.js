(() => {
  const stage = document.getElementById("avatar-stage");
  const bubble = document.getElementById("speech-bubble");
  const speechText = document.getElementById("speech-text");
  if (!stage || !bubble || !speechText || !window.akCompanion) return;

  let snapshot = null;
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
  let startupBriefingDone = false;

  function setState(next) { stage.dataset.state = next; }

  function showBubble(text, holdMs = 7200) {
    const value = String(text || "").trim();
    if (!value) return;
    speechText.textContent = value;
    bubble.classList.add("visible");
    if (bubbleTimer) clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => bubble.classList.remove("visible"), holdMs);
  }

  function safeError(error) {
    const value = error instanceof Error ? error.message : String(error || "Voice connection problem.");
    return value.length > 180 ? `${value.slice(0, 177)}…` : value;
  }

  function speechCode(language) {
    return ({ en: "en-US", roman_ur: "ur-IN", ur: "ur-IN", hi: "hi-IN" })[language] || "en-US";
  }

  function inferLanguage(text) {
    const value = String(text || "").trim();
    if (!value) return preferredLanguage;
    if (/[\u0600-\u06ff]/u.test(value)) return "ur";
    if (/[\u0900-\u097f]/u.test(value)) return "hi";

    const lower = value.toLowerCase();
    const romanUrduWords = ["mujhe","mera","meri","mere","kya","kia","kaise","kase","batao","bata","karna","karo","hai","hain","ho","nahi","nahin","acha","theek","thik","aap","ap","ham","hum","ka","ki","ke","ko","se"];
    const matches = romanUrduWords.reduce((count, word) => count + (new RegExp(`\\b${word}\\b`, "i").test(lower) ? 1 : 0), 0);
    return matches >= 2 ? "roman_ur" : "en";
  }

  function blobBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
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

  async function updateLanguage(language) {
    if (!language || language === preferredLanguage) return;
    preferredLanguage = language;
    try {
      await window.akCompanion.voiceProfileUpdate({
        assistant_name: "Executive Companion",
        preferred_language: preferredLanguage,
        use_company_brain: true,
      });
    } catch {}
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
    busyGenerating = true;
    setState("thinking");

    try {
      const text = await transcribeUtterance(blob);
      if (!text) {
        busyGenerating = false;
        setState("listening");
        return;
      }

      await updateLanguage(inferLanguage(text));
      const turn = await window.akCompanion.voiceTurn({
        content: text,
        preferred_language: preferredLanguage,
        use_company_brain: true,
      });

      const answer = String(turn.response_text || "").trim();
      if (answer) showBubble(answer);

      busyGenerating = false;
      if (turn.audio_base64) await playBase64(String(turn.audio_base64));
      if (!busyGenerating) setState("listening");
    } catch (error) {
      busyGenerating = false;
      setState("error");
      showBubble(safeError(error), 5200);
      setTimeout(() => {
        if (!busyGenerating && !speaking) setState("listening");
      }, 1800);
    }
  }

  async function finishUtterance() {
    if (!recorder || recorder.state === "inactive") return;
    const active = recorder;
    recorder = null;

    const blob = await new Promise((resolve) => {
      active.addEventListener("stop", () => {
        resolve(new Blob(chunks, { type: active.mimeType || "audio/webm" }));
      }, { once: true });
      active.stop();
    });

    chunks = [];
    utteranceStartedAt = 0;
    lastLoudAt = 0;
    void handleUtterance(blob);
  }

  function beginUtterance() {
    if (!stream || busyGenerating || recorder) return;
    if (speaking) stopCurrentAudio();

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

    const threshold = Math.max(0.018, noiseFloor * 2.8);
    const loud = rms > threshold;

    if (speaking) {
      loudFrames = loud && rms > threshold * 1.5 ? loudFrames + 1 : 0;
      if (loudFrames >= 6) {
        loudFrames = 0;
        beginUtterance();
      }
      return;
    }

    if (busyGenerating) return;

    if (!recorder) {
      loudFrames = loud ? loudFrames + 1 : 0;
      if (loudFrames >= 3) {
        loudFrames = 0;
        beginUtterance();
      }
      return;
    }

    if (loud) lastLoudAt = Date.now();

    const elapsed = Date.now() - utteranceStartedAt;
    const silentFor = Date.now() - lastLoudAt;
    if ((elapsed > 500 && silentFor > 900) || elapsed > 16_000) void finishUtterance();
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
      analyser.smoothingTimeConstant = 0.1;
      source.connect(analyser);

      if (monitorTimer) clearInterval(monitorTimer);
      monitorTimer = setInterval(monitorVoice, 50);
      setState("listening");
    } catch {
      setState("error");
      showBubble("Windows microphone access is needed for the live Companion.", 6500);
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
    setState("idle");
  }

  async function maybeStartupBriefing() {
    if (startupBriefingDone || !snapshot?.paired || snapshot?.status !== "online" || busyGenerating || speaking) return;
    startupBriefingDone = true;

    const today = new Date().toISOString().slice(0, 10);
    const key = "ak-executive-companion-last-briefing-date";
    if (localStorage.getItem(key) === today) return;

    busyGenerating = true;
    setState("thinking");
    try {
      const turn = await window.akCompanion.voiceTurn({
        content: "Give me a concise startup executive briefing from Company Brain: overnight changes, today's priorities, important risks, pending approvals, and what the owner should focus on first. Keep it brief and practical.",
        preferred_language: preferredLanguage,
        use_company_brain: true,
      });
      localStorage.setItem(key, today);
      const answer = String(turn.response_text || "").trim();
      if (answer) showBubble(answer, 11000);
      busyGenerating = false;
      if (turn.audio_base64) await playBase64(String(turn.audio_base64));
      setState("listening");
    } catch {
      busyGenerating = false;
      setState("listening");
    }
  }

  async function applySnapshot(next) {
    snapshot = next || {};
    if (snapshot.paired && snapshot.status === "online") {
      await startMicrophone();
      setTimeout(() => void maybeStartupBriefing(), 2600);
    } else {
      stopMicrophone();
    }
  }

  if (typeof window.akCompanion.onAvatarMotion === "function") {
    window.akCompanion.onAvatarMotion((motion) => {
      stage.dataset.motion = motion === "walking" ? "walking" : "idle";
    });
  }

  window.akCompanion.onSnapshot((next) => void applySnapshot(next));

  Promise.all([
    window.akCompanion.getSnapshot(),
    window.akCompanion.voiceProfile().catch(() => ({})),
  ]).then(([initial, profile]) => {
    if (profile?.preferred_language) preferredLanguage = String(profile.preferred_language);
    return applySnapshot(initial);
  }).catch(() => setState("error"));

  window.addEventListener("beforeunload", stopMicrophone);
})();
