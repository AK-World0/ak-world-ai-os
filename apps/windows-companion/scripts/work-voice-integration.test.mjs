import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {ownerWords,confirmationIntent,reviewIntent,reminderIntent,busyIntent} from '../src/renderer/work-intent.mjs';
const source=fs.readFileSync(new URL('../src/renderer/avatar.js',import.meta.url),'utf8');
function fixture(send){
 const calls=[],spoken=[],watched=[];let current=true,activations=0;
 const c={ownerWords,confirmationIntent,reviewIntent,reminderIntent,busyIntent,
  pendingWork:null,localSettings:{owner_name:'Boss',agent_enabled:true},snapshot:{paired:true},
  normalizeWords:ownerWords,wakeCandidates:()=>['astra'],conversation:{current:()=>current},
  crypto:{randomUUID:()=> '12345678-1234-1234-1234-123456789abc'},
  speakLocalConfirmation:async text=>spoken.push(text),activateConversation:()=>{activations++;},
  planFollowups:{watch:r=>watched.push(r)},applyLocalSettings:s=>{c.localSettings=s;},
  window:{akCompanion:{workAPI:async(action,payload)=>{calls.push({action,payload});return send?.(action,payload);},
   localSettingsUpdate:async patch=>({...c.localSettings,...patch})}}};
 const start=source.indexOf('  async function handleLocalCompanionControl('),end=source.indexOf('  async function handleUtterance(',start);
 vm.runInNewContext(source.slice(start,end)+'\nthis.control=handleLocalCompanionControl;',c);
 return {c,calls,spoken,watched,stop:()=>{current=false;},activations:()=>activations};
}
test('actual startup greeting runs without transcript or command-confirmation variables',async()=>{
 const spoken=[];let briefing=0;
 const c={greetedThisPresence:false,localSettings:{agent_enabled:true,owner_name:'Boss'},quietNow:()=>false,
  window:{akCompanion:{voicePreviewListening:async()=>false}},
  preferredLanguage:'en',refreshAvatar:async()=>{},human:{setPosture:()=>{}},
  speakText:async text=>spoken.push(text),maybeStartupBriefing:async()=>{briefing++;},conversationActiveUntil:100};
 const start=source.indexOf('  async function greetOnActivation('),end=source.indexOf('  async function maybeStartupBriefing(',start);
 vm.runInNewContext(source.slice(start,end)+'\nthis.greet=greetOnActivation;',c);
 await c.greet();await c.greet();assert.equal(spoken.length,1);assert.equal(briefing,1);assert.equal(c.conversationActiveUntil,0);
 c.greetedThisPresence=false;c.window.akCompanion.voicePreviewListening=async()=>true;
 await c.greet();assert.equal(spoken.length,1);assert.equal(briefing,1);
 c.greetedThisPresence=false;c.quietNow=()=>true;await c.greet();assert.equal(spoken.length,1);
});
test('spoken reminder requires confirmation; response loss preserves exact retry identity',async()=>{
 let attempts=0;const f=fixture(action=>{
  if(action==='create-reminder'&&++attempts===1)throw Error('response lost');
  return {id:'reminder',source:'verified_tenant_database',status:'scheduled'};
 });
 assert.equal(await f.c.control('astra remind me in 10 minutes to upload video',1),true);
 assert.equal(f.calls.length,0);assert.ok(f.c.pendingWork);
 await f.c.control('haan',1);await f.c.control('haan',1);
 assert.equal(f.calls.length,2);assert.deepEqual(f.calls[0].payload,f.calls[1].payload);
 assert.equal(f.c.pendingWork,null);assert.equal(f.activations(),2);
});
test('specialist proposal previews actual roster and only dispatches after owner confirmation',async()=>{
 const f=fixture(action=>action==='preview-plan'?{source:'verified_tenant_database',steps:[{agent_name:'Operations Manager'}]}:
  {id:'plan',source:'verified_tenant_database',status:'queued'});
 await f.c.control('astra project review karo',1);assert.deepEqual(f.calls.map(x=>x.action),['preview-plan']);
 await f.c.control('haan confirm karo',1);assert.deepEqual(f.calls.map(x=>x.action),['preview-plan','submit-plan']);
 assert.equal(f.watched[0].id,'plan');assert.match(f.spoken.at(-1),/queue hona completion nahi/);
});
test('Stop during preview and malformed save responses cannot announce confirmed work',async()=>{
 let finish;const f=fixture(()=>new Promise(resolve=>{finish=resolve;}));
 const pending=f.c.control('review sales report',1);f.stop();finish({source:'verified_tenant_database',steps:[]});await pending;
 assert.equal(f.c.pendingWork,null);assert.equal(f.spoken.length,0);
 const bad=fixture(()=>({status:'scheduled'}));await bad.c.control('remind me in 5 minutes to call',1);await bad.c.control('yes',1);
 assert.ok(bad.c.pendingWork);assert.match(bad.spoken.at(-1),/tasdeeq nahi/);
});
test('busy voice preference persists quiet-until while leaving live agent and direct commands available',async()=>{
 const f=fixture();await f.c.control('astra I am busy for 15 minutes',1);
 assert.ok(f.c.localSettings.quiet_until>Date.now());assert.equal(f.c.localSettings.agent_enabled,true);
 assert.equal(f.calls.length,0);await f.c.control('busy mode off',1);assert.equal(f.c.localSettings.quiet_until,0);
});
