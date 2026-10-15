import { spawn } from "node:child_process";
import { createRequire } from "node:module";
import { smokeFailure } from "./smoke-contract.mjs";

const require = createRequire(import.meta.url);
const env = { ...process.env };
delete env.ELECTRON_RUN_AS_NODE;
const child = spawn(require("electron"), [".", "--ak-smoke-test"], { env, stdio: ["ignore", "pipe", "pipe"] });
let output = "";
const timer = setTimeout(() => child.kill(), 120000);
for (const stream of [child.stdout, child.stderr]) {
  stream.on("data", data => {
    output += data.toString();
    process.stdout.write(data);
  });
}
child.once("error", error => {
  clearTimeout(timer);
  console.error(error);
  process.exitCode = 1;
});
child.once("close", (code, signal) => {
  clearTimeout(timer);
  const failure = smokeFailure(code, signal, output);
  if (failure) {
    console.error("AK_SMOKE_EVIDENCE_FAILED", failure);
    process.exitCode = 1;
  }
});
