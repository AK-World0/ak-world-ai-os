import { validateBrowserStep, type BrowserStep } from "./browser-workflow";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import type { ActionExecutionResult } from "./types";

export type GUIStep = NativeGUIStep | BrowserStep;
export interface NativeGUIStep { app: "notepad" | "calculator" | "paint" | "explorer" | "word" | "excel" | "powerpoint" | "edge" | "chrome"; pid: number; process_start_ms: number; window_title: string;
  operation: "inspect" | "focus" | "read" | "set_value" | "invoke";
  automation_id?: string; control_type?: "Edit" | "Document" | "Button" | "Text"; text?: string; }
const CALCULATOR_BUTTONS = /^(num[0-9]Button|plusButton|minusButton|multiplyButton|divideButton|equalButton|clearButton|decimalSeparatorButton)$/;
export function validateGUIPlan(payload: Record<string, unknown>): GUIStep[] {
  if (Object.keys(payload).some(key => key !== "steps") || !Array.isArray(payload.steps) ||
      !payload.steps.length || payload.steps.length > 20) throw new Error("GUI plan requires 1-20 scoped steps.");
  return payload.steps.map((raw) => {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new Error("Invalid GUI step.");
    if ((raw as Record<string,unknown>).app === "browser") return validateBrowserStep(raw as Record<string,unknown>);
    const step = raw as NativeGUIStep;
    if (Object.keys(step).some(key => !["app", "pid", "process_start_ms", "window_title", "operation", "automation_id", "control_type", "text"].includes(key)) ||
        !["notepad", "calculator", "paint", "explorer", "word", "excel", "powerpoint", "edge", "chrome"].includes(step.app) || !Number.isSafeInteger(step.pid) || step.pid < 1 || step.pid > 2147483647 ||
        !Number.isSafeInteger(step.process_start_ms) || step.process_start_ms < 1 ||
        typeof step.window_title !== "string" || !step.window_title.length || step.window_title.length > 512 ||
        !["inspect", "focus", "read", "set_value", "invoke"].includes(step.operation)) throw new Error("Invalid GUI scope.");
    if (step.automation_id !== undefined && (typeof step.automation_id !== "string" ||
        !/^[A-Za-z0-9_.:-]{0,100}$/.test(step.automation_id))) throw new Error("Invalid control identifier.");
    if (step.control_type !== undefined && !["Edit", "Document", "Button", "Text"].includes(step.control_type)) throw new Error("Invalid control type.");
    if (["read", "set_value", "invoke"].includes(step.operation) && !step.control_type) throw new Error("Exact control type required.");
    if (step.operation === "set_value" && (step.app !== "notepad" || step.control_type !== "Edit" ||
        typeof step.text !== "string" || Buffer.byteLength(step.text) > 2000)) throw new Error("Only bounded Notepad Edit values may be changed.");
    if (step.operation !== "set_value" && step.text !== undefined) throw new Error("Unexpected GUI text.");
    if (step.operation === "invoke" && (step.app !== "calculator" || step.control_type !== "Button" ||
        !CALCULATOR_BUTTONS.test(step.automation_id || ""))) throw new Error("Only calculator arithmetic buttons may be invoked.");
    return { ...step };
  });
}

