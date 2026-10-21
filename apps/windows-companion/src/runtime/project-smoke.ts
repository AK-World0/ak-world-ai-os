import {mkdtemp,mkdir,writeFile,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {createServer} from "node:http";
import assert from "node:assert/strict";
import {ProjectWorkbench} from "./project-runtime";

/** Deterministic provider fixture; real sandboxed Chromium, disk reads and export. */
export async function runProjectWorkbenchSmoke(){
  const root=await mkdtemp(path.join(tmpdir(),"ak-project-smoke-"));
  const folder=path.join(root,"source");await mkdir(folder);const original="<h1>Old</h1>";
  await writeFile(path.join(folder,"index.html"),original);
  let hits=0;const canary=createServer((_req,res)=>{hits++;res.end("unexpected");});
  await new Promise<void>(r=>canary.listen(0,"127.0.0.1",r));
  const address=canary.address();if(!address||typeof address==="string")throw Error("Canary unavailable.");
  const html=(title:string)=>`<h1>${title}</h1><p id="sandbox"></p><script>document.querySelector('#sandbox').textContent=typeof require;fetch('http://127.0.0.1:${address.port}/blocked').catch(()=>{});</script>`;
  const events:Record<string,unknown>[]=[];const manager=new ProjectWorkbench(async r=>{events.push(r);});
  const tests=[{page:"index.html",selector:"h1",expected_text:"New"},{page:"index.html",selector:"#sandbox",expected_text:"undefined"}];
  let calls=0;
  const provider=async(payload:Record<string,unknown>)=>{
    calls++;if(calls>1){assert.deepEqual(payload.tests,tests);assert.deepEqual(payload.repair_paths,["index.html"]);assert.equal(payload.repair_of,"fixture-proposal");}
    return {proposal_id:"fixture-proposal",execution_id:"fixture-only",proposal:{summary:"Fix heading",changes:[{path:"index.html",content:html(calls===1?"Broken":"New")}],tests}};
  };
  try {
    const selected=await manager.select(folder,"owner",()=>true);
    const preview=await manager.propose(selected.id,"owner","Update heading",provider,()=>true);
    await assert.rejects(manager.run(selected.id,"other-owner",preview.approval_hash,true,provider,()=>true));
    await assert.rejects(manager.run(selected.id,"owner","stale-hash",true,provider,()=>true));
    await assert.rejects(manager.export(selected.id,"owner",root,()=>true));
    const result=await manager.run(selected.id,"owner",preview.approval_hash,true,provider,()=>true);
    assert.equal(result.receipt.status,"passed");assert.equal(result.receipt.rounds,2);assert.equal(calls,2);
    assert.equal(hits,0);assert.equal(await readFile(path.join(folder,"index.html"),"utf8"),original);
    const exported=await manager.export(selected.id,"owner",root,()=>true);
    assert((await readFile(path.join(exported.directory,"index.html"),"utf8")).includes("<h1>New</h1>"));
    assert(events.some(e=>e.event==="project.repair"));
    let release!:(r:any)=>void;const slow=()=>new Promise<any>(r=>{release=r;});
    const late=manager.propose(selected.id,"owner","Late response",slow,()=>true);
    await new Promise(r=>setTimeout(r,20));manager.cancel();
    release({proposal_id:"late",proposal:{summary:"Late",changes:[{path:"index.html",content:html("New")}],tests}});
    await assert.rejects(late,/revoked/);
    const busyProvider=async()=>({proposal_id:"fixture",proposal:{summary:"Slow page",changes:[{path:"index.html",content:"<h1>New</h1><script>const start=performance.now();while(performance.now()-start<1200){}</script>"}],tests:[tests[0]]}});
    const busy=await manager.propose(selected.id,"owner","Stop test",busyProvider,()=>true);
    const running=manager.run(selected.id,"owner",busy.approval_hash,false,busyProvider,()=>true);
    const stop=setTimeout(()=>manager.cancel(),50);
    await assert.rejects(running,/stopped|revoked/i);clearTimeout(stop);
    assert.equal(await readFile(path.join(folder,"index.html"),"utf8"),original);
    console.log("AK_STATIC_PROJECT_SMOKE=PASS copy_edit=verified dom_test=real repair=bounded network=blocked native_bridge=absent stop=revoked provider=fixture");
  } finally {manager.clear();canary.closeAllConnections();await new Promise<void>(r=>canary.close(()=>r()));await rm(root,{recursive:true,force:true});}
}
