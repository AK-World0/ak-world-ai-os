import os from "node:os";
import path from "node:path";

export const SUPPORTED_ACTIONS = new Set([
  "gui.workflow",
  "app.launch",
  "clipboard.read",
  "clipboard.write",
  "file.read",
  "note.create",
  "file.write",
  "file.delete",
]);

export function allowedRoots(): string[] {
  const home = os.homedir();
  return [
    ...(process.env.OneDrive ? [path.resolve(path.join(process.env.OneDrive, "Desktop"))] : []),
    path.resolve(path.join(home, "Desktop")),
    path.resolve(path.join(home, "Documents")),
    path.resolve(path.join(home, "Downloads")),
  ];
}

export function isAllowedPath(candidate: string, roots = allowedRoots()): boolean {
  const resolved = path.resolve(candidate);
  return roots.some((root) => {
    const normalizedRoot = path.resolve(root);
    return resolved === normalizedRoot || resolved.startsWith(normalizedRoot + path.sep);
  });
}

export function requireAllowedPath(candidate: unknown): string {
  if (typeof candidate !== "string" || candidate.trim().length === 0) {
    throw new Error("A local file path is required.");
  }
  const resolved = path.resolve(candidate.trim());
  if (!isAllowedPath(resolved)) {
    throw new Error("Path is outside the allowed Desktop/Documents/Downloads roots.");
  }
  return resolved;
}

export function knownWindowsApp(input: unknown): { exe: string; args: string[]; label: string } {
  if (typeof input !== "string") {
    throw new Error("A supported app alias is required.");
  }
  const key = input.trim().toLowerCase();
  const home = os.homedir();
  const apps: Record<string, { exe: string; args: string[]; label: string }> = {
    notepad: { exe: "notepad.exe", args: [], label: "Notepad" },
    calculator: { exe: "calc.exe", args: [], label: "Calculator" },
    explorer: { exe: "explorer.exe", args: [], label: "File Explorer" },
    paint: { exe: "mspaint.exe", args: [], label: "Paint" },
    browser: { exe: "explorer.exe", args: ["https://www.google.com/"], label: "Default Browser" },
    settings: { exe: "explorer.exe", args: ["ms-settings:"], label: "Windows Settings" },
    task_manager: { exe: "taskmgr.exe", args: [], label: "Task Manager" },
    snipping_tool: { exe: "SnippingTool.exe", args: [], label: "Snipping Tool" },
    downloads: { exe: "explorer.exe", args: [path.join(home, "Downloads")], label: "Downloads" },
    documents: { exe: "explorer.exe", args: [path.join(home, "Documents")], label: "Documents" },
    desktop: { exe: "explorer.exe", args: [path.join(home, "Desktop")], label: "Desktop" },
  };
  const app = apps[key];
  if (!app) {
    throw new Error("Unsupported app alias. This action is outside the Companion safe allowlist.");
  }
  return app;
}

