import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";

const source = fs.readFileSync(new URL("../src/renderer/avatar.js", import.meta.url), "utf8");
const start = source.indexOf("  function normalizeWords(value) {");
const end = source.indexOf("  function conversationIsActive() {", start);
assert.ok(start > 0 && end > start);
function matcher(name = "Astra") {
  const context = {profile: {wake_name: name, assistant_name: name}};
  vm.runInNewContext(source.slice(start, end) + "\nthis.matches = hasWakeName;", context);
  return context.matches;
}
test("actual renderer accepts Astra across scripts, presentation forms and split recognition", () => {
  const matches = matcher();
  for (const text of [
    "Astra calculator kholo", "ASTRA, calculator kholo",
    "آسٹرا کیلکولیٹر کھولو", "استرا کیلکولیٹر کھولو",
    "آسٹرہ کیلکولیٹر کھولو", "اَسٹرا کیلکولیٹر کھولو",
    "آس\u200cٹرا کیلکولیٹر کھولو", "آسـٹرا کیلکولیٹر کھولو",
    "ﺁﺳﭩﺮﺍ کیلکولیٹر کھولو", "एस्ट्रा कैलकुलेटर खोलो",
    "आस्ट्रा कैलकुलेटर खोलो", "As tra calculator kholo",
    "آس ٹرا کیلکولیٹر کھولو", "Hey, Astra calculator kholo",
  ]) assert.equal(matches(text), true, text);
});
test("ambient speech and substrings do not bypass the name gate", () => {
  const matches = matcher();
  for (const text of ["", "calculator kholo", "اس طرح کام کرو", "اس طرح کیلکولیٹر کھولو",
    "astral calculator kholo", "castrate", "the weather is nice", "یہ ایک نئی آسٹرہ نام کی کتاب ہے"])
    assert.equal(matches(text), false, text);
});
test("custom names remain scoped to the selected identity", () => {
  const matches = matcher("Jarvis");
  assert.equal(matches("Jarvis calculator kholo"), true);
  assert.equal(matches("Astra calculator kholo"), false);
  assert.equal(matches("آسٹرہ کیلکولیٹر کھولو"), false);
});
