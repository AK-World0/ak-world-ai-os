import assert from "node:assert/strict";
import test from "node:test";
import { requiredSmokeMarkers, smokeFailure } from "./smoke-contract.mjs";

test("Fatal avatar error cannot yield a green smoke even with zero Electron exit", () => {
  const partial = requiredSmokeMarkers.slice(0, 3).join("\n") + "\nAK_RUNTIME_FATAL Error: textures missing";
  assert.match(smokeFailure(0, null, partial), /Fatal runtime/);
});
test("Both human presets and final completion must be verified", () => {
  assert.match(smokeFailure(0, null, requiredSmokeMarkers.slice(0, 4).join("\n")), /MALE/);
  assert.equal(smokeFailure(0, null, requiredSmokeMarkers.join("\n")), "");
  assert.ok(smokeFailure(1, null, requiredSmokeMarkers.join("\n")));
});
