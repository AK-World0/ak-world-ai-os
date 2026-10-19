import test from 'node:test';
import assert from 'node:assert/strict';
import {mountWorkConsole,localInputTime,reminderTime} from '../src/renderer/work-console.mjs';
function element(tag='div'){return {tag,children:[],textContent:'',value:'',disabled:false,selectedOptions:[],events:{},
 append(...items){this.children.push(...items);},replaceChildren(){this.children=[];},
 addEventListener(name,fn){this.events[name]=fn;},async fire(name){await this.events[name]?.();}};}
function fixture(t,handler,confirm=()=>true){
 const old=globalThis.document;globalThis.document={hidden:false,createElement:element};
 const controls=new Map();const q=id=>{if(!controls.has(id))controls.set(id,element());return controls.get(id);};
 const calls=[];const api={workAPI:async(action,payload)=>{calls.push({action,payload});return handler?.(action,payload)||{plans:[],reminders:[]};}};
 const console=mountWorkConsole(api,{q,paired:()=>true,visible:()=>true,confirm});
 t.after(()=>{console.dispose();globalThis.document=old;});return {q,calls,console};
}
test('actual work console previews without dispatch, then submits only the confirmed unchanged plan',async t=>{
 const {q,calls}=fixture(t,(action)=>action==='preview-plan'?{source:'verified_tenant_database',requires_owner_confirmation:true,steps:[{agent_name:'Operations Manager'}]}:action==='submit-plan'?{id:'plan',status:'queued'}:null);
 q('companion-objective').value='Review project status';q('companion-review-areas').selectedOptions=[{value:'operations'}];
 await q('companion-plan-preview').fire('click');assert.equal(q('companion-plan-run').disabled,false);
 assert.equal(calls.some(c=>c.action==='submit-plan'),false);
 await q('companion-plan-run').fire('click');assert.equal(calls.filter(c=>c.action==='submit-plan').length,1);
 assert.match(q('companion-work-feedback').textContent,/queued work is not completion/);
});
test('changing the objective while a preview is pending cannot authorize its late result',async t=>{
 let finish;const {q,calls}=fixture(t,action=>action==='preview-plan'?new Promise(resolve=>{finish=resolve;}):null);
 q('companion-objective').value='Old objective';q('companion-review-areas').selectedOptions=[{value:'operations'}];
 const pending=q('companion-plan-preview').fire('click');await Promise.resolve();
 q('companion-objective').value='Different work';await q('companion-objective').fire('input');
 finish({source:'verified_tenant_database',requires_owner_confirmation:true,steps:[]});await pending;
 assert.equal(q('companion-plan-run').disabled,true);await q('companion-plan-run').fire('click');
 assert.equal(calls.some(c=>c.action==='submit-plan'),false);
});
test('reminder retry keeps its request key and device receipt remains separate from actual task completion',async t=>{
 let saves=0;const {q,calls,console}=fixture(t,action=>{
   if(action==='create-reminder'){saves++;if(saves===1)throw Error('Response lost');return {status:'scheduled'};}
   if(action==='list-reminders')return {reminders:[{id:'r',source:'verified_tenant_database',title:'Upload video',due_at:new Date().toISOString(),timezone:'UTC',status:'completed',task_status:'todo',delivery_confirmed:false}]};
   return {plans:[],reminders:[]};
 });
 q('companion-reminder-title').value='Upload video';q('companion-reminder-due').value=localInputTime(Date.now()+3600000);
 await q('companion-reminder-save').fire('click');await q('companion-reminder-save').fire('click');
 const requests=calls.filter(c=>c.action==='create-reminder');assert.equal(requests.length,2);
 assert.equal(requests[0].payload.idempotency_key,requests[1].payload.idempotency_key);
 await console.refresh();const row=q('companion-reminder-results').children[0];
 assert.ok(row.children.some(c=>c.textContent.includes('Task: todo')));
 assert.ok(row.children.some(c=>c.textContent.includes('Device receipt pending')));
});
test('invalid/past dates are rejected before any reminder dispatch',()=>{
 assert.throws(()=>reminderTime('not-a-time'));assert.throws(()=>reminderTime('2001-01-01T10:00'));
});

test('annual milestone is explicitly proposed and cancelling from a completed occurrence stops its series',async t=>{
 const {q,calls,console}=fixture(t,action=>action==='create-reminder'?{status:'scheduled'}:action==='list-reminders'?{reminders:[{id:'annual',source:'verified_tenant_database',title:'Company anniversary',due_at:new Date().toISOString(),timezone:'UTC',status:'completed',task_status:'todo',recurrence:{kind:'milestone',leap_day_policy:'march_1'},series_active:true,can_cancel_series:true}]}:null);
 q('companion-reminder-title').value='Company anniversary';q('companion-reminder-due').value=localInputTime(Date.now()+3600000);
 q('companion-reminder-repeat').value='milestone';q('companion-reminder-leap').value='march_1';
 await q('companion-reminder-save').fire('click');
 const save=calls.find(c=>c.action==='create-reminder');assert.deepEqual(save.payload.recurrence,{frequency:'yearly',kind:'milestone',leap_day_policy:'march_1'});
 await console.refresh();const row=q('companion-reminder-results').children[0];
 const stop=row.children.find(c=>c.textContent==='Stop annual reminders');assert.ok(stop);await stop.fire('click');
 assert.ok(calls.some(c=>c.action==='cancel-reminder'&&c.payload.id==='annual'));
});
test('declining the annual confirmation creates no reminder or personal-date memory',async t=>{
 let prompt='';const {q,calls}=fixture(t,null,text=>{prompt=text;return false;});
 q('companion-reminder-title').value='Birthday';q('companion-reminder-due').value=localInputTime(Date.now()+3600000);
 q('companion-reminder-repeat').value='birthday';q('companion-reminder-leap').value='february_28';
 await q('companion-reminder-save').fire('click');
 assert.match(prompt,/Repeat every year/);assert.match(prompt,/february_28/);
 assert.equal(calls.filter(c=>c.action==='create-reminder').length,0);
});
