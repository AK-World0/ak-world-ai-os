import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('../src/renderer/avatar.js',import.meta.url),'utf8');
const start=source.indexOf('  function normalizeWords(');
const end=source.indexOf('  function conversationIsActive(',start);
assert.ok(start>=0&&end>start);
function gate(name){const c={profile:{wake_name:name,assistant_name:name}};vm.runInNewContext(source.slice(start,end)+'\nthis.gate=hasWakeName;',c);return c.gate;}
test('actual wake gate accepts a complete name at either boundary with punctuation',()=>{
 const g=gate('Astra');for(const s of ['Astra, calculator kholo','calculator kholo, Astra!','hello Astra'])assert.equal(g(s),true,s);
 for(const s of ['astral weather','disastral result','normal room conversation'])assert.equal(g(s),false,s);
});
test('actual wake gate recognizes opening Urdu and Hindi transliterations without ambient substring matching',()=>{
 const g=gate('Imran');for(const s of ['عمران کیلکولیٹر کھولو','इमरान रिपोर्ट दो','hey عمران report do'])assert.equal(g(s),true,s);
 assert.equal(g('the customer discussed عمران yesterday'),false);
 assert.equal(gate('Astra')('अस्ट्रा रिपोर्ट दो'),true);
});
