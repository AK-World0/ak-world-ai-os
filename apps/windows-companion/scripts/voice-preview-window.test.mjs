import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import {stripTypeScriptTypes} from "node:module";

const main=fs.readFileSync(new URL("../src/main.ts",import.meta.url),"utf8");
const runtime=fs.readFileSync(new URL("../src/runtime/voice-recognition-preview.ts",import.meta.url),"utf8");
const {VoiceRecognitionPreview}=await import("data:text/javascript;base64,"+Buffer.from(stripTypeScriptTypes(runtime,{mode:"transform"})).toString("base64"));
function fixture() {
  const handlers=new Map(),events=[],timers=[];
  let minimized=false;
  const c={VoiceRecognitionPreview,identity:{apiBaseUrl:"https://test.invalid",tenantId:"t",deviceId:"d"},
    currentLocalSettings:{agent_enabled:true,emergency_stop:false,mic_muted:false,wake_name:"Astra"},
    isPaired:()=>true,avatarShouldBeVisible:()=>minimized,
    mainWindow:{webContents:{id:1},isDestroyed:()=>false,
      minimize(){minimized=true;events.push("minimized");},isMinimized:()=>minimized,
      restore(){minimized=false;events.push("restored");},show(){events.push("shown");},focus(){events.push("focused");}},
    avatarWindow:{webContents:{id:2},isDestroyed:()=>false},
    ipcMain:{handle:(name,fn)=>handlers.set(name,fn)},
    setInterval:()=>({unref(){}}),setTimeout:fn=>timers.push(fn)};
  const a=main.indexOf("    const recognitionPreview ="),b=main.indexOf("    const workClient =",a);
  assert.ok(a>0&&b>a);
  vm.runInNewContext(stripTypeScriptTypes(main.slice(a,b),{mode:"transform"}),c);
  return {c,events,timers,call:(name,id,...args)=>handlers.get("companion:voice-preview-"+name)({sender:{id}},...args)};
}
test("actual IPC arms while dashboard is visible, minimizes, suppresses greeting and reopens on result",()=>{
  const f=fixture();
  assert.equal(f.call("arm",1).status,"waiting");
  assert.deepEqual(f.events,["minimized"]);
  assert.equal(f.call("listening",2),true);
  assert.equal(f.call("intercept",2,"recognized phrase",false),true);
  f.timers.forEach(fn=>fn());
  assert.deepEqual(f.events,["minimized","restored","shown","focused"]);
  assert.equal(f.call("read",1).phrase,"recognized phrase");
  assert.equal(f.call("read",1).status,"ready");
  assert.equal(f.call("listening",2),false);
});
test("Stop, mute, offline, unpaired and non-dashboard callers cannot arm recording",()=>{
  for(const key of ["emergency_stop","mic_muted","agent_enabled","paired","sender"]){
    const f=fixture();
    if(key==="paired")f.c.isPaired=()=>false;
    else if(key!=="sender")f.c.currentLocalSettings[key]=key!=="agent_enabled";
    assert.equal(f.call("arm",key==="sender"?2:1).status,"off",key);
    assert.deepEqual(f.events,[],key);
  }
});
test("foreign renderers cannot inject or read a preview; Stop before return does not raise dashboard",()=>{
  const f=fixture();f.call("arm",1);
  assert.equal(f.call("intercept",3,"foreign",true),false);
  assert.equal(f.call("read",3).status,"off");
  assert.equal(f.call("intercept",2,"phrase",false),true);
  f.c.currentLocalSettings.emergency_stop=true;f.timers.forEach(fn=>fn());
  assert.deepEqual(f.events,["minimized"]);
  assert.equal(f.call("read",1).status,"off");
});
