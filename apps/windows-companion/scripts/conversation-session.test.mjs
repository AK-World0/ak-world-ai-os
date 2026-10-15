import assert from "node:assert/strict";
import test from "node:test";
import { ConversationSession, briefingSummary, localDay } from "../src/renderer/conversation-session.mjs";

test("a late first response cannot replace a newer accepted owner command", async () => {
  const session = new ConversationSession();
  let finish;
  const oldReply = new Promise(resolve => { finish = resolve; });
  const old = session.begin();
  const playback = [];
  const pending = oldReply.then(text => { if (session.current(old)) playback.push(text); });
  const current = session.begin();
  assert.equal(session.current(current), true);
  finish("stale answer"); await pending;
  assert.deepEqual(playback, []);
});
test("Stop revokes current and prefetched speech; resuming cannot revive it", () => {
  const session = new ConversationSession(); const ticket = session.begin();
  session.cancel(); assert.equal(session.current(ticket), false);
  session.begin(); assert.equal(session.current(ticket), false);
});
test("briefing uses verified records in selected language and rejects malformed records", () => {
  const data = { meetings: [{}], jobs: [{status: "queued"}], approvals: [{}, {}], unread: [{unread_count: 3}], text: "backend English" };
  assert.match(briefingSummary(data, "roman_ur"), /2 approvals/);
  assert.doesNotMatch(briefingSummary(data, "roman_ur"), /backend English/);
  assert.match(briefingSummary(data, "en"), /3 unread mirrored messages/);
  assert.equal(briefingSummary({ jobs: [] }, "en"), "");
  assert.equal(localDay(new Date(2026, 9, 10, 0, 1)), "2026-10-10");
});
