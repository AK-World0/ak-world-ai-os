import test from 'node:test';
import assert from 'node:assert/strict';
import { validateGUIPlan, executeGUIWorkflow } from './gui-workflow';
const base={app:'browser',session_id:'12345678-1234-1234-1234-123456789abc',page_url:'https://example.test/'};
test('browser actions are fixed, bounded and tied to one approved origin/session',()=>{
 assert.equal(validateGUIPlan({steps:[{...base,operation:'navigate',url:'https://example.test/report'}]}).length,1);
 for(const step of [{...base,operation:'navigate',url:'https://other.test/'},{...base,operation:'read',selector:'#x',script:'steal()'},
 {...base,operation:'fill',selector:'#x',text:'x'.repeat(2001)},{...base,operation:'click',selector:'#send'},
 {...base,operation:'inspect',page_url:'https://user:password@example.test/'},{...base,operation:'inspect',page_url:'file:///x'}])assert.throws(()=>validateGUIPlan({steps:[step]}));
});
test('mixed browser/desktop workflow requires correct session receipts and respects Stop between effects',async()=>{
 const steps=[{...base,operation:'fill',selector:'#query',text:'Owner query'},
  {app:'notepad',pid:44,process_start_ms:1800000000000,window_title:'Untitled - Notepad',operation:'inspect'}];
 let active=true,calls=0;
 const result=await executeGUIWorkflow({steps},()=>active,async step=>{
   calls++;active=false;return {verified:true,session_id:step.app==='browser'?step.session_id:undefined};
 },Date.now,30000,async()=>true);
 assert.equal(calls,1);assert.equal(result.outcome,'cancelled');assert.equal(result.result.completed_steps,1);assert.equal(result.verification.effects_rolled_back,false);
 const wrong=await executeGUIWorkflow({steps:[steps[0]]},()=>true,async()=>({verified:true,session_id:'wrong'}),Date.now,30000,async()=>true);
 assert.equal(wrong.outcome,'failed');assert.equal(wrong.result.completed_steps,0);
});
