import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { ConversationSession } from "../src/renderer/conversation-session.mjs";

// Run the actual renderer turn function; hardware/cloud boundaries are mocked.
const source = readFileSync(new URL("../src/renderer/avatar.js", import.meta.url), "utf8");
const start = source.indexOf("  async function handleUtterance(");
const end = source.indexOf("  // Entire WebM", start);
assert.ok(start >= 0 && end > start);
function deferred() { let resolve; const promise = new Promise(r => { resolve = r; }); return {promise, resolve}; }
function fixture() {
  const first = deferred(), second = deferred(), started = [], spoken = [], events = [];
  const context = {
    busyGenerating: false, speaking: false, transcribing: true, speechEpoch: 0,
    localSettings: { agent_enabled: true, emergency_stop: false, mic_muted: false },
    snapshot: {paired: true}, conversation: new ConversationSession(),
    human: {status() {}}, voiceDiagnostic(code) { events.push(code); }, setState() {}, preferredLanguage: "en",
    transcribe: async blob => blob.text, retryMisheardWakeName: async text => text,
    hasWakeName: text => text.startsWith("Astra"), conversationIsActive: () => false,
    activateConversation() {}, inferLanguage: () => "en", containsInternalText: () => false,
    handleLocalCompanionControl: async () => false,
    safeError: String, showBubble() {},
    speakText: async text => { spoken.push(text); },
    window: {akCompanion: {voiceTurn: payload => {
      started.push(payload.content); return started.length === 1 ? first.promise : second.promise;
    }}},
  };
  context.stopCurrentAudio = () => { context.speechEpoch++; context.conversation.cancel(); context.busyGenerating = false; };
  vm.runInNewContext(source.slice(start, end) + "\nglobalThis.turn = handleUtterance;", context);
  return {context, first, second, started, spoken, events};
}
const tick = () => new Promise(resolve => setImmediate(resolve));

test("actual turn releases capture before cloud answer, accepts interruption and drops late answer", async () => {
  const f = fixture(); let released = 0;
  const one = f.context.turn({size: 1000, text: "Astra first request"}, () => { released++; f.context.transcribing = false; });
  await tick(); assert.equal(released, 1); assert.equal(f.context.busyGenerating, true);
  const two = f.context.turn({size: 1000, text: "Astra new request"}, () => { released++; });
  await tick(); assert.equal(f.started.length, 2);
  f.second.resolve({response_text: "new answer"}); await two;
  f.first.resolve({response_text: "old answer"}); await one;
  assert.deepEqual(f.spoken, ["new answer"]);
});
test("ambient transcript does not invalidate an accepted pending request", async () => {
  const f = fixture();
  const one = f.context.turn({size: 1000, text: "Astra report"}, () => {});
  await tick();
  await f.context.turn({size: 1000, text: "ambient room conversation"}, () => {});
  assert.equal(f.started.length, 1); assert.equal(f.context.busyGenerating, true);
  f.first.resolve({response_text: "verified answer"}); await one;
  assert.deepEqual(f.spoken, ["verified answer"]);
});
test("Emergency Stop rejects the in-flight renderer response before playback", async () => {
  const f = fixture(); const one = f.context.turn({size: 1000, text: "Astra report"}, () => {});
  await tick(); f.context.localSettings.emergency_stop = true; f.context.stopCurrentAudio();
  f.first.resolve({response_text: "late answer"}); await one;
  assert.deepEqual(f.spoken, []);
  assert.ok(f.events.includes("voice-session-cancelled"));
});

test("Stop while streaming finalization is pending suppresses batch audio re-upload", async () => {
  const f = fixture(); const stream = deferred(); let uploads=0;
  f.context.transcribe=async () => {uploads++;return "Astra report";};
  const turn=f.context.turn({size:1000},()=>{},stream.promise);
  f.context.localSettings.emergency_stop=true;f.context.stopCurrentAudio();
  stream.resolve(null);await turn;
  assert.equal(uploads,0);assert.equal(f.started.length,0);
  assert.ok(f.events.includes("voice-session-cancelled"));
});

