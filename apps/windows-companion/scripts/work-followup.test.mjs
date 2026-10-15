import assert from "node:assert/strict";
import test from "node:test";
import {WorkFollowupTracker, workFollowupText} from "../src/renderer/work-followup.mjs";
const snapshot = jobs => ({source:"verified_tenant_database",jobs});
test("queue receipt, another job and partial progress cannot fabricate completion", async () => {
 const tracker = new WorkFollowupTracker(); tracker.watch({id:"mine",status:"completed"});
 await tracker.poll(async () => snapshot([{id:"other",status:"completed"},{id:"mine",status:"running",progress:100}]));
 assert.equal(tracker.takeReady(),null);
 await tracker.poll(async () => snapshot([{id:"mine",status:"completed",result_summary:{projects:3,tasks:0,secret:"private",leads:-1,accounts:1.4}}]));
 const result=tracker.takeReady(); assert.deepEqual(result.counters,{projects:3,tasks:0});
 assert.match(workFollowupText(result,"en"),/3 projects/); assert.equal(tracker.takeReady(),null);
});
test("Stop/offline invalidates an outstanding read even when resumed", async () => {
 const tracker=new WorkFollowupTracker();tracker.watch({id:"old"});let finish;
 const pending=tracker.poll(() => new Promise(resolve=>{finish=resolve;}));
 tracker.clear();tracker.watch({id:"new"});
 finish(snapshot([{id:"old",status:"completed"},{id:"new",status:"completed"}]));await pending;
 assert.equal(tracker.takeReady(),null);
 await tracker.poll(async()=>snapshot([{id:"new",status:"failed"}]));
 const result=tracker.takeReady();assert.equal(result.id,"new");assert.doesNotMatch(workFollowupText(result),/tasdeeq ho gayi/);
});
test("untrusted/error/missing snapshots fail closed and overlapping polls are bounded", async () => {
 let now=0; const tracker=new WorkFollowupTracker({now:()=>now,ttl:50,limit:1});
 tracker.watch({id:"mine"});assert.equal(tracker.watch({id:"another"}),false);
 await assert.rejects(tracker.poll(async()=>({source:"demo",jobs:[{id:"mine",status:"completed"}]})));
 assert.equal(tracker.takeReady(),null);
 let finish;const p=tracker.poll(()=>new Promise(resolve=>{finish=resolve;}));
 await tracker.poll(()=>{throw Error("must not overlap");});finish(snapshot([]));await p;
 now=51;await tracker.poll(async()=>snapshot([]));assert.equal(tracker.takeReady().status,"unconfirmed");
});

test("actual voice-control handler does not resurrect a late queue receipt after Stop", async () => {
 const fs=await import("node:fs"); const vm=await import("node:vm");
 const source=fs.readFileSync(new URL("../src/renderer/avatar.js",import.meta.url),"utf8");
 const start=source.indexOf("  async function handleLocalCompanionControl(");
 const end=source.indexOf("  async function handleUtterance(",start);
 assert.ok(start>0&&end>start);
 let finish;let active=true;const watched=[];const spoken=[];
 const context={normalizeWords:t=>t.toLowerCase(),localSettings:{owner_name:"Boss",agent_enabled:true},snapshot:{paired:true},
   conversation:{current:()=>active},speakLocalConfirmation:async text=>spoken.push(text),
   crypto:{getRandomValues:bytes=>bytes.fill(1)},workFollowups:{watch:r=>{watched.push(r);return true;}},voiceDiagnostic:()=>{},
   window:{akCompanion:{internalWorkRequest:()=>new Promise(resolve=>{finish=resolve;})}}};
 vm.runInNewContext(source.slice(start,end)+"\nthis.control=handleLocalCompanionControl;",context);
 const pending=context.control("run system snapshot",1);
 active=false;context.localSettings.emergency_stop=true;
 finish({id:"late",status:"queued"});assert.equal(await pending,true);
 assert.deepEqual(watched,[]);assert.deepEqual(spoken,[]);
});
