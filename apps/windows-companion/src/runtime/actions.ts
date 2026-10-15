import { runBrowserStep } from "./browser-runtime";
import { executeGUIWorkflow, runUIAStep } from "./gui-workflow";
import { createHash } from "node:crypto";
import { readFile, writeFile, stat, open, access } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { shell } from "electron";
import { MAX_TEXT_RESULT_BYTES } from "./config";
import { knownWindowsApp, requireAllowedPath, SUPPORTED_ACTIONS } from "./policy";
import type { ActionExecutionResult, DeviceCommandEvent } from "./types";

function sha256(value: Buffer | string): string {
  return createHash("sha256").update(value).digest("hex");
}

function spawnWindows(exe: string, args: string[], stdin?: string): Promise<{ stdout: string; stderr: string }> {
  return new Promise((resolve, reject) => {
    const child = spawn(exe, args, {
      windowsHide: true,
      shell: false,
      stdio: ["pipe", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk) => {
      stdout += chunk;
      if (Buffer.byteLength(stdout) > MAX_TEXT_RESULT_BYTES) {
        stdout = Buffer.from(stdout).subarray(0, MAX_TEXT_RESULT_BYTES).toString("utf8");
      }
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk;
      if (Buffer.byteLength(stderr) > 2048) {
        stderr = Buffer.from(stderr).subarray(0, 2048).toString("utf8");
      }
    });
    child.once("error", reject);
    child.once("exit", (code) => {
      if (code === 0) resolve({ stdout, stderr });
      else reject(new Error(stderr || `${exe} exited with code ${code}`));
    });
    if (stdin !== undefined) child.stdin.end(stdin);
    else child.stdin.end();
  });
}

async function executeAppLaunch(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  const app = knownWindowsApp(payload.app);
  const child = spawn(app.exe, app.args, {
    windowsHide: false,
    shell: false,
    detached: true,
    stdio: "ignore",
  });

  await new Promise<void>((resolve, reject) => {
    child.once("spawn", resolve);
    child.once("error", reject);
  });

  child.unref();
  return {
    outcome: "success",
    result: { app: app.label },
    verification: { verified: true, method: "process_spawned", pid: child.pid ?? null },
  };
}

async function executeClipboardRead(): Promise<ActionExecutionResult> {
  const { stdout } = await spawnWindows(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
  );
  return {
    outcome: "success",
    result: {
      text: stdout,
      bytes: Buffer.byteLength(stdout),
      sha256: sha256(stdout),
    },
    verification: { verified: true, method: "clipboard_read" },
  };
}

async function executeClipboardWrite(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  if (typeof payload.text !== "string") throw new Error("clipboard.write requires text.");
  if (Buffer.byteLength(payload.text) > MAX_TEXT_RESULT_BYTES) {
    throw new Error("Clipboard V1 write is limited to 4096 bytes.");
  }
  await spawnWindows(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command", "$input | Set-Clipboard"],
    payload.text,
  );
  const { stdout } = await spawnWindows(
    "powershell.exe",
    ["-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
  );
  const verified = sha256(stdout.replace(/\r?\n$/, "")) === sha256(payload.text);
  return {
    outcome: verified ? "success" : "failed",
    result: { bytes: Buffer.byteLength(payload.text), sha256: sha256(payload.text) },
    verification: { verified, method: "clipboard_roundtrip_sha256" },
    errorMessage: verified ? undefined : "Clipboard verification mismatch.",
  };
}

async function executeDesktopNote(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  const name = payload.filename;
  const text = payload.text;
  if (typeof name !== "string" || !/^[A-Za-z0-9][A-Za-z0-9 _-]{0,45}\.txt$/.test(name)) {
    throw new Error("Only safe .txt file names are allowed.");
  }
  if (typeof text !== "string" || !text.trim() || Buffer.byteLength(text) > 1800) {
    throw new Error("Note must contain 1-1800 UTF-8 bytes.");
  }
  const roots = [
    process.env.OneDrive ? path.join(process.env.OneDrive, "Desktop") : "",
    path.join(os.homedir(), "Desktop"),
  ].filter(Boolean);
  let root = "";
  for (const item of roots) {
    try { await access(item); root = item; break; } catch {}
  }
  if (!root) throw new Error("Windows Desktop folder is unavailable.");
  const destination = requireAllowedPath(path.join(root, name));
  const handle = await open(destination, "wx", 0o600);
  try { await handle.writeFile(text, { encoding: "utf8" }); }
  finally { await handle.close(); }
  const actual = await readFile(destination);
  const verified = sha256(actual) === sha256(text);
  return {
    outcome: verified ? "success" : "failed",
    result: { filename: name, bytes: actual.length, sha256: sha256(actual) },
    verification: { verified, method: "new_desktop_note_sha256" },
    errorMessage: verified ? undefined : "Desktop note contents did not verify.",
  };
}

async function executeFileRead(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  const filePath = requireAllowedPath(payload.path);
  const data = await readFile(filePath);
  const clipped = data.subarray(0, MAX_TEXT_RESULT_BYTES);
  return {
    outcome: "success",
    result: {
      path: filePath,
      text: clipped.toString("utf8"),
      bytes: data.length,
      truncated: data.length > clipped.length,
      sha256: sha256(data),
    },
    verification: { verified: true, method: "file_read_sha256", sha256: sha256(data) },
  };
}

async function executeFileWrite(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  const filePath = requireAllowedPath(payload.path);
  if (typeof payload.text !== "string") throw new Error("file.write requires text.");
  if (Buffer.byteLength(payload.text) > MAX_TEXT_RESULT_BYTES) {
    throw new Error("File V1 write is limited to 4096 bytes.");
  }
  await writeFile(filePath, payload.text, "utf8");
  const written = await readFile(filePath);
  const verified = sha256(written) === sha256(payload.text);
  return {
    outcome: verified ? "success" : "failed",
    result: { path: filePath, bytes: written.length, sha256: sha256(written) },
    verification: { verified, method: "file_write_sha256", sha256: sha256(written) },
    errorMessage: verified ? undefined : "File verification mismatch.",
  };
}

async function executeFileDelete(payload: Record<string, unknown>): Promise<ActionExecutionResult> {
  const filePath = requireAllowedPath(payload.path);
  await stat(filePath);
  await shell.trashItem(filePath);
  let exists = true;
  try {
    await stat(filePath);
  } catch {
    exists = false;
  }
  return {
    outcome: exists ? "failed" : "success",
    result: { path: filePath, moved_to_recycle_bin: !exists },
    verification: { verified: !exists, method: "path_absent_after_recycle_bin" },
    errorMessage: exists ? "File still exists after recycle-bin request." : undefined,
  };
}

const DIRECT_OWNER_ACTIONS = new Set([
  "app.launch",
  "clipboard.read",
  "clipboard.write",
  "file.read",
]);

export async function executeLocalOwnerAction(
  action: string,
  payload: Record<string, unknown> = {},
): Promise<ActionExecutionResult> {
  if (!DIRECT_OWNER_ACTIONS.has(action)) {
    return {
      outcome: "failed",
      result: { supported: false, action_type: action },
      verification: { verified: false, method: "owner_action_requires_governed_lease" },
      errorMessage: `Action ${action} requires the governed server command/approval path.`,
    };
  }

  try {
    switch (action) {
      case "app.launch":
        return await executeAppLaunch(payload);
      case "clipboard.read":
        return await executeClipboardRead();
      case "clipboard.write":
        return await executeClipboardWrite(payload);
      case "file.read":
        return await executeFileRead(payload);
      default:
        throw new Error("Unsupported direct owner action.");
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "Windows owner action failed.";
    return {
      outcome: "failed",
      result: {},
      verification: { verified: false, method: "runtime_error" },
      errorMessage: message.slice(0, 1800),
    };
  }
}

export async function executeDeviceAction(event: DeviceCommandEvent, allowed: () => boolean = () => false, authorizeGUI: () => Promise<boolean> = async () => false): Promise<ActionExecutionResult> {
  const action = event.payload.action_type;
  if (!SUPPORTED_ACTIONS.has(action)) {
    return {
      outcome: "failed",
      result: { supported: false, action_type: action },
      verification: { verified: false, method: "unsupported_action" },
      errorMessage: `Action ${action} is not supported by Windows Companion V1.`,
    };
  }

  try {
    switch (action) {
      case "gui.workflow":
        if (event.payload.capability !== "device.commands.execute" || event.payload.risk_level !== "P3") {
          throw new Error("GUI workflow requires the approved governed command capability.");
        }
        return await executeGUIWorkflow(event.payload.payload, allowed, (step,active,deadline)=>step.app==="browser"?runBrowserStep(step,active,deadline):runUIAStep(step,active,deadline), Date.now,
          Math.max(0, new Date(event.payload.expires_at).getTime() - Date.now()), authorizeGUI);
      case "app.launch":
        return await executeAppLaunch(event.payload.payload);
      case "clipboard.read":
        return await executeClipboardRead();
      case "clipboard.write":
        return await executeClipboardWrite(event.payload.payload);
      case "note.create":
        return await executeDesktopNote(event.payload.payload);
      case "file.read":
        return await executeFileRead(event.payload.payload);
      case "file.write":
        return await executeFileWrite(event.payload.payload);
      case "file.delete":
        return await executeFileDelete(event.payload.payload);
      default:
        throw new Error("Unsupported action.");
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : "Windows action failed.";
    return {
      outcome: "failed",
      result: {},
      verification: { verified: false, method: "runtime_error" },
      errorMessage: message.slice(0, 1800),
    };
  }
}


