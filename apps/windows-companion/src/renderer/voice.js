(() => {
  const root = document.getElementById("ak-voice-companion");
  if (!root || !window.akCompanion) return;
  const avatar = root.querySelector(".voice-avatar");
  const button = root.querySelector("#ak-voice-record");
  const language = root.querySelector("#ak-voice-language");
  const transcript = root.querySelector("#ak-voice-transcript");
  const reply = root.querySelector("#ak-voice-reply");
  const error = root.querySelector("#ak-voice-error");
  let recorder = null;
  let stream = null;
  let chunks = [];
  let state = "idle";

  function setState(next) {
    state = next;
    avatar.className = `voice-avatar ${next}`;
    button.textContent = next === "listening" ? "Stop & send" : next === "thinking" ? "Thinking…" : next === "speaking" ? "Speaking…" : "Talk to Companion";
    button.disabled = next === "thinking" || next === "speaking";
  }
  function preferred() { return language.value; }
  function speechCode() { return ({en:"en-US",roman_ur:"ur-IN",ur:"ur-IN",hi:"hi-IN"})[preferred()] || "en-US"; }
  function blobBase64(blob) { return new Promise((resolve,reject)=>{ const r=new FileReader(); r.onload=()=>resolve(String(r.result).split(",")[1]||""); r.onerror=()=>reject(r.error); r.readAsDataURL(blob); }); }
  function playBase64(value) {
    if (!value) return Promise.resolve();
    return new Promise((resolve,reject)=>{ const audio=new Audio(`data:audio/mpeg;base64,${value}`); audio.onended=resolve; audio.onerror=reject; audio.play().catch(reject); });
  }

  async function stopAndSend() {
    if (!recorder) return;
    const stopped = new Promise((resolve)=>recorder.addEventListener("stop", resolve, {once:true}));
    recorder.stop(); stream?.getTracks().forEach(t=>t.stop()); await stopped;
    const blob = new Blob(chunks, {type: recorder.mimeType || "audio/webm"});
    recorder=null; stream=null; chunks=[]; setState("thinking"); error.textContent="";
    try {
      const audio_base64 = await blobBase64(blob);
      const stt = await window.akCompanion.voiceTranscribe({audio_base64,encoding:"WEBM_OPUS",sample_rate_hertz:0,language_code:speechCode()});
      const text=String(stt.transcript||"").trim(); transcript.textContent=text || "No speech detected.";
      if (!text) { setState("idle"); return; }
      const turn=await window.akCompanion.voiceTurn({content:text,preferred_language:preferred(),use_company_brain:true});
      reply.textContent=String(turn.response_text||"");
      if (turn.audio_base64) { setState("speaking"); await playBase64(String(turn.audio_base64)); }
      setState("idle");
    } catch (e) { error.textContent=e instanceof Error?e.message:String(e); setState("idle"); }
  }

  button.addEventListener("click", async()=>{
    if (state === "listening") return stopAndSend();
    try {
      error.textContent="";
      stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true},video:false});
      const mime=MediaRecorder.isTypeSupported("audio/webm;codecs=opus")?"audio/webm;codecs=opus":"audio/webm";
      recorder=new MediaRecorder(stream,{mimeType:mime}); chunks=[];
      recorder.ondataavailable=(e)=>{ if(e.data.size) chunks.push(e.data); };
      recorder.start(); setState("listening");
    } catch(e) { error.textContent="Microphone permission is required for a user-started voice turn."; setState("idle"); }
  });
  language.addEventListener("change",()=>{ void window.akCompanion.voiceProfileUpdate({assistant_name:"Executive Companion",preferred_language:preferred(),use_company_brain:true}).catch(()=>{}); });
  void window.akCompanion.voiceProfile().then(p=>{ if(p && p.preferred_language) language.value=String(p.preferred_language); }).catch(()=>{});
})();
