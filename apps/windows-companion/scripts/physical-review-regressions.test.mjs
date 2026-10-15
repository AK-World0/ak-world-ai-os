import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import { officeState } from "../src/renderer/office-state.mjs";
import { cameraDistanceForBounds } from "../src/renderer/avatar-framing.mjs";
test("actual office renderer uses the saved identity field and real roster without throwing", () => {
  const source = fs.readFileSync(new URL("../src/renderer/dashboard.js", import.meta.url), "utf8");
  const start = source.indexOf("  function renderAgentTown(");
  const end = source.indexOf("  function renderVerifiedAgents(", start);
  assert.ok(start > 0 && end > start);
  const element = tag => ({tag, children: [], dataset: {}, classList: {add() {}},
    setAttribute() {}, append(...items) {this.children.push(...items);}, replaceChildren() {this.children = [];}});
  const room = element("section");
  const context = {officeState, document: {createElement: element}, q: id =>
    id === "agent-town" ? room : id === "agent-name" ? {value: "Astra"} : null};
  vm.runInNewContext(source.slice(start, end) + "\nthis.renderOffice = renderAgentTown;", context);
  context.renderOffice([{id:"a1", name:"Verified analyst", active:true, status:"available"}], []);
  assert.equal(room.children.length, 2);
  assert.match(room.children[0].textContent, /Astra/);
  context.renderOffice([], []);
  assert.match(room.children[0].textContent, /No registered specialist/);
});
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
