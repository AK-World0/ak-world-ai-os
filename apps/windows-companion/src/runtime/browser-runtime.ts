import { BrowserWindow, session } from "electron";
import { randomUUID } from "node:crypto";
import { browserURL, browserDOMAction, browserPostcondition, type BrowserStep } from "./browser-workflow";

type OwnedPage={window:BrowserWindow;owner:string;origin:string;busy:boolean};
const pages=new Map<string,OwnedPage>();
let owner=()=>"";
export function configureBrowserOwner(getOwner:()=>string){owner=getOwner;}
export function closeControlledBrowsers(){for(const p of pages.values())if(!p.window.isDestroyed())p.window.destroy();pages.clear();}
export function controlledBrowserInventory(){
  return [...pages].filter(([,p])=>!p.window.isDestroyed()&&p.owner===owner()).map(([id,p])=>({
    app:"browser",session_id:id,page_url:p.window.webContents.getURL(),title:p.window.getTitle(),
  }));
}
export async function openControlledBrowser(raw:unknown){return openPage(raw);}
async function openPage(raw:unknown,fixture=false){
  const url=browserURL(raw),key=owner();if(!key)throw Error("Paired browser owner unavailable.");
  if(pages.size>=3)throw Error("Close an existing controlled browser first (maximum three).");
  const id=randomUUID(),origin=new URL(url).origin;
  // Nonpersistent browser partition; never reuse Companion/API cookies, preload or credentials.
  const isolated=session.fromPartition("ak-controlled-"+id);
  isolated.setPermissionRequestHandler((_wc,_permission,callback)=>callback(false));
  isolated.setPermissionCheckHandler(()=>false);
  isolated.on("will-download",event=>event.preventDefault());
  if(fixture){
    if(!process.argv.includes("--ak-smoke-test")||origin!=="https://ak-browser-fixture.invalid")throw Error("Browser fixture is CI-smoke only.");
    isolated.protocol.handle("https",request=>{
      const next=new URL(request.url).pathname==="/next";
      return new Response(`<html><body><h1 id="heading">${next?"Next page":"Browser fixture"}</h1><input id="query" type="text"><input id="password" type="password"><input class="duplicate"><input class="duplicate"><button id="apply" type="button" onclick="document.getElementById('result').textContent='Applied '+document.getElementById('query').value">Apply</button><div id="result"></div><button id="send" type="submit">Send payment</button></body></html>`,{headers:{"content-type":"text/html"}});
    });
  }
  const win=new BrowserWindow({width:1100,height:800,show:true,title:"AK Controlled Browser · "+origin,
    webPreferences:{session:isolated,nodeIntegration:false,contextIsolation:true,sandbox:true,webSecurity:true,devTools:false}});
  const page:OwnedPage={window:win,owner:key,origin,busy:false};pages.set(id,page);
  const sameOrigin=(value:string)=>{try{return new URL(browserURL(value)).origin===origin;}catch{return false;}};
  win.webContents.setWindowOpenHandler(()=>({action:"deny"}));
  win.webContents.on("will-navigate",(event,url)=>{if(!sameOrigin(url))event.preventDefault();});
  win.webContents.on("will-redirect",(event,url)=>{if(!sameOrigin(url))event.preventDefault();});
  win.webContents.on("will-frame-navigate",(event)=>{if(!sameOrigin(event.url))event.preventDefault();});
  win.on("page-title-updated",event=>event.preventDefault());
  win.on("closed",()=>{pages.delete(id);void isolated.clearStorageData();});
  try{await win.loadURL(url);if(owner()!==key||win.isDestroyed()||win.webContents.getURL()!==url)throw Error("Browser owner or exact page changed during load.");}
  catch(error){if(!win.isDestroyed())win.destroy();throw error;}
  return {app:"browser",session_id:id,page_url:url,title:win.getTitle()};
}

