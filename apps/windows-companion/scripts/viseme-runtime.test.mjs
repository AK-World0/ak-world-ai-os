import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";

// Evaluate the actual runtime methods without constructing a WebGL renderer.
const source = fs.readFileSync(new URL("../src/renderer/avatar-runtime.js", import.meta.url), "utf8")
  .replace(/^import .*;\r?\n/gm, "")
  .replace("export class HumanAvatarRuntime", "class HumanAvatarRuntime");
const context = vm.createContext({ THREE: {} });
vm.runInContext(source + "\nthis.Runtime = HumanAvatarRuntime;", context);

test("audio cues and Stop update real expression bindings before any animation frame", () => {
  const runtime = Object.create(context.Runtime.prototype);
  const values = new Map();
  let updates = 0;
  runtime.vrm = { expressionManager: {
    setValue: (name, value) => values.set(name, value),
    update: () => { updates += 1; },
  } };
  const cue = { aa: 0.95, ih: 0.2 };
  runtime.setSpeechViseme(cue);
  cue.aa = 0;
  assert.equal(values.get("aa"), 0.95);
  assert.equal(runtime.speechViseme.aa, 0.95);
  assert.equal(updates, 1);
  runtime.setSpeechViseme({ aa: NaN, ih: Infinity, ou: 4, ee: -2 });
  assert.equal(values.get("aa"), 0);
  assert.equal(values.get("ih"), 0);
  assert.equal(values.get("ou"), 1);
  assert.equal(values.get("ee"), 0);
  runtime.setSpeechViseme(null);
  assert.equal(runtime.speechViseme, null);
  assert.ok([...values.values()].every(value => value === 0));
  assert.equal(updates, 3);
});
