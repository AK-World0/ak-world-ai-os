import assert from "node:assert/strict";
import test from "node:test";
import {VoiceRecognitionPreview} from "./voice-recognition-preview.js";

test("speech is never retained without explicit one-use owner opt-in", () => {
  const p = new VoiceRecognitionPreview();
  assert.equal(p.intercept("a", true, "private phrase", false), false);
  assert.deepEqual(p.read("a", true), {status:"off"});
  p.arm("a", "Astra");
  assert.equal(p.intercept("a", true, "اس طرح calculator kholo", false), true);
  assert.equal(p.read("a", true).status, "ready");
  assert.equal(p.intercept("a", true, "second phrase", true), false);
  assert.equal(p.read("a", true).phrase, "اس طرح calculator kholo");
});
test("timeout, Stop/mute and identity change destroy the temporary preview", () => {
  let now = 0; const p = new VoiceRecognitionPreview(() => now);
  p.arm("a", "Astra"); now = 60000;
  assert.equal(p.intercept("a", true, "late", false), false);
  p.arm("a", "Astra"); assert.equal(p.read("a", false).status, "off");
  p.arm("a", "Astra"); assert.equal(p.read("b", true).status, "off");
  p.arm("a", "Astra"); p.intercept("a", true, "phrase", true);
  now += 30000; assert.equal(p.read("a", true).status, "off");
});
test("preview bounds text and strips control characters", () => {
  const p = new VoiceRecognitionPreview(); p.arm("a", "Astra");
  p.intercept("a", true, "a\n" + "b".repeat(500), true);
  assert.equal(p.read("a", true).phrase?.length, 400);
  assert.equal(p.read("a", true).phrase?.includes("\n"), false);
});
