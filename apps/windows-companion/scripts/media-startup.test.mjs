import test from 'node:test';
import assert from 'node:assert/strict';
import { startupDeadline, connectCaptureAnalyser } from '../src/renderer/media-startup.mjs';

test('permission wait times out and stops a late microphone stream', async () => {
  let finish;let stopped=0;
  const pending=new Promise(resolve=>{finish=resolve;});
  await assert.rejects(startupDeadline(pending,10,'permission timed out',stream=>stream.getTracks().forEach(t=>t.stop())),{name:'MediaStartupTimeout'});
  finish({getTracks:()=>[{stop:()=>stopped++}]});
  await new Promise(resolve=>setTimeout(resolve,0));
  assert.equal(stopped,1);
});
test('normal startup keeps its stream and errors are not swallowed', async () => {
  const stream={};let late=false;
  assert.equal(await startupDeadline(Promise.resolve(stream),50,'timeout',()=>late=true),stream);
  await assert.rejects(startupDeadline(Promise.reject(new Error('denied')),50,'timeout'),/denied/);
  assert.equal(late,false);
});
test('buffered VAD graph is connected to output with zero microphone monitoring gain', () => {
  const edges=[];
  const node=name=>({gain:{value:1},connect(other){edges.push([name,other.name]);},name});
  const source=node('source'), analyser=node('analyser'), silent=node('silent'), output=node('output');
  assert.equal(connectCaptureAnalyser({createGain:()=>silent,destination:output},source,analyser),silent);
  assert.equal(silent.gain.value,0);
  assert.deepEqual(edges,[['source','analyser'],['analyser','silent'],['silent','output']]);
});

import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const renderer=readFileSync(new URL('../src/renderer/avatar.js',import.meta.url),'utf8');
const start=renderer.indexOf('  async function startMicrophone()');
const end=renderer.indexOf('  function stopMicrophone()',start);
function fixture(capabilities) {
  const events=[], connections=[];
  const node=()=>({gain:{value:1},connect(other){connections.push(other);}});
  const stream={getTracks:()=>[{stop(){}}]};
  class Audio {
    state='running';destination=node();
    async resume(){} createMediaStreamSource(){return node();}
    createAnalyser(){return node();} createGain(){return node();}
  }
  const context={snapshot:{paired:true},localSettings:{agent_enabled:true,mic_muted:false,emergency_stop:false},
    stream:null,microphoneStarting:false,microphoneEpoch:0,audioContext:null,analyser:null,
    recorder:null,chunks:[],monitorTimer:null,streamingASR:false,streamingTTS:false,
    navigator:{mediaDevices:{getUserMedia:async()=>stream}},AudioContext:Audio,
    window:{akCompanion:{voiceCapabilities:capabilities}},startupDeadline,connectCaptureAnalyser,
    armBufferedRecorder:()=>events.push('recorder-armed'),setInterval:()=>1,clearInterval(){},monitorVoice(){},
    setState(){},human:{status(){}},showBubble(){},safeError:e=>String(e),
    voiceDiagnostic:code=>events.push(code),stopMicrophone:()=>events.push('mic-stopped')};
  vm.createContext(context);vm.runInContext(renderer.slice(start,end).replaceAll('import.meta.url',JSON.stringify('file:///companion/avatar.js'))+';globalThis.start=startMicrophone;',context);
  return {context,events};
}
test('actual renderer arms local listening before cloud capabilities finish',async()=>{
  let resolve;const capabilities=new Promise(r=>{resolve=r;});
  const f=fixture(()=>capabilities);const pending=f.context.start();
  await new Promise(r=>setTimeout(r,0));
  assert.deepEqual(f.events,['mic-starting','mic-acquired','recorder-armed','mic-ready']);
  resolve({streaming_asr:false,streaming_tts:false});await pending;
  assert.equal(f.context.microphoneStarting,false);
});
test('actual renderer reports permission denial without a silent startup',async()=>{
  const f=fixture(async()=>({}));
  f.context.navigator.mediaDevices.getUserMedia=async()=>{throw new Error('permission denied');};
  await f.context.start();
  assert.deepEqual(f.events,['mic-starting','mic-stopped','mic-failed']);
  assert.equal(f.context.microphoneStarting,false);
});