// Office, Explorer and browser scopes support inspection/focus/read only; no navigation, sends or document writes.
// Fixed program, JSON stdin only. No arbitrary shell, keystrokes, coordinates, URLs or external sends.
export const UIA_SCRIPT = String.raw`
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$s = [Console]::In.ReadToEnd() | ConvertFrom-Json
$p = Get-Process -Id $s.pid -ErrorAction Stop
$started = ([DateTimeOffset]$p.StartTime.ToUniversalTime()).ToUnixTimeMilliseconds()
if ($started -ne $s.process_start_ms) { throw 'Approved process identity changed' }
if ($p.MainWindowTitle.TrimStart('*') -cne ([string]$s.window_title).TrimStart('*')) { throw 'Approved document/window changed' }
$allowed = @{notepad=@('notepad');calculator=@('CalculatorApp','Calculator');paint=@('mspaint','PaintApp');explorer=@('explorer');word=@('WINWORD');excel=@('EXCEL');powerpoint=@('POWERPNT');edge=@('msedge');chrome=@('chrome')}
if ($p.ProcessName -notin $allowed[$s.app]) { throw 'Target process differs from approved app' }
if ($p.SessionId -ne (Get-Process -Id $PID).SessionId) { throw 'Target outside current desktop session' }
$cim = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $s.pid)
$owner = Invoke-CimMethod -InputObject $cim -MethodName GetOwnerSid
if ($owner.Sid -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value) { throw 'Target belongs to another owner' }
$u = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$condition = New-Object System.Windows.Automation.PropertyCondition($u::ProcessIdProperty, [int]$s.pid)
$roots = $u::RootElement.FindAll($scope::Children, $condition)
if ($roots.Count -ne 1) { throw 'Expected one unambiguous approved application window' }
$root = $roots[0]
if ($root.Current.IsOffscreen -or -not $root.Current.IsEnabled) { throw 'Approved window is not visible/enabled' }
if ($s.operation -eq 'focus') {
  $root.SetFocus()
  $focused = $u::FocusedElement
  if ($focused.Current.ProcessId -ne $s.pid) { throw 'Focus verification failed' }
  @{verified=$true;method='uia_focus_process';pid=$s.pid} | ConvertTo-Json -Compress
  exit
}
if ($s.operation -eq 'inspect') {
  $controls = $root.FindAll($scope::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
  $items = @()
  foreach ($control in $controls) {
    if ($items.Count -ge 60) { break }
    if ($control.Current.IsPassword -or $control.Current.IsOffscreen -or $control.Current.ProcessId -ne $s.pid) { continue }
    $items += @{automation_id=$control.Current.AutomationId;control_type=$control.Current.ControlType.ProgrammaticName;name=$control.Current.Name.Substring(0,[Math]::Min(100,$control.Current.Name.Length))}
  }
  @{verified=$true;method='uia_scoped_inspection';pid=$s.pid;controls=$items} | ConvertTo-Json -Depth 5 -Compress
  exit
}
$types = @{Edit=[System.Windows.Automation.ControlType]::Edit;Document=[System.Windows.Automation.ControlType]::Document;Button=[System.Windows.Automation.ControlType]::Button;Text=[System.Windows.Automation.ControlType]::Text}
$type = $types[$s.control_type]
$byType = New-Object System.Windows.Automation.PropertyCondition($u::ControlTypeProperty,$type)
if ($s.automation_id) {
  $byId = New-Object System.Windows.Automation.PropertyCondition($u::AutomationIdProperty,[string]$s.automation_id)
  $condition = New-Object System.Windows.Automation.AndCondition($byType,$byId)
} else { $condition = $byType }
$matches = $root.FindAll($scope::Descendants,$condition)
if ($matches.Count -ne 1) { throw 'Control missing or ambiguous' }
$control = $matches[0]
if ($control.Current.ProcessId -ne $s.pid -or $control.Current.IsPassword -or $control.Current.IsOffscreen -or -not $control.Current.IsEnabled) { throw 'Control scope/state rejected' }
if ($s.operation -eq 'set_value') {
  $pattern = $control.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
  if ($pattern.Current.IsReadOnly) { throw 'Read-only control' }
  $pattern.SetValue([string]$s.text)
  if ($pattern.Current.Value -cne [string]$s.text) { throw 'Value roundtrip mismatch' }
  @{verified=$true;method='uia_value_roundtrip';pid=$s.pid} | ConvertTo-Json -Compress
} elseif ($s.operation -eq 'read') {
  $pattern = $null
  if ($control.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$pattern)) { $text = $pattern.Current.Value }
  elseif ($control.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$pattern)) { $text = $pattern.DocumentRange.GetText(2000) }
  else { $text = $control.Current.Name }
  @{verified=$true;method='uia_control_read';pid=$s.pid;text=$text.Substring(0,[Math]::Min(2000,$text.Length))} | ConvertTo-Json -Compress
} elseif ($s.operation -eq 'invoke') {
  $pattern = $control.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
  $pattern.Invoke()
  # Invocation receipt is distinct from a verified calculation result. A subsequent read verifies output.
  @{verified=$true;method='uia_invoke_pattern_returned';pid=$s.pid;automation_id=$s.automation_id} | ConvertTo-Json -Compress
} else { throw 'Unsupported GUI operation' }
`;

export async function runUIAStep(step: GUIStep, allowed: () => boolean, deadline: number): Promise<Record<string, unknown>> {
  if (step.app === "browser") throw new Error("Controlled browser runner required.");
  if (process.platform !== "win32") throw new Error("Windows UI Automation required.");
  return new Promise((resolve, reject) => {
    if (!allowed()) return reject(new Error("GUI execution revoked."));
    const child = spawn("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", UIA_SCRIPT],
      { shell: false, windowsHide: true, stdio: ["pipe", "pipe", "pipe"] });
    let output = "", error = "", failure = "";
    const timer = setInterval(() => {
      if (!allowed() || Date.now() >= deadline) {
        failure = allowed() ? "GUI deadline exceeded." : "GUI execution revoked."; child.kill();
      }
    }, 25);
    child.stdout.setEncoding("utf8"); child.stderr.setEncoding("utf8");
    child.stdout.on("data", chunk => { output += chunk; if (Buffer.byteLength(output) > 16384) { failure = "GUI evidence exceeded limit."; child.kill(); } });
    child.stderr.on("data", chunk => { error = (error + chunk).slice(0, 600); });
    child.once("error", err => { clearInterval(timer); reject(err); });
    child.once("exit", code => {
      clearInterval(timer);
      if (code !== 0 || failure) return reject(new Error(failure || error || "GUI helper failed."));
      try {
        const result = JSON.parse(output);
        if (result.verified !== true || result.pid !== step.pid) throw new Error("Unverified GUI receipt.");
        resolve(result);
      } catch (err) { reject(err); }
    });
    child.stdin.end(JSON.stringify(step));
  });
}

