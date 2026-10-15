import { spawnSync } from "node:child_process";
import test from "node:test";
import assert from "node:assert/strict";
import { executeGUIWorkflow, validateGUIPlan, UIA_SCRIPT } from "./gui-workflow";
const steps = [
  {app:"calculator", pid:44, process_start_ms:1800000000000, window_title:"Calculator", operation:"invoke", automation_id:"num2Button", control_type:"Button"},
  {app:"notepad", pid:55, process_start_ms:1800000000000, window_title:"Untitled - Notepad", operation:"set_value", control_type:"Edit", text:"approved owner note"},
];
test("GUI rejects outside apps, arbitrary controls, ambiguous types and overlong plans", () => {
  for (const step of [{...steps[0],app:"terminal"}, {...steps[0],automation_id:"sendButton"},
    {...steps[1],control_type:undefined}, {...steps[1],pid:true}, {...steps[1],command:"whoami"}]) {
    assert.throws(() => validateGUIPlan({steps:[step]}));
  }
  assert.throws(() => validateGUIPlan({steps:Array(21).fill(steps[0])}));
});
test("Stop after an actual first effect reports partial evidence and never runs second app", async () => {
  let allowed = true; const calls: number[] = [];
  const result = await executeGUIWorkflow({steps}, () => allowed, async step => {
    calls.push(step.pid); allowed = false; return {verified:true,pid:step.pid};
  }, Date.now, 30000, async () => true);
  assert.deepEqual(calls,[44]); assert.equal(result.outcome,"cancelled");
  assert.equal(result.result.completed_steps,1); assert.equal(result.verification.verified,false);
  assert.equal(result.verification.effects_rolled_back,false);
});
test("grant revocation before next step fails closed; successful plan requires verified every-step evidence", async () => {
  let grants = 0, calls = 0;
  const result = await executeGUIWorkflow({steps}, () => true, async step => {
    calls++; return {verified:true,pid:step.pid};
  }, Date.now, 30000, async () => ++grants === 1);
  assert.equal(calls,1); assert.equal(result.outcome,"cancelled");
  const success = await executeGUIWorkflow({steps}, () => true, async step => ({verified:true,pid:step.pid}),
    Date.now, 30000, async () => true);
  assert.equal(success.outcome,"success"); assert.equal(success.result.completed_steps,2);
  const bad = await executeGUIWorkflow({steps}, () => true, async step => ({verified:false,pid:step.pid}),
    Date.now, 30000, async () => true);
  assert.equal(bad.outcome,"failed"); assert.equal(bad.result.completed_steps,0);
});


test("fixed UIA helper parses on Windows without executing owner effects", {skip:process.platform!=="win32"}, () => {
  const result = spawnSync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command",
    "$tokens=$null;$errors=$null;[System.Management.Automation.Language.Parser]::ParseInput([Console]::In.ReadToEnd(),[ref]$tokens,[ref]$errors)>$null;if($errors.Count){$errors|Out-String|Write-Error;exit 1}"],
    {input:UIA_SCRIPT,encoding:"utf8",timeout:10000});
  assert.equal(result.status,0,result.stderr);
});


test("broader app scopes permit reading but reject unimplemented writes and clicks", () => {
  for (const app of ["explorer", "word", "excel", "powerpoint", "edge", "chrome"]) {
    const scope = {...steps[1], app, operation:"read", text:undefined};
    delete scope.text;
    assert.equal(validateGUIPlan({steps:[scope]})[0].app, app);
    assert.throws(() => validateGUIPlan({steps:[{...scope, operation:"set_value", text:"send"}]}));
    assert.throws(() => validateGUIPlan({steps:[{...scope, operation:"invoke", control_type:"Button", automation_id:"sendButton"}]}));
  }
});
