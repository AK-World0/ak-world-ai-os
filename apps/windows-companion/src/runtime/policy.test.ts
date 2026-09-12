import assert from "node:assert/strict";
import test from "node:test";
import path from "node:path";
import { isAllowedPath, knownWindowsApp } from "./policy";

test("path policy allows descendants and blocks sibling escapes", () => {
  const root = path.resolve("C:\\Users\\Owner\\Documents");
  assert.equal(isAllowedPath(path.join(root, "report.txt"), [root]), true);
  assert.equal(isAllowedPath(path.resolve(root, "..", "Secrets", "key.txt"), [root]), false);
});

test("app policy only permits known aliases", () => {
  assert.equal(knownWindowsApp("notepad").exe, "notepad.exe");
  assert.throws(() => knownWindowsApp("cmd"));
});
