import { BrowserWindow, session } from "electron";
import {randomUUID} from "node:crypto";
import {createServer} from "node:http";
import {lstat,readdir,readFile,mkdir,writeFile} from "node:fs/promises";
import path from "node:path";
import {SourceFile,ProjectTest,ProjectProposal,sourcePath,sourceFiles,projectProposal,applyProject,digest} from "./project-workspace";
type Provider=(payload:Record<string,unknown>)=>Promise<any>;
type Receipt={status:string;rounds:number;tests:{page:string;selector:string;passed:boolean}[];source_sha256:string;result_sha256:string;original_changed:false};
type Workspace={id:string;owner:string;files:SourceFile[];original:SourceFile[];proposal?:ProjectProposal;proposalId?:string;objective?:string;receipt?:Receipt;busy:boolean};

/** No shell, original-file writes, native bridge, package installs or publishing. */
export class ProjectWorkbench {
  private workspace:Workspace|null=null;
  private epoch=0;
  private windows=new Set<BrowserWindow>();
  constructor(private audit:(record:Record<string,unknown>)=>Promise<void>){ }
  cancel():void {this.epoch++;for(const w of this.windows)if(!w.isDestroyed())w.destroy();this.windows.clear();if(this.workspace)this.workspace.proposal=undefined;}
  clear():void {this.cancel();this.workspace=null;}
  private scope(id:string,owner:string):Workspace {
    const w=this.workspace;if(!w||w.id!==id||w.owner!==owner)throw Error("Project owner/session changed. Select the workspace again.");return w;
  }
  async select(root:string,owner:string,allowed:()=>boolean){
    if(this.workspace?.busy)throw Error("Stop the current project operation first.");
    this.clear();const epoch=this.epoch;const files:SourceFile[]=[];let visited=0;
    const check=()=>{if(!allowed()||epoch!==this.epoch)throw Error("Project selection revoked.");};
    const walk=async(relative:string)=>{
      check();const directory=path.join(root,relative);const info=await lstat(directory);
      if(info.isSymbolicLink()||!info.isDirectory())throw Error("Symlink/junction workspaces are not supported.");
      for(const entry of await readdir(directory,{withFileTypes:true})){
        check();if(++visited>500)throw Error("Select a small static-site source folder (maximum 500 entries).");
        if(entry.name.startsWith(".")||["node_modules","vendor","dist","build"].includes(entry.name))continue;
        const name=relative?relative+"/"+entry.name:entry.name;
        if(entry.isSymbolicLink())throw Error("Workspace contains a symlink/junction; select a source-only folder.");
        if(entry.isDirectory()){if(name.split("/").length>5)throw Error("Workspace directory depth exceeded.");await walk(name);}
        else if(entry.isFile()&&/\.(html|css|js)$/.test(name)){
          sourcePath(name);const file=path.join(root,...name.split("/"));const before=await lstat(file);
          if(before.isSymbolicLink()||!before.isFile()||before.size>32768)throw Error("Unsafe or oversized source file.");
          const content=await readFile(file);const after=await lstat(file);
          if(after.isSymbolicLink()||before.ino!==after.ino||before.size!==after.size||before.mtimeMs!==after.mtimeMs)throw Error("Source changed during selection.");
          const text=content.toString("utf8");if(!Buffer.from(text).equals(content))throw Error("UTF-8 source files required.");
          files.push({path:name,content:text});sourceFiles(files);
        }
      }
    };
    await walk("");check();sourceFiles(files);
    if(!files.some(f=>f.path.endsWith(".html")))throw Error("Select a static website folder with at least one HTML page.");
    const id=randomUUID();this.workspace={id,owner,files,original:files.map(f=>({...f})),busy:false};
    await this.audit({event:"project.selected",workspace:id,source_sha256:digest(files),file_count:files.length});
    return {id,files,source_sha256:digest(files)};
  }
  async propose(id:string,owner:string,objective:string,provider:Provider,allowed:()=>boolean){
    const w=this.scope(id,owner);if(w.busy)throw Error("Project operation already running.");
    if(typeof objective!=="string"||objective.trim().length<3||objective.length>2000)throw Error("Describe a bounded website change.");
    w.busy=true;w.proposal=undefined;const epoch=this.epoch;
    try {
      if(!allowed())throw Error("Project authorization revoked.");
      const result=await provider({objective,files:w.files,idempotency_key:randomUUID()});
      if(!allowed()||epoch!==this.epoch)throw Error("Project proposal revoked.");
      const proposal=projectProposal(result.proposal,w.files);w.proposal=proposal;w.proposalId=result.proposal_id;w.objective=objective;
      await this.audit({event:"project.proposed",workspace:id,proposal_sha256:digest(proposal),execution_id:result.execution_id});
      return {proposal,approval_hash:digest(proposal),source_sha256:digest(w.files)};
    } finally {w.busy=false;}
  }
  async run(id:string,owner:string,hash:string,repairs:boolean,provider:Provider,allowed:()=>boolean){
    const w=this.scope(id,owner);const approved=w.proposal;
    if(w.busy||!approved||hash!==digest(approved))throw Error("Review and approve the current exact project proposal first.");
    w.proposal=undefined;w.busy=true;w.receipt=undefined;const epoch=this.epoch;let rounds=0;
    const check=()=>{if(!allowed()||epoch!==this.epoch)throw Error("Project stopped. Original files remain unchanged.");};
    let current=applyProject(w.files,approved);let tests:{page:string;selector:string;passed:boolean}[]=[];
    try {
      for(;;){
        check();rounds++;tests=await this.test(current,approved.tests,check);check();
        if(tests.every(t=>t.passed)||!repairs||rounds>=3)break;
        const result=await provider({objective:w.objective,files:current,idempotency_key:randomUUID(),
          repair_of:w.proposalId,repair_paths:approved.changes.map(f=>f.path),tests:approved.tests,
          failures:tests.filter(t=>!t.passed).map(t=>`DOM text postcondition failed: ${t.page} selector ${t.selector}`)});
        check();const fix=projectProposal(result.proposal,current,approved);current=applyProject(current,fix);
        await this.audit({event:"project.repair",workspace:id,round:rounds,proposal_sha256:digest(fix),execution_id:result.execution_id});
      }
      check();w.files=current;w.receipt={status:tests.every(t=>t.passed)?"passed":"failed",rounds,tests,
        source_sha256:digest(w.original),result_sha256:digest(current),original_changed:false};
      await this.audit({event:"project.tested",workspace:id,...w.receipt});
      return {receipt:w.receipt,files:current};
    } catch(error){
      await this.audit({event:"project.interrupted",workspace:id,rounds,original_changed:false});throw error;
    } finally {w.busy=false;}
  }
  async export(id:string,owner:string,destination:string,allowed:()=>boolean){
    const w=this.scope(id,owner);if(w.busy||w.receipt?.status!=="passed")throw Error("A completed passing project test is required before export.");
    const epoch=this.epoch;const check=()=>{if(!allowed()||epoch!==this.epoch)throw Error("Export stopped; partial exported copy may remain.");};
    check();const root=path.join(destination,"AK-Companion-Project-"+randomUUID());
    await mkdir(root,{mode:0o700}); // New folder only: never overwrite selected originals.
    for(const f of w.files){check();const target=path.join(root,...sourcePath(f.path).split("/"));await mkdir(path.dirname(target),{recursive:true,mode:0o700});check();await writeFile(target,f.content,{flag:"wx",mode:0o600});}
    check();await writeFile(path.join(root,"AK-COMPANION-RECEIPT.json"),JSON.stringify(w.receipt,null,2),{flag:"wx",mode:0o600});
    await this.audit({event:"project.exported",workspace:id,result_sha256:digest(w.files),original_changed:false});
    return {directory:root,receipt:w.receipt};
  }
  private async test(files:SourceFile[],tests:ProjectTest[],check:()=>void){
    check();const source=new Map(files.map(f=>[f.path,f.content]));
    const server=createServer((req,res)=>{
      let name="";try{name=decodeURIComponent(new URL(req.url||"/","http://localhost").pathname).slice(1);}catch{}
      const content=source.get(name);if(content===undefined){res.writeHead(404);res.end();return;}
      res.setHeader("Content-Type",name.endsWith(".html")?"text/html; charset=utf-8":name.endsWith(".css")?"text/css; charset=utf-8":"application/javascript; charset=utf-8");
      res.setHeader("Content-Security-Policy","default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'");
      res.setHeader("X-Content-Type-Options","nosniff");res.end(content);
    });
    await new Promise<void>((resolve,reject)=>{server.once("error",reject);server.listen(0,"127.0.0.1",resolve);});
    const address=server.address();if(!address||typeof address==="string")throw Error("Private test server unavailable.");
    const origin=`http://127.0.0.1:${address.port}`;
    const ses=session.fromPartition("project-test-"+randomUUID());
    await ses.setProxy({mode:"fixed_servers",proxyRules:"http=127.0.0.1:9;https=127.0.0.1:9;socks=127.0.0.1:9",proxyBypassRules:"127.0.0.1"});
    ses.setPermissionRequestHandler((_w,_p,callback)=>callback(false));ses.setPermissionCheckHandler(()=>false);
    ses.on("will-download",event=>event.preventDefault());
    ses.webRequest.onBeforeRequest((details,callback)=>{let allowed=false;try{const url=new URL(details.url);allowed=url.origin===origin&&source.has(decodeURIComponent(url.pathname).slice(1));}catch{}callback({cancel:!allowed});});
    const win=new BrowserWindow({show:false,webPreferences:{session:ses,sandbox:true,contextIsolation:true,nodeIntegration:false,webviewTag:false,backgroundThrottling:false,disableDialogs:true,safeDialogs:true}});
    this.windows.add(win);win.webContents.setWindowOpenHandler(()=>({action:"deny"}));
    win.webContents.setWebRTCIPHandlingPolicy("disable_non_proxied_udp");
    win.webContents.on("will-navigate",event=>event.preventDefault());
    const deadline=Date.now()+20000;let failure="";
    const guard=setInterval(()=>{try{check();if(Date.now()>deadline)throw Error("Project tests exceeded 20 seconds.");}catch(error){failure=error instanceof Error?error.message:"Project stopped.";if(!win.isDestroyed())win.destroy();}},25);
    const bounded=async<T>(task:Promise<T>):Promise<T>=>{
      let timer:NodeJS.Timeout|undefined;
      try{return await Promise.race([task,new Promise<T>((_r,reject)=>{timer=setTimeout(()=>reject(Error("Project page timed out.")),4000);})]);}
      finally{if(timer)clearTimeout(timer);}
    };
    const receipts=[];
    try {
      for(const test of tests){
        check();let passed=false;
        try {
          await bounded(win.loadURL(origin+"/"+test.page));
          // Fixed DOM read. Provider text is data, never injected as executable test code.
          const expression=`((selector,expected)=>{const nodes=document.querySelectorAll(selector);return nodes.length===1&&nodes[0].textContent.trim()===expected.trim();})(${JSON.stringify(test.selector)},${JSON.stringify(test.expected_text)})`;
          passed=await bounded(win.webContents.executeJavaScript(expression))===true;
        } catch {if(failure)throw Error(failure);}
        check();receipts.push({page:test.page,selector:test.selector,passed});
        if(win.isDestroyed())throw Error(failure||"Project renderer stopped.");
      }
      return receipts;
    } finally {clearInterval(guard);this.windows.delete(win);if(!win.isDestroyed())win.destroy();await ses.clearStorageData();server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));}
  }
}
