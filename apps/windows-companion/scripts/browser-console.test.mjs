import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
test('actual browser workflow builder scopes planned pages and retries one approval identity',async()=>{
 const source=fs.readFileSync(new URL('../src/renderer/dashboard.js',import.meta.url),'utf8');
 const start=source.indexOf('  let guiWindows = []'),end=source.indexOf('  async function submitInternalWork(',start);
 const nodes=new Map();
 function element(){return {value:'',textContent:'',disabled:false,children:[],events:{},append(x){this.children.push(x);},replaceChildren(){this.children=[];},addEventListener(n,fn){this.events[n]=fn;},click(){return this.events.click?.();}};}
 const q=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);};
 const calls=[];let key=0;
 const page={app:'browser',session_id:'12345678-1234-1234-1234-123456789abc',page_url:'https://example.test/',title:'Approved browser'};
 const c={q,document:{createElement:element},crypto:{randomUUID:()=>`request_${++key}`},readableError:e=>e.message,
  window:{akCompanion:{guiWindows:async()=>[page],guiWorkflowRequest:async payload=>{calls.push(payload);return {id:'command',approval_request_id:'approval',status:'waiting_approval'};},browserOpen:async()=>page}}};
 vm.runInNewContext(source.slice(start,end),c);
 await q('gui-find-windows').click();q('gui-window').value='0';
 q('gui-operation').value='navigate';q('gui-browser-url').value='https://example.test/report';await q('gui-add-step').click();
 q('gui-operation').value='fill';q('gui-control-id').value='#query';q('gui-text').value='Owner query';await q('gui-add-step').click();
 await q('gui-request').click();await q('gui-request').click();
 assert.equal(calls.length,2);assert.equal(calls[0].steps[0].page_url,'https://example.test/');
 assert.equal(calls[0].steps[1].page_url,'https://example.test/report');assert.equal(calls[0].steps[1].selector,'#query');
 assert.equal(calls[0].idempotency_key,calls[1].idempotency_key);assert.equal(calls[0].steps[1].text,'Owner query');
 assert.match(q('gui-feedback').textContent,/Execution has not been confirmed/);
});
