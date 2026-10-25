import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import {stripTypeScriptTypes} from "node:module";

const source=fs.readFileSync(new URL("../src/main.ts",import.meta.url),"utf8");
function fixture(){
  let dashboard=true,visible=true,destroyed=false,loads=0,cancels=0;
  const c={currentLocalSettings:{agent_enabled:true,emergency_stop:false},isPaired:()=>true,
    avatarPresenceEpoch:0,avatarMoveTimer:null,
    mainWindow:{isDestroyed:()=>false,isVisible:()=>dashboard,isMinimized:()=>false},
    voiceRequests:{cancelAll(){cancels++;}},streamingVoice:{cancelAll(){}},streamingTTS:{cancelAll(){}},
    avatarWindow:{isDestroyed:()=>destroyed,isVisible:()=>visible,
      webContents:{send(){}},hide(){visible=false;},showInactive(){visible=true;},destroy(){destroyed=true;}},
    loadAvatarWindow:async()=>{loads++;},clearInterval(){}};
  const a=source.indexOf("function dashboardOccupiesScreen()"),b=source.indexOf("function publishSnapshot()",a);
  vm.runInNewContext(stripTypeScriptTypes(source.slice(a,b),{mode:"transform"})+"\nthis.sync=syncAvatarPresence;",c);
  return {c,sync:()=>c.sync(),dashboard:v=>{dashboard=v;},state:()=>({visible,destroyed,loads,cancels})};
}
test("reading dashboard activity hides live presence without cancelling capture or recreating renderer",async()=>{
  const f=fixture();const original=f.c.avatarWindow;
  await f.sync();assert.deepEqual(f.state(),{visible:false,destroyed:false,loads:0,cancels:0});
  f.dashboard(false);await f.sync();assert.equal(f.c.avatarWindow,original);
  assert.deepEqual(f.state(),{visible:true,destroyed:false,loads:0,cancels:0});
  f.dashboard(true);await f.sync();f.dashboard(false);await f.sync();
  assert.equal(f.c.avatarWindow,original);assert.equal(f.state().cancels,0);
});
test("first dashboard does not create the voice renderer before desktop reveal",async()=>{
  const f=fixture();f.c.avatarWindow=null;await f.sync();assert.equal(f.state().loads,0);
  f.dashboard(false);await f.sync();assert.equal(f.state().loads,1);
});
test("Offline, Stop and lost pairing cancel and destroy even while dashboard is open",async()=>{
  for(const mode of ["offline","stop","unpaired"]){
    const f=fixture();if(mode==="offline")f.c.currentLocalSettings.agent_enabled=false;
    if(mode==="stop")f.c.currentLocalSettings.emergency_stop=true;
    if(mode==="unpaired")f.c.isPaired=()=>false;
    await f.sync();assert.equal(f.state().destroyed,true,mode);assert.equal(f.state().cancels,1,mode);
    assert.equal(f.c.avatarWindow,null,mode);
  }
});

test("dashboard opened during actual renderer load preserves the hidden runtime; Stop during load destroys it",async()=>{
  for(const stop of [false,true]){
    const f=fixture();f.c.avatarWindow=null;f.dashboard(false);
    let loaded;const pending=new Promise(resolve=>{loaded=resolve;});
    let destroyed=false,visible=false;
    f.c.BrowserWindow=class {
      constructor(){this.webContents={send(){}};}
      setAlwaysOnTop(){} setVisibleOnAllWorkspaces(){} setIgnoreMouseEvents(){} on(){}
      loadFile(){return pending;} isDestroyed(){return destroyed;} isVisible(){return visible;}
      hide(){visible=false;} showInactive(){visible=true;} destroy(){destroyed=true;}
    };
    Object.assign(f.c,{avatarBounds:()=>({}),APP_NAME:"test",path:{join:()=>"preload.js"},
      __dirname:"test",rendererFile:()=>"avatar.html",SMOKE_MODE:false});
    const a=source.indexOf("async function loadAvatarWindow("),b=source.indexOf("function configureAvatarMicrophonePermission()",a);
    vm.runInNewContext(stripTypeScriptTypes(source.slice(a,b),{mode:"transform"}),f.c);
    const loading=f.sync();f.dashboard(true);
    if(stop)f.c.currentLocalSettings.emergency_stop=true;
    await f.sync();loaded();await loading;
    assert.equal(destroyed,stop);assert.equal(visible,false);
    if(!stop){f.dashboard(false);await f.sync();assert.equal(visible,true);}
  }
});
