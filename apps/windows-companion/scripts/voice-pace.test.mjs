import assert from "node:assert/strict";
import test from "node:test";
import { playbackRateForVoice } from "../src/renderer/voice-pace.mjs";
test("existing Chirp voices honor saved playback pace without double-speeding other voices", () => {
  assert.equal(playbackRateForVoice({speaking_rate:1.15}),1.15);
  assert.equal(playbackRateForVoice({voice_name:"ur-IN-Chirp3-HD-Achird",speaking_rate:.92}),.92);
  assert.equal(playbackRateForVoice({voice_name:"ur-IN-Wavenet-B",speaking_rate:1.15}),1);
  assert.equal(playbackRateForVoice({speaking_rate:Infinity}),1);
  assert.equal(playbackRateForVoice({speaking_rate:99}),1.35);
});
