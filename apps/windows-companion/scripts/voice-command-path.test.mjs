import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import {ConversationSession} from "../src/renderer/conversation-session.mjs";
import {ownerWords,confirmationIntent,reviewIntent,reminderIntent,busyIntent} from "../src/renderer/work-intent.mjs";
const source=fs.readFileSync(new URL("../src/renderer/avatar.js",import.meta.url),"utf8");
function fixture({phrase="Astra calculator kholo",receipt={ok:true},preview=false}={}){
  const events=[],launches=[],spoken=[];
  const c={ownerWords,confirmationIntent,reviewIntent,reminderIntent,busyIntent,pendingWork:null,
    profile:{wake_name:"Astra",assistant_name:"Astra"},localSettings:{agent_enabled:true,emergency_stop:false,mic_muted:false},
    snapshot:{paired:true},speechEpoch:0,busyGenerating:false,speaking:false,preferredLanguage:"ur",
    conversation:new ConversationSession(),conversationIsActive:()=>false,activateConversation(){},
    inferLanguage:()=>"ur",transcribe:async()=>phrase,retryMisheardWakeName:async t=>t,
    voiceDiagnostic:code=>events.push(code),human:{status(){}},setState(){},showBubble(){},safeError:String,
    containsInternalText:()=>false,speakLocalConfirmation:async t=>spoken.push(t),
    window:{akCompanion:{voicePreviewIntercept:async()=>preview,localAppLaunch:async app=>{launches.push(app);return receipt;},
      voiceTurn:async()=>{throw Error("Calculator must stay local");}}}};
  const a=source.indexOf("  function normalizeWords(value)"),b=source.indexOf("  function conversationIsActive()",a);
  const x=source.indexOf("  async function handleLocalCompanionControl("),y=source.indexOf("  async function retryMisheardWakeName(",x);
  const u=source.indexOf("  async function handleUtterance("),v=source.indexOf("  // Entire WebM",u);
  vm.runInNewContext(source.slice(a,b)+source.slice(x,y)+source.slice(u,v)+"\nthis.turn=handleUtterance;",c);
  return {c,events,launches,spoken,run:()=>c.turn({size:2000},()=>{})};
}
test("actual wake and local-command handlers dispatch Calculator and acknowledge only a successful launch receipt",async()=>{
  for(const phrase of ["Astra calculator kholo","آسٹرا کیلکولیٹر کھولو"]){
    const f=fixture({phrase});await f.run();assert.deepEqual(f.launches,["calculator"]);
    assert.equal(f.spoken.length,1);assert.ok(f.events.includes("local-action-launched"));
    assert.ok(!f.events.includes("brain-request"));
  }
});
test("failed receipt produces failure events and never speaks a launch confirmation",async()=>{
  const f=fixture({receipt:{ok:false}});await f.run();assert.equal(f.spoken.length,0);
  assert.ok(f.events.includes("local-action-failed"));assert.ok(f.events.includes("request-failed"));
  assert.ok(!f.events.includes("action-confirmed"));
});
test("ambient mismatch and explicit preview do not launch any app",async()=>{
  for(const options of [{phrase:"ایسا کیلکولیٹر کھولو"},{preview:true}]){
    const f=fixture(options);await f.run();assert.equal(f.launches.length,0);assert.equal(f.spoken.length,0);
    assert.ok(f.events.includes(options.preview?"preview-consumed":"wake-missed"));
  }
});
