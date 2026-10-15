import assert from "node:assert/strict";
import test from "node:test";
import { identityForConnectionTarget, requireConnectionHealth } from "./connection-target";
import type { StoredIdentity } from "./types";

const original = { apiBaseUrl: "https://staging.akworldservice.com/api/v1", deviceKey: "windows-existing",
  deviceId: 7, tenantId: 4, secretPrefix: "existing", createdAt: "2026-09-22" } as unknown as StoredIdentity;
test("connection switch round-trips all pairing fields without mutating existing identity", () => {
  const next = identityForConnectionTarget(original, "candidate");
  assert.equal(next.apiBaseUrl, "https://staging.akworldservice.com:8443/api/v1");
  assert.deepEqual(identityForConnectionTarget(next, "staging"), original);
  assert.equal(original.apiBaseUrl, "https://staging.akworldservice.com/api/v1");
  assert.equal(next.deviceKey, original.deviceKey);
});
test("renderer cannot send stored credentials to arbitrary hosts or ports", () => {
  for (const url of ["https://attacker.example/api/v1", "http://staging.akworldservice.com/api/v1",
    "https://staging.akworldservice.com:9999/api/v1", "https://staging.akworldservice.com/api/v1?redirect=x"]) {
    assert.throws(() => identityForConnectionTarget({...original, apiBaseUrl: url}, "candidate"));
  }
  assert.throws(() => identityForConnectionTarget(original, "https://attacker.example"));
});
test("candidate must identify itself and be ready before any authenticated request", () => {
  assert.throws(() => requireConnectionHealth("candidate", "ready", null));
  assert.throws(() => requireConnectionHealth("candidate", "not_ready", "3a316e3"));
  assert.doesNotThrow(() => requireConnectionHealth("candidate", "ready", "3a316e3"));
});
