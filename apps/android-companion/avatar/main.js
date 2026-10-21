import { HumanAvatarRuntime } from '../../windows-companion/src/renderer/avatar-runtime.js';
import { avatarState } from './state.mjs';
const status=document.getElementById('status');
let runtime;
try { runtime=new HumanAvatarRuntime(document.getElementById('avatar'),status); runtime.setPresentationMode('dashboard'); }
catch { status.textContent='3D rendering unavailable on this device. Voice controls remain available.'; }
let requested=null,loaded=null,pending=false,latest=avatarState();
async function loadRequested() {
  if(pending||!runtime)return;
  pending=true;
  try {
    while(requested!==loaded){
      const family=requested;
      if(family==='robot')await runtime.loadRobotAsset('godot','blue','AK Nova');
      else await runtime.loadBundledHuman(family);
      loaded=family;
      apply();
    }
  } catch { runtime.clearModel(); loaded=null; status.textContent='3D avatar could not be loaded. Take offline and try again.'; }
  finally { pending=false; }
}
function apply(){
  if(!runtime)return;
  runtime.setScale(latest.scale);runtime.setMovement(latest.movement);runtime.setState(latest.state);
  const speaking=['speaking','greeting'].includes(latest.state);
  runtime.setSpeechLevel(speaking?latest.level:0);
  runtime.setSpeechViseme(speaking?latest.viseme:{});
}
window.companionAvatar=Object.freeze({
  update(value){latest=avatarState(value);requested=latest.family;apply();if(requested!==loaded)void loadRequested();},
  diagnostics(){return {...(runtime?.diagnostics()||{}),requested,loaded,pending};},
});
