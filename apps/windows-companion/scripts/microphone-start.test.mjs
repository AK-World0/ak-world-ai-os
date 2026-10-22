import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import { startupDeadline, connectCaptureAnalyser } from "../src/renderer/media-startup.mjs";

const source = fs.readFileSync(new URL("../src/renderer/avatar.js", import.meta.url), "utf8");
const start = source.indexOf("  async function startMicrophone() {");
const end = source.indexOf("  function stopMicrophone() {", start);
assert.ok(start > 0 && end > start);
function fixture() {
  let resolveCapture; const capture = new Promise(r => { resolveCapture = r; });
  const events = []; let stopped = 0;
  const stream = {getTracks: () => [{stop: () => {stopped++;}}]};
  class AudioContext {
    state = "suspended";
    async resume() { events.push("resume"); this.state = "running"; }
    createMediaStreamSource() {return {connect() {}};}
    createAnalyser() {return {connect() {}};}
    createGain() {return {gain: {value: 1}, connect() {}};}
    destination = {};
  }
  const context = {
    startupDeadline, connectCaptureAnalyser,
    microphoneEpoch: 0, microphoneStarting: false, stream: null, audioContext: null, analyser: null,
    snapshot: {paired: true}, localSettings: {agent_enabled: true, mic_muted: false, emergency_stop: false},
    navigator: {mediaDevices: {getUserMedia: () => capture}}, AudioContext,
    window: {akCompanion: {voiceCapabilities: async () => ({streaming_asr: false, streaming_tts: false})}},
    streamingASR: false, streamingTTS: false, recorder: null, chunks: [], monitorTimer: null,
    armBufferedRecorder: () => events.push("arm"), clearInterval() {}, setInterval: () => 1,
    monitorVoice() {}, setState() {}, human: {status() {}}, voiceDiagnostic() {}, showBubble() {}, safeError: String,
    stopMicrophone() { context.microphoneEpoch++; context.microphoneStarting = false; context.stream = null; },
  };
  // The worklet branch is not executed; import.meta URL is replaced for VM parsing.
  vm.runInNewContext(source.slice(start, end).replaceAll("import.meta.url", '"file:///avatar.js"') + "\nthis.start = startMicrophone;", context);
  return {context, events, release: () => resolveCapture(stream), stopped: () => stopped};
}
test("actual microphone startup resumes processing before arming VAD/recorder", async () => {
  const f = fixture(); const pending = f.context.start();
  f.release(); await pending;
  assert.deepEqual(f.events, ["resume", "arm"]);
  assert.equal(f.context.microphoneStarting, false);
});
test("Stop during permission prompt discards late capture without starting processing", async () => {
  const f = fixture(); const pending = f.context.start();
  f.context.localSettings.emergency_stop = true; f.context.stopMicrophone();
  f.release(); await pending;
  assert.equal(f.stopped(), 1); assert.deepEqual(f.events, []);
  assert.equal(f.context.stream, null);
});
test("repeated status updates cannot open concurrent microphone sessions", async () => {
  const f = fixture(); const first = f.context.start();
  await f.context.start(); f.release(); await first;
  assert.deepEqual(f.events, ["resume", "arm"]);
});
