import assert from "node:assert/strict";
import test from "node:test";
import { CommandExecutionGate } from "./execution-gate";

test("Emergency Stop revokes queued and leased commands, including after resume", () => {
  const gate = new CommandExecutionGate();
  const queued = gate.ticket();
  assert.equal(gate.allows(queued), true);
  gate.setStopped(true);
  assert.equal(gate.allows(queued), false);
  assert.equal(gate.ticket(), null);
  gate.setStopped(false);
  assert.equal(gate.allows(queued), false);
  assert.equal(gate.allows(gate.ticket()), true);
});

test("Repeated settings synchronization preserves current execution tickets", () => {
  const gate = new CommandExecutionGate();
  const active = gate.ticket();
  gate.setStopped(false);
  assert.equal(gate.allows(active), true);
  gate.setStopped(true);
  gate.setStopped(true);
  assert.equal(gate.allows(active), false);
});
