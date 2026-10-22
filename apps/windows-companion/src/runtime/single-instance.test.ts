import assert from "node:assert/strict";
import test from "node:test";
import { claimCompanionInstance } from "./single-instance";

test("losing launch quits without registering another session or revealing a new dashboard", () => {
  let quit = 0, registered = 0, revealed = 0;
  assert.equal(claimCompanionInstance({requestSingleInstanceLock: () => false,
    quit: () => {quit++;}, on: () => {registered++;}}, () => {revealed++;}), false);
  assert.equal(quit, 1); assert.equal(registered, 0); assert.equal(revealed, 0);
});

test("owner keeps its session and a second launch reveals the existing dashboard only", () => {
  let listener: (() => void) | undefined;
  let revealed = 0, quit = 0;
  assert.equal(claimCompanionInstance({requestSingleInstanceLock: () => true,
    quit: () => {quit++;}, on: (event, callback) => {
      assert.equal(event, "second-instance"); listener = callback;
    }}, () => {revealed++;}), true);
  listener?.(); listener?.();
  assert.equal(revealed, 2); assert.equal(quit, 0);
});
