import assert from "node:assert/strict";
import test from "node:test";
import { officeState } from "../src/renderer/office-state.mjs";
import { cameraDistanceForBounds } from "../src/renderer/avatar-framing.mjs";
test("office does not animate working from a role label or an unrelated job", () => {
  const agent = {id: "a1", active: true, status: "working"};
  assert.equal(officeState(agent).mode, "unknown");
  assert.equal(officeState(agent, [{owner_id: "other", owner_type: "ai_employee", status: "running"}]).mode, "unknown");
  assert.equal(officeState(agent, [{owner_id: "a1", owner_type: "project", status: "running"}]).mode, "unknown");
  const jobs = [{id: "j1", name: "Evidence review", owner_id: "a1", owner_type: "ai_employee", status: "running"}];
  assert.equal(officeState(agent, jobs).mode, "working");
  assert.equal(officeState(agent, [{...jobs[0], status: "completed"}]).mode, "unknown");
  assert.equal(officeState({...agent, active: false}, jobs).mode, "inactive");
});
test("framing keeps head, feet and broad gestures within the frustum at all supported scales", () => {
  for (const scale of [.2, .45, 1, 1.8]) for (const aspect of [.45, .6, 1.7]) {
    const width = 2.1 * scale, height = 2.55 * scale, depth = .6 * scale;
    const distance = cameraDistanceForBounds(width, height, depth, 26, aspect);
    const halfHeight = (distance - depth / 2) * Math.tan(26 * Math.PI / 360);
    assert.ok(halfHeight > height / 2);
    assert.ok(halfHeight * aspect > width / 2);
  }
});
