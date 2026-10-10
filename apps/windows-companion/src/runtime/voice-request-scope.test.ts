import assert from "node:assert/strict";
import test from "node:test";
import { VoiceRequestScope } from "./voice-request-scope";

test("owner interruption aborts reply/prefetch but preserves captured transcription and other renderer", () => {
  const scope = new VoiceRequestScope();
  const turn = scope.begin(1, "turn"), audio = scope.begin(1, "synthesize"), stt = scope.begin(1, "transcribe"), other = scope.begin(2, "synthesize");
  scope.cancelReply(1);
  assert.equal(turn.signal.aborted, true); assert.equal(audio.signal.aborted, true);
  assert.equal(stt.signal.aborted, false); assert.equal(other.signal.aborted, false);
  scope.cancelAll(); assert.equal(stt.signal.aborted, true); assert.equal(other.signal.aborted, true);
});
test("finishing revoked request cannot remove replacement cancellation handle", () => {
  const scope = new VoiceRequestScope(); const old = scope.begin(1, "turn");
  const current = scope.begin(1, "turn"); old.finish(); scope.cancelReply(1);
  assert.equal(old.signal.aborted, true); assert.equal(current.signal.aborted, true);
});