export async function executeGUIWorkflow(payload: Record<string, unknown>, allowed: () => boolean,
  runner = runUIAStep, now = Date.now, timeoutMs = 30000, authorize: () => Promise<boolean> = async () => false): Promise<ActionExecutionResult> {
  const steps = validateGUIPlan(payload);
  const receipts: Record<string, unknown>[] = [];
  const planHash = createHash("sha256").update(JSON.stringify(steps)).digest("hex");
  const deadline = now() + Math.min(30000, timeoutMs);
  let errorMessage: string | undefined;
  let cancelled = false;
  for (const step of steps) {
    try {
      if (!allowed()) { cancelled = true; throw new Error("Emergency Stop revoked remaining GUI steps."); }
      if (now() >= deadline) throw new Error("GUI workflow deadline exceeded.");
      if (!await authorize() || !allowed() || now() >= deadline) {
        cancelled = true; throw new Error("GUI authorization/lease revoked before step.");
      }
      const receipt = await runner(step, allowed, deadline);
      if (receipt.verified !== true || (step.app === "browser" ? receipt.session_id !== step.session_id : receipt.pid !== step.pid)) throw new Error("GUI result failed verification.");
      // Bound combined command evidence, not only each helper output.
      if (Buffer.byteLength(JSON.stringify([...receipts, receipt])) > 6500) throw new Error("GUI command evidence budget exceeded.");
      receipts.push(receipt);
      if (!allowed()) { cancelled = true; throw new Error("Emergency Stop revoked remaining GUI steps."); }
    } catch (error) {
      cancelled ||= !allowed();
      errorMessage = error instanceof Error ? error.message.slice(0, 600) : "GUI step failed.";
      break;
    }
  }
  const verified = !errorMessage && receipts.length === steps.length;
  return { outcome: verified ? "success" : cancelled ? "cancelled" : "failed",
    result: { completed_steps: receipts.length, requested_steps: steps.length, receipts, plan_sha256: planHash },
    verification: { verified, method: "scoped_uia_step_receipts", effects_rolled_back: false }, errorMessage };
}

export function listGUIWindows(): Promise<Record<string, unknown>[]> {
  const script = String.raw`
$ErrorActionPreference='Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$session=(Get-Process -Id $PID).SessionId
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$aliases=@{notepad='notepad';CalculatorApp='calculator';Calculator='calculator';mspaint='paint';PaintApp='paint';explorer='explorer';WINWORD='word';EXCEL='excel';POWERPNT='powerpoint';msedge='edge';chrome='chrome'}
$items=@()
foreach ($p in (Get-Process | Where-Object {$_.ProcessName -in $aliases.Keys -and $_.SessionId -eq $session -and $_.MainWindowTitle})) {
  if ($items.Count -ge 20) { break }
  $cim=Get-CimInstance Win32_Process -Filter ('ProcessId=' + $p.Id)
  if ((Invoke-CimMethod -InputObject $cim -MethodName GetOwnerSid).Sid -ne $sid) { continue }
  if ($p.MainWindowTitle.Length -gt 512) { continue }
  $items+=@{pid=$p.Id;app=$aliases[$p.ProcessName];title=$p.MainWindowTitle;process_start_ms=([DateTimeOffset]$p.StartTime.ToUniversalTime()).ToUnixTimeMilliseconds()}
}
ConvertTo-Json -InputObject @($items) -Compress
`;
  return new Promise((resolve, reject) => {
    const child = spawn("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", script],
      {shell:false,windowsHide:true,stdio:["ignore","pipe","ignore"]});
    let output = "";
    const timer = setTimeout(() => {child.kill();reject(new Error("Window discovery timed out."));},8000);
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", chunk => {output += chunk;if(Buffer.byteLength(output)>16000)child.kill();});
    child.once("error", error => {clearTimeout(timer);reject(error);});
    child.once("exit", code => {
      clearTimeout(timer);
      try {if(code!==0)throw new Error("Window discovery failed.");const items=JSON.parse(output);
        if(!Array.isArray(items))throw new Error("Invalid window inventory.");resolve(items);
      } catch(error) {reject(error);}
    });
  });
}

