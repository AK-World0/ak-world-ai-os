import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
const source=fs.readFileSync(new URL("../src/renderer/avatar.js",import.meta.url),"utf8");
function fixture(answer="Astra calculator kholo") {
  let now=0,valid=true;const uploads=[],events=[];
  const c={profile:{wake_name:"Astra",assistant_name:"Astra"},preferredLanguage:"ur",lastWakeRetryAt:-Infinity,
    Date:{now:()=>now},conversationIsActive:()=>false,voiceDiagnostic:code=>events.push(code),
    transcribe:async(blob,lang)=>{uploads.push({blob,lang});return typeof answer==="function"?answer():answer;}};
  const a=source.indexOf("  function normalizeWords(value) {"),b=source.indexOf("  function conversationIsActive() {",a);
  const x=source.indexOf("  async function retryMisheardWakeName("),y=source.indexOf("  async function handleUtterance(",x);
  vm.runInNewContext(source.slice(a,b)+source.slice(x,y)+"\nthis.retry=retryMisheardWakeName;",c);
  return {c,uploads,events,retry:(text,blob)=>c.retry(text,blob,()=>valid),stop:()=>{valid=false;},advance:()=>{now+=15000;}};
}
test("observed Urdu Astra mistranscription retries the identical captured blob once and requires a real name",async()=>{
  const f=fixture(),blob={size:1200};
  assert.equal(await f.retry("ایسا قلم بند کرو",blob),"Astra calculator kholo");
  assert.equal(f.uploads.length,1);assert.equal(f.uploads[0].blob,blob);assert.equal(f.uploads[0].lang,"en-US");
  assert.deepEqual(f.events,["wake-recognition-retry","wake-retry-matched"]);
});
test("ordinary ایسا is never itself accepted as a wake name, and ambiguous alternate stays rejected",async()=>{
  const f=fixture("calculator kholo");
  const original="ایسا کام کرو";
  assert.equal(f.c.hasWakeName(original),false);
  const result=await f.retry(original,{});assert.equal(result,original);assert.equal(f.c.hasWakeName(result),false);
});
test("unrelated speech, custom names, English mode, valid wake and active conversation spend no extra ASR call",async()=>{
  const f=fixture();
  await f.retry("عام گفتگو",{});await f.retry("Astra calculator kholo",{});
  f.c.preferredLanguage="en";await f.retry("aisa kaam karo",{});
  f.c.preferredLanguage="ur";f.c.profile={wake_name:"Zara",assistant_name:"Zara"};await f.retry("ایسا کام کرو",{});
  f.c.profile={wake_name:"Astra",assistant_name:"Astra"};f.c.conversationIsActive=()=>true;await f.retry("ایسا کام کرو",{});
  assert.equal(f.uploads.length,0);
});
test("name recovery is rate limited, provider failure fails closed and Stop discards late recovery",async()=>{
  const f=fixture(()=>{throw Error("provider unavailable");});
  const text="ایسا کام کرو";assert.equal(await f.retry(text,{}),text);
  await f.retry(text,{});assert.equal(f.uploads.length,1);
  f.advance();await f.retry(text,{});assert.equal(f.uploads.length,2);
  let finish;const late=fixture(()=>new Promise(r=>{finish=r;}));
  const pending=late.retry(text,{});late.stop();finish("Astra calculator kholo");
  assert.equal(await pending,"");assert.equal(late.events.includes("wake-retry-matched"),false);
});
test("explicit alternate-language transcription makes one upload even on empty recognition",async()=>{
  const a=source.indexOf("  async function transcribe(blob,"),b=source.indexOf("  async function speakLocalConfirmation",a);
  const calls=[];const c={blobBase64:async()=>"test-audio",audioContext:{sampleRate:48000},preferredLanguage:"ur",
    speechCode:()=>"ur-IN",window:{akCompanion:{voiceTranscribe:async payload=>{calls.push(payload);return {transcript:""};}}}};
  vm.runInNewContext(source.slice(a,b)+"\nthis.recognize=transcribe;",c);
  assert.equal(await c.recognize({},"en-US"),"");assert.equal(calls.length,1);assert.equal(calls[0].language_code,"en-US");
});
