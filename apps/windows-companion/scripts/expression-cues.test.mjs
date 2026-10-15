import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import vm from 'node:vm';
import {conversationTone,expressionWeights} from '../src/renderer/expression-cues.mjs';
import {busyIntent} from '../src/renderer/work-intent.mjs';
test('style cues stay bounded and serious failures do not acquire a celebration smile',()=>{
 assert.equal(conversationTone('Mubarak, report tayar hai'),'celebrate');
 assert.equal(conversationTone('Report verify nahi ho saki'),'concern');
 assert.equal(expressionWeights('concern').happy,0);
 for(const name of ['celebrate','concern','calm','neutral','untrusted'])for(const value of Object.values(expressionWeights(name)))assert.ok(value>=0&&value<=.3);
});
test('actual runtime state clears old expression style outside speech and refuses unknown emotion commands',()=>{
 const source=fs.readFileSync(new URL('../src/renderer/avatar-runtime.js',import.meta.url),'utf8');
 const start=source.indexOf('  setConversationTone('),end=source.indexOf('  setPosture(',start);
 const runtime=vm.runInNewContext(`new (class {${source.slice(start,end)}})()`,{STATES:new Set(['idle','speaking'])});
 runtime.setConversationTone('celebrate');runtime.setState('speaking');assert.equal(runtime.conversationTone,'celebrate');
 runtime.setState('idle');assert.equal(runtime.conversationTone,'neutral');
 runtime.setConversationTone('delete memories');assert.equal(runtime.conversationTone,'neutral');
});
test('busy mode is a temporary proactive speech preference, not a Stop or a permission grant',()=>{
 assert.deepEqual(busyIntent('I am busy for 15 minutes',1000),{until:901000,minutes:15});
 assert.deepEqual(busyIntent('busy mode off',1000),{until:0});
 assert.ok(busyIntent('quiet mode 999 minutes',1000).error);
 assert.equal(busyIntent('show my sales report',1000),null);
});
