import os from "node:os";
import path from "node:path";

export const SUPPORTED_ACTIONS = new Set([
  "app.launch",
  "clipboard.read",
  "clipboard.write",
  "file.read",
  "file.write",
  "file.delete",
]);

export function allowedRoots(): string[] {
  const home = os.homedir();
  return [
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
  const apps: Record<string, { exe: string; args: string[]; label: string }> = {
    notepad: { exe: "notepad.exe", args: [], label: "Notepad" },
    calculator: { exe: "calc.exe", args: [], label: "Calculator" },
    explorer: { exe: "explorer.exe", args: [], label: "File Explorer" },
    paint: { exe: "mspaint.exe", args: [], label: "Paint" },
  };
  const app = apps[key];
  if (!app) {
    throw new Error("Unsupported app alias. Companion supports notepad, calculator, explorer, paint.");
  }
  return app;
}
