import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import ts from 'typescript';

test('actual browser runner closes the page when polling sees Stop before its watchdog tick',async()=>{
 const source=fs.readFileSync(new URL('../src/runtime/browser-runtime.ts',import.meta.url),'utf8');
 const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
 let live=true,destroyed=false,reads=0;
 const wc={getURL:()=> 'https://example.test/',executeJavaScriptInIsolatedWorld:async()=>{
   if(++reads===1)return {verified:true,effect_unconfirmed:true};
   live=false;return false; // Poll sees revocation; interval callback has not executed.
 }};
 const window={webContents:wc,isDestroyed:()=>destroyed,isVisible:()=>true,isMinimized:()=>false,destroy:()=>{destroyed=true;}};
 const exported={};const context={exports:exported,require:name=>name==='electron'?{}:name==='node:crypto'?{}:{browserDOMAction:function(){},browserPostcondition:function(){}},
   setInterval:()=>1,clearInterval:()=>{},setTimeout:fn=>{fn();return 2;},Date,URL,process:{argv:[]}};
 vm.runInNewContext(compiled+'\nthis.addPage=(id,page)=>pages.set(id,page);',context);
 exported.configureBrowserOwner(()=> 'owner');context.addPage('session',{window,owner:'owner',origin:'https://example.test',busy:false});
 await assert.rejects(exported.runBrowserStep({app:'browser',session_id:'session',page_url:'https://example.test/',operation:'click',selector:'#tab',expected_selector:'#result',expected_text:'Never',after_url:'https://example.test/'},()=>live,Date.now()+1000));
 assert.equal(destroyed,true,'Revoked page must close even when the watchdog never gets another tick');
});
