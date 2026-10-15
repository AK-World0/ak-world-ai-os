import assert from 'node:assert/strict';
import test from 'node:test';
import { CompanionWorkClient,workRequest } from './work-api';
test('renderer cannot select arbitrary work endpoints, IDs or oversized payloads',()=>{
  assert.throws(()=>workRequest('https://evil.invalid',{}));
  assert.throws(()=>workRequest('read-plan',{id:'../../private'}));
  assert.throws(()=>workRequest('submit-plan',{objective:'x'.repeat(17000)}));
  assert.deepEqual(workRequest('list-plans',undefined),{route:'workforce/plans',method:'GET'});
});
test('Stop during session startup cannot submit late work or revive its session',async()=>{
  let finish!:(value:Record<string,unknown>)=>void;const calls:string[]=[];
  const client=new CompanionWorkClient(async()=>({key:'owner-device',send:async request=>{
    calls.push(request.route);
    if(request.route.endsWith('/start'))return new Promise(resolve=>{finish=resolve;});
    return {active:false};
  }}));
  const pending=client.request('submit-plan',{objective:'Report',reviews:['operations'],idempotency_key:'safe_request_001'});
  await new Promise(resolve=>setImmediate(resolve));
  await client.stop();finish({active:true});await assert.rejects(pending,/stopped/);
  assert.deepEqual(calls,['workforce/session/start','workforce/session/stop']);
  assert.equal(client.status.status,'revoked');
});
test('unreachable backend Stop remains visibly unconfirmed; local generation still revokes responses',async()=>{
  let finish!:(value:Record<string,unknown>)=>void;
  const client=new CompanionWorkClient(async()=>({key:'owner-device',send:async request=>{
    if(request.route.endsWith('/stop'))throw Error('offline');
    if(request.route==='workforce/plans')return new Promise(resolve=>{finish=resolve;});
    return {active:true};
  }}));
  const pending=client.request('submit-plan',{objective:'Report'});
  await new Promise(resolve=>setImmediate(resolve));await client.stop();finish({id:'already-queued'});
  await assert.rejects(pending,/Stop/);assert.equal(client.status.status,'unconfirmed');
});
test('record-only requests never start a worker lease',async()=>{
  const calls:string[]=[];const client=new CompanionWorkClient(async()=>({key:'owner',send:async req=>{calls.push(req.route);return {plans:[]};}}));
  await client.request('list-plans');await client.heartbeat();await client.stop();assert.deepEqual(calls,['workforce/plans']);
});

test('expired lease is discarded without retrying old work; next explicit request starts fresh',async()=>{
  const ids:string[]=[];let renewals=0;
  const client=new CompanionWorkClient(async()=>({key:'owner',send:async req=>{
    if(req.route.endsWith('/start'))ids.push((req.body as {session_id:string}).session_id);
    if(req.route.endsWith('/renew')){renewals++;throw Object.assign(Error('expired'),{status:409});}
    return {active:true};
  }}));
  await client.request('submit-plan',{objective:'First owner request'});
  await client.heartbeat();await client.heartbeat();
  assert.equal(renewals,1);assert.equal(ids.length,1);assert.equal(client.status.status,'revoked');
  await client.request('submit-plan',{objective:'New explicit request'});
  assert.equal(ids.length,2);assert.notEqual(ids[0],ids[1]);
});
