import path from "node:path";
import { app, BrowserWindow, ipcMain, Menu, nativeImage, Notification, Tray } from "electron";
import { claimPairing } from "./runtime/api";
import { APP_NAME } from "./runtime/config";
import { IdentityStore } from "./runtime/identity";
import { notificationDisplayText } from "./runtime/notifications";
import { RealtimeClient } from "./runtime/realtime";
import { deviceVoiceRequest } from "./runtime/voice";
import type { CompanionSnapshot, CompanionStatus, DeviceNotificationEvent, StoredIdentity } from "./runtime/types";

let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let identityStore: IdentityStore;
let identity: StoredIdentity;
let realtime: RealtimeClient | null = null;
let status: CompanionStatus = "unpaired";
let lastError: string | undefined;
let lastConnectedAt: string | undefined;

function isPaired(): boolean {
  return Boolean(identity?.deviceId && identity?.tenantId && identity?.secretPrefix);
}

function snapshot(): CompanionSnapshot {
  const login = app.getLoginItemSettings();
  return {
    status,
    paired: isPaired(),
    deviceId: identity?.deviceId,
    tenantId: identity?.tenantId,
    secretPrefix: identity?.secretPrefix,
    apiBaseUrl: identity?.apiBaseUrl,
    lastError,
    lastConnectedAt,
    autostart: login.openAtLogin,
  };
}

function publishSnapshot(): void {
  const value = snapshot();
  mainWindow?.webContents.send("companion:snapshot", value);
  tray?.setToolTip(`${APP_NAME} — ${value.status}`);
}

function setStatus(next: CompanionStatus, error?: string): void {
  status = next;
  lastError = error;
  if (next === "online") lastConnectedAt = new Date().toISOString();
  publishSnapshot();
}

async function showExecutiveNotification(event: DeviceNotificationEvent): Promise<boolean> {
  if (!Notification.isSupported()) return false;
  const content = notificationDisplayText(event);
  return await new Promise<boolean>((resolve) => {
    let settled = false;
    let timeout: NodeJS.Timeout;
    const finish = (value: boolean) => { if (settled) return; settled = true; clearTimeout(timeout); resolve(value); };
    const notification = new Notification({ title: content.title, body: content.body, silent: false });
    timeout = setTimeout(() => finish(false), 5000);
    notification.once("show", () => finish(true));
    notification.once("failed", () => finish(false));
    notification.on("click", () => { mainWindow?.show(); mainWindow?.focus(); });
    try { notification.show(); } catch { finish(false); }
  });
}

async function startRealtime(): Promise<void> {
  realtime?.stop();
  realtime = null;
  if (!isPaired()) {
    setStatus("unpaired");
    return;
  }
  const secret = await identityStore.loadSecret();
  if (!secret) {
    setStatus("error", "Secure device credential is unavailable. Pair this device again.");
    return;
  }
  realtime = new RealtimeClient(identity, secret, setStatus, showExecutiveNotification);
  realtime.start();
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 560,
    height: 820,
    minWidth: 420,
    minHeight: 600,
    show: false,
    title: APP_NAME,
    backgroundColor: "#07111f",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  void mainWindow.loadFile(path.join(__dirname, "../src/renderer/index.html"));
  mainWindow.once("ready-to-show", () => mainWindow?.show());
  mainWindow.on("close", (event) => {
    if (!app.isQuitting) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
}

function createTray(): void {
  tray = new Tray(nativeImage.createEmpty());
  const menu = Menu.buildFromTemplate([
    { label: "Open Executive Companion", click: () => mainWindow?.show() },
    { type: "separator" },
    { label: "Quit", click: () => {
      app.isQuitting = true;
      realtime?.stop();
      app.quit();
    } },
  ]);
  tray.setContextMenu(menu);
  tray.on("double-click", () => mainWindow?.show());
  publishSnapshot();
}

declare global {
  namespace Electron {
    interface App {
      isQuitting?: boolean;
    }
  }
}

app.whenReady().then(async () => {
  app.setName(APP_NAME);
  if (process.platform === "win32") app.setAppUserModelId("com.akworld.executivecompanion");
  identityStore = new IdentityStore(app.getPath("userData"));
  identity = await identityStore.loadIdentity();

  ipcMain.handle("companion:get-snapshot", () => snapshot());

  ipcMain.handle("companion:claim-pairing", async (_event, token: unknown) => {
    if (typeof token !== "string" || token.trim().length < 20) {
      throw new Error("Enter a valid pairing token.");
    }
    const result = await claimPairing(identity, token);
    await identityStore.saveSecret(result.device_secret);
    identity = {
      ...identity,
      deviceId: result.device_id,
      tenantId: result.tenant_id,
      secretPrefix: result.secret_prefix,
    };
    await identityStore.saveIdentity(identity);
    await startRealtime();
    return snapshot();
  });

  ipcMain.handle("companion:disconnect", async () => {
    realtime?.stop();
    realtime = null;
    identity = await identityStore.clearPairing(identity);
    setStatus("unpaired");
    return snapshot();
  });

  ipcMain.handle("companion:set-autostart", (_event, enabled: unknown) => {
    const value = enabled === true;
    app.setLoginItemSettings({ openAtLogin: value });
    publishSnapshot();
    return snapshot();
  });


  ipcMain.handle("companion:voice-profile", async () => {
    const secret = await identityStore.loadSecret();
    if (!secret) throw new Error("Secure device credential is unavailable.");
    return deviceVoiceRequest(identity, secret, "profile", "GET");
  });
  ipcMain.handle("companion:voice-profile-update", async (_event, payload: unknown) => {
    const secret = await identityStore.loadSecret();
    if (!secret) throw new Error("Secure device credential is unavailable.");
    return deviceVoiceRequest(identity, secret, "profile", "PUT", payload);
  });
  ipcMain.handle("companion:voice-transcribe", async (_event, payload: unknown) => {
    const secret = await identityStore.loadSecret();
    if (!secret) throw new Error("Secure device credential is unavailable.");
    return deviceVoiceRequest(identity, secret, "transcribe", "POST", payload);
  });
  ipcMain.handle("companion:voice-turn", async (_event, payload: unknown) => {
    const secret = await identityStore.loadSecret();
    if (!secret) throw new Error("Secure device credential is unavailable.");
    return deviceVoiceRequest(identity, secret, "turn", "POST", payload);
  });

  ipcMain.handle("companion:show", () => mainWindow?.show());

  createWindow();
  createTray();
  await startRealtime();
});

app.on("window-all-closed", () => {
  // Keep the tray/background Companion alive when all windows are closed.
});
