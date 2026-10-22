/** Real Electron two-process lock test in a disposable profile, without windows or network. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawn} = require('node:child_process');
const electron = require('electron');
const folder = fs.mkdtempSync(path.join(os.tmpdir(),'ak-companion-lock-smoke-'));
const script = path.join(folder,'main.cjs');
const children = [];
fs.writeFileSync(script, `
const {app} = require('electron');
const {claimCompanionInstance} = require(process.env.AK_INSTANCE_HELPER);
app.setName('AK Companion Isolated Lock Smoke');
app.setPath('userData', process.env.AK_INSTANCE_PROFILE);
if (claimCompanionInstance(app, () => {console.log('SECOND_LAUNCH_REVEALED');})) {
  app.whenReady().then(() => console.log('OWNER_READY'));
  setInterval(() => { if (require('node:fs').existsSync(process.env.AK_INSTANCE_STOP)) app.exit(0); }, 50);
  setTimeout(() => app.quit(), 30000);
}
`);
function start() {
  const env = {...process.env, AK_INSTANCE_HELPER:path.resolve(__dirname,'../dist/runtime/single-instance.js'),
    AK_INSTANCE_PROFILE:path.join(folder,'profile'), AK_INSTANCE_STOP:path.join(folder,'stop')};
  delete env.ELECTRON_RUN_AS_NODE;
  const child=spawn(electron,[script],{env,stdio:['pipe','pipe','pipe']});
  const state={child,stdout:'',stderr:'',exited:false,code:null,error:null}; children.push(state);
  child.stdout.on('data',d=>state.stdout+=d);
  child.stderr.on('data',d=>state.stderr+=d);
  child.on('error',e=>state.error=e);
  child.on('exit',code=>{state.code=code;state.exited=true;});
  return state;
}
async function until(check,label) {
  const deadline=Date.now()+20000;
  while (!check()) {
    if (children.some(s=>s.error)) throw Error('Electron process start failed');
    if (Date.now()>deadline) throw Error(label+' timed out');
    await new Promise(r=>setTimeout(r,25));
  }
}
(async()=>{
  try {
    const owner=start();
    await until(()=>owner.stdout.includes('OWNER_READY'),'First owner');
    const duplicate=start();
    await until(()=>duplicate.exited && owner.stdout.includes('SECOND_LAUNCH_REVEALED'),'Duplicate handoff');
    assert.equal(owner.exited,false, 'Owner stays alive while rejecting duplicate');
    assert.equal(duplicate.code,0);
    assert.equal((owner.stdout.match(/OWNER_READY/g)||[]).length,1);
    assert.equal(duplicate.stdout.includes('OWNER_READY'),false);
    assert.equal(owner.stdout.includes('SECOND_LAUNCH_REVEALED'),true);
    fs.writeFileSync(path.join(folder,'stop'),'stop');
    await until(()=>owner.exited,'Owner smoke shutdown');
    assert.equal(owner.code,0);
    console.log('REAL_ELECTRON_SINGLE_OWNER_AND_SECOND_LAUNCH_HANDOFF=PASS');
  } finally {
    for(const s of children) if(!s.exited) s.child.kill();
    fs.rmSync(folder,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
})().catch(error=>{console.error(error.message);process.exitCode=1;});
