import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";

const source = fs.readFileSync(new URL("../src/renderer/avatar.js", import.meta.url), "utf8");
const start = source.indexOf("  function applyProfile(next) {");
const end = source.indexOf("  function applyLocalSettings(next) {", start);
assert.ok(start > 0 && end > start);
test("a cloud refresh cannot overwrite the owner's saved local wake identity", () => {
  const c = {profile: {}, localSettings: {assistant_name:"Astra",wake_name:"Astra"},
    preferredLanguage:"", human:{setScale(){},setMovement(){}},refreshAvatar(){}};
  vm.runInNewContext(source.slice(start, end) + "\nthis.apply=applyProfile;", c);
  for (let n = 0; n < 3; n++) {
    c.apply({assistant_name:"Executive Companion",wake_name:"Jarvis",voice_name:"configured-voice",preferred_language:"ur"});
    assert.equal(c.profile.wake_name,"Astra");
    assert.equal(c.profile.assistant_name,"Astra");
    assert.equal(c.profile.voice_name,"configured-voice");
  }
  c.localSettings.wake_name="Zara";c.localSettings.assistant_name="Zara";
  c.apply({wake_name:"Astra",assistant_name:"Astra"});
  assert.equal(c.profile.wake_name,"Zara");
});
test("without a chosen local name the verified cloud identity still applies", () => {
  const c={profile:{},localSettings:{},preferredLanguage:"",human:{setScale(){},setMovement(){}},refreshAvatar(){}};
  vm.runInNewContext(source.slice(start,end)+"\nthis.apply=applyProfile;",c);
  c.apply({wake_name:"Jarvis",assistant_name:"Jarvis"});assert.equal(c.profile.wake_name,"Jarvis");
});
test("one-use recognition preview intercepts before wake rejection or action handling", () => {
  const received=source.indexOf('voiceDiagnostic("transcript-received")');
  const preview=source.indexOf("voicePreviewIntercept(text, hasWakeName(text))",received);
  const gate=source.indexOf("const addressed = hasWakeName(text)",received);
  assert.ok(preview>received && preview<gate);
  assert.match(source.slice(preview,gate),/return;/);
});
test("actual utterance handler previews one phrase without running a command", async () => {
  const events=[];
  const c={speechEpoch:0, snapshot:{paired:true},
    localSettings:{agent_enabled:true,mic_muted:false,emergency_stop:false},
    voiceDiagnostic:code=>events.push(code),hasWakeName:()=>false,retryMisheardWakeName:async text=>text,
    window:{akCompanion:{voicePreviewIntercept:async(text,matched)=>{assert.equal(text,"اس طرح کیلکولیٹر کھولو");assert.equal(matched,false);return true;}}},
    showBubble:()=>events.push("preview"),setState:()=>{},
    handleLocalCompanionControl:()=>{throw new Error("Preview must never execute");},
  };
  const a=source.indexOf("  async function handleUtterance(");
  const b=source.indexOf("  // Entire WebM segment",a);
  vm.runInNewContext(source.slice(a,b)+"\nthis.handle=handleUtterance;",c);
  await c.handle({size:1000},()=>events.push("released"),Promise.resolve("اس طرح کیلکولیٹر کھولو"));
  assert.deepEqual(events,["recognition-started","released","transcript-received","preview-consumed","preview"]);
});
