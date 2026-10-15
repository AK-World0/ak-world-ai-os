import test from "node:test";
import assert from "node:assert/strict";
import { StreamingCapture } from "../src/renderer/streaming-capture.mjs";
import { mouthTrack } from "../src/renderer/viseme-track.mjs";

test("PCM frames reach transport before utterance finishes, in capture order", async () => {
  const sent = []; let open;
  const api = {voiceStreamStart: (_, token) => new Promise(resolve => { open = () => resolve(token); }),
    voiceStreamPush: async (_, pcm) => sent.push([...pcm]), voiceStreamFinish: async () => "owner words",
    voiceStreamCancel: async () => {}};
  const capture = new StreamingCapture(api, "ur-IN");
  const frame = new Uint8Array([1, 2]); capture.push(frame); frame[0] = 9;
  capture.push(new Uint8Array([3, 4])); open();
  await capture.chain;
  assert.deepEqual(sent, [[1, 2], [3, 4]]);
  assert.equal(await capture.finish(), "owner words");
});
test("Stop during authentication drops queued PCM and cancels only its stream token", async () => {
  let open; const pushed = []; const cancelled = [];
  const capture = new StreamingCapture({voiceStreamStart: () => new Promise(r => { open = r; }),
    voiceStreamPush: async (...v) => pushed.push(v), voiceStreamFinish: async () => "stale",
    voiceStreamCancel: async token => cancelled.push(token)}, "en-US");
  capture.push(new Uint8Array([0, 0])); capture.cancel(); open(capture.token);
  assert.equal(await capture.finish(), null); assert.equal(pushed.length, 0);
  assert.deepEqual(cancelled, [capture.token]);
});
test("stream failure requests explicit relay fallback; over-budget capture sends no more frames", async () => {
  const capture = new StreamingCapture({voiceStreamStart: async () => {throw Error("offline");},
    voiceStreamCancel: async () => {}}, "en-US");
  assert.equal(await capture.finish(), null);
  const another = new StreamingCapture({voiceStreamStart: async () => "token", voiceStreamCancel: async () => {}}, "en-US");
  another.push(new Uint8Array(512002)); assert.equal(another.cancelled, true);
});
test("audio clock selects phonetic cues; silence, seek and end do not invent mouth shapes", () => {
  const track = mouthTrack({available:true, source:"rhubarb_phonetic_audio", mouth_cues:[
    {start:0,end:.1,value:"X"}, {start:.1,end:.3,value:"D"}, {start:.3,end:.4,value:"A"}]});
  assert.deepEqual(track(.05), {}); assert.equal(track(.2).aa, .95);
  assert.equal(track(.35).aa, 0); assert.deepEqual(track(8), {});
  assert.equal(track(.15).aa, .95);
  assert.equal(mouthTrack({available:false}), null);
  assert.equal(mouthTrack({available:true,source:"rhubarb_phonetic_audio",mouth_cues:[{start:0,end:NaN,value:"D"}]}), null);
});

const { streamPlayback } = await import("../src/renderer/streaming-playback.mjs");
test("streaming output plays first audio before provider completion and prefetches only one block", async () => {
  const events = []; let count = 0;
  const api = {voiceTTSStart: async () => {}, voiceTTSCancel: async () => events.push("cancel"),
    voiceTTSNext: async () => {events.push("pull");return ++count <= 2 ? {type:"audio",audio_base64:String(count)} : {type:"done"};}};
  const handled = await streamPlayback(api, "owner reply", "en", async packet => {
    events.push("play" + packet.audio_base64);
  }, () => true);
  assert.equal(handled,true);
  assert.deepEqual(events,["pull","pull","play1","pull","play2","cancel"]);
});
test("streaming output falls back only before any speech and never duplicates partially spoken reply", async () => {
  const api = {voiceTTSStart: async () => {throw Error("not ready");}, voiceTTSCancel:async () => {}};
  assert.equal(await streamPlayback(api,"reply","en",async () => {},() => true),false);
  let pulls=0; let plays=0;
  const partial = {voiceTTSStart:async () => {},voiceTTSCancel:async () => {},voiceTTSNext:async () => {
    if(++pulls===1)return {type:"audio",audio_base64:"first"};throw Error("provider disconnected");
  }};
  await assert.rejects(streamPlayback(partial,"reply","en",async () => {plays++;},() => true));
  assert.equal(plays,1);
});
test("output Stop between blocks cancels token and does not speak prefetched audio", async () => {
  let current=true,played=0;
  const api={voiceTTSStart:async () => {},voiceTTSCancel:async () => {},
    voiceTTSNext:async () => ({type:"audio",audio_base64:"speech"})};
  assert.equal(await streamPlayback(api,"reply","en",async () => {played++;current=false;},() => current),true);
  assert.equal(played,1);
});

test("revoked microphone or synthesis authorization cannot trigger legacy voice fallback", async () => {
  const capture = new StreamingCapture({voiceStreamStart:async () => {throw Error("Streaming microphone authorization rejected.");},
    voiceStreamCancel:async () => {}}, "ur-IN");
  assert.equal(await capture.finish(), "");
  await assert.rejects(streamPlayback({voiceTTSStart:async () => {throw Error("Streaming synthesis authorization rejected.");},
    voiceTTSCancel:async () => {}},"reply","ur",async () => {},() => true), /authorization rejected/);
});