export async function runBrowserStep(step:BrowserStep,allowed:()=>boolean,deadline:number):Promise<Record<string,unknown>>{
  const page=pages.get(step.session_id);
  if(!page||page.window.isDestroyed()||page.owner!==owner()||page.origin!==new URL(step.page_url).origin||page.busy)throw Error("Approved browser session unavailable or busy.");
  const win=page.window,wc=win.webContents;
  if(wc.getURL()!==step.page_url||!win.isVisible()||win.isMinimized())throw Error("Approved browser page changed or hidden.");
  page.busy=true;let revoked=false;
  const active=()=>allowed()&&Date.now()<deadline&&page.owner===owner()&&!win.isDestroyed();
  const timer=setInterval(()=>{if(!active()){revoked=true;if(!win.isDestroyed())win.destroy();}},25);
  const evaluate=async(fn:Function)=>{
    if(!active())throw Error("Browser execution revoked.");
    return wc.executeJavaScriptInIsolatedWorld(177,[{code:`(${fn.toString()})(${JSON.stringify(step)})`}]);
  };
  try{
    if(!active())throw Error("Browser execution revoked.");
    let result:Record<string,unknown>;
    if(step.operation==="navigate"){
      await wc.loadURL(step.url!);
      if(!active()||wc.getURL()!==step.url)throw Error("Exact navigation did not verify.");
      result={verified:true,method:"browser_exact_navigation"};
    }else{
      result=await evaluate(browserDOMAction) as Record<string,unknown>;
      if(step.operation==="click"){
        let verified=false;
        while(active()){
          try{verified=await evaluate(browserPostcondition)===true;}catch{if(!active())throw Error("Browser execution revoked.");}
          if(verified)break;
          await new Promise(resolve=>setTimeout(resolve,50));
        }
        if(!verified)throw Error("Click dispatched but its approved postcondition did not verify; effects may remain.");
        result={verified:true,method:"browser_exact_url_and_visible_text",click_dispatched:true};
      }
    }
    if(!active()||result.verified!==true)throw Error("Browser step did not verify.");
    return {...result,session_id:step.session_id};
  }catch(error){if(revoked)throw Error("Browser execution revoked; previous effects are not rolled back.");throw error;}
  finally{
    // Poll completion can win the same tick as the watchdog. Never cancel the
    // watchdog without independently closing a revoked/expired page.
    if(!active()&&!win.isDestroyed())win.destroy();
    clearInterval(timer);page.busy=false;
  }
}

export async function runControlledBrowserSmoke(){
  if(!process.argv.includes("--ak-smoke-test"))throw Error("Browser fixture is CI-smoke only.");
  const previous=owner;owner=()=>"ci-browser-owner";
  const base="https://ak-browser-fixture.invalid/";
  try{
    const page=await openPage(base,true),common={app:"browser" as const,session_id:page.session_id,page_url:base};
    const deadline=Date.now()+10000;
    const filled=await runBrowserStep({...common,operation:"fill",selector:"#query",text:"AK World"},()=>true,deadline);
    if(filled.verified!==true)throw Error("Browser fill smoke failed.");
    const read=await runBrowserStep({...common,operation:"read",selector:"#query"},()=>true,deadline);
    if(read.text!=="AK World")throw Error("Browser readback smoke failed.");
    for(const selector of ["#password",".duplicate"]){
      let rejected=false;try{await runBrowserStep({...common,operation:"fill",selector,text:"blocked"},()=>true,deadline);}catch{rejected=true;}
      if(!rejected)throw Error("Browser credential/ambiguous field did not fail closed.");
    }
    let rejected=false;try{await runBrowserStep({...common,operation:"click",selector:"#send",expected_selector:"#result",expected_text:"Paid",after_url:base},()=>true,deadline);}catch{rejected=true;}
    if(!rejected)throw Error("Browser commit control did not fail closed.");
    const clicked=await runBrowserStep({...common,operation:"click",selector:"#apply",expected_selector:"#result",expected_text:"Applied AK World",after_url:base},()=>true,deadline);
    if(clicked.verified!==true||clicked.method!=="browser_exact_url_and_visible_text")throw Error("Browser click postcondition smoke failed.");
    await runBrowserStep({...common,operation:"navigate",url:base+"next"},()=>true,deadline);
    const next=await runBrowserStep({...common,page_url:base+"next",operation:"read",selector:"#heading"},()=>true,deadline);
    if(next.text!=="Next page")throw Error("Browser navigation smoke failed.");
    let live=true;
    const stop=setTimeout(()=>{live=false;},80);
    let cancelled=false;
    try{await runBrowserStep({...common,page_url:base+"next",operation:"click",selector:"#apply",expected_selector:"#result",expected_text:"Never appears",after_url:base+"next"},()=>live,deadline);}catch{cancelled=!live;}finally{clearTimeout(stop);}
    if(!cancelled||controlledBrowserInventory().length!==0)throw Error("Browser Stop smoke failed.");
    console.log("AK_CONTROLLED_BROWSER_SMOKE=PASS fill=readback click=postcondition navigation=exact stop=revoked private=blocked");
  }finally{closeControlledBrowsers();owner=previous;}
}
