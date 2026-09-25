import path from "node:path";
import { app, BrowserWindow, ipcMain, Menu, nativeImage, Notification, screen, session, Tray } from "electron";
import { claimPairing } from "./runtime/api";
import { APP_NAME } from "./runtime/config";
import { IdentityStore } from "./runtime/identity";
import { notificationDisplayText } from "./runtime/notifications";
import { RealtimeClient } from "./runtime/realtime";
import { deviceVoiceRequest } from "./runtime/voice";
import type { CompanionSnapshot, CompanionStatus, DeviceNotificationEvent, StoredIdentity } from "./runtime/types";

let mainWindow: BrowserWindow | null = null;
let avatarWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let identityStore: IdentityStore;
let identity: StoredIdentity;
let realtime: RealtimeClient | null = null;
let status: CompanionStatus = "unpaired";
let lastError: string | undefined;
let lastConnectedAt: string | undefined;
let avatarMoveTimer: NodeJS.Timeout | null = null;
let avatarRoamTimer: NodeJS.Timeout | null = null;
let avatarAtRight = true;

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
  avatarWindow?.webContents.send("companion:snapshot", value);
  tray?.setToolTip(`${APP_NAME} — ${value.status}`);

  if (value.paired) {
    if (avatarWindow && !avatarWindow.isVisible()) avatarWindow.showInactive();
  } else {
    avatarWindow?.hide();
  }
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
    const finish = (value: boolean) => {
      if (settled) return;
      settled = true;
      clearTimeout(timeout);
      resolve(value);
    };
    const notification = new Notification({ title: content.title, body: content.body, silent: false });
    timeout = setTimeout(() => finish(false), 5000);
    notification.once("show", () => finish(true));
    notification.once("failed", () => finish(false));
    notification.on("click", () => {
      mainWindow?.show();
      mainWindow?.focus();
    });
    try {
      notification.show();
    } catch {
      finish(false);
    }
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
  mainWindow.once("ready-to-show", () => {
    if (!isPaired()) mainWindow?.show();
  });

  mainWindow.on("close", (event) => {
    if (!app.isQuitting) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
}

function avatarBounds() {
  const display = screen.getPrimaryDisplay();
  const width = 360;
  const height = Math.min(760, Math.max(560, display.workArea.height - 28));
  const x = display.workArea.x + display.workArea.width - width - 18;
  const y = display.workArea.y + display.workArea.height - height - 8;
  return { x, y, width, height };
}

function createAvatarWindow(): void {
  const bounds = avatarBounds();
  avatarWindow = new BrowserWindow({
    ...bounds,
    show: false,
    frame: false,
    transparent: true,
    backgroundColor: "#00000000",
    hasShadow: false,
    resizable: false,
    movable: true,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    skipTaskbar: true,
    focusable: false,
    alwaysOnTop: true,
    title: `${APP_NAME} Avatar`,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  avatarWindow.setAlwaysOnTop(true, "floating");
  avatarWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: false });
  avatarWindow.setIgnoreMouseEvents(true, { forward: true });

  void avatarWindow.loadFile(path.join(__dirname, "../src/renderer/avatar.html"));
  avatarWindow.once("ready-to-show", () => {
    if (isPaired()) avatarWindow?.showInactive();
  });
  avatarWindow.on("closed", () => {
    avatarWindow = null;
  });
}

function configureAvatarMicrophonePermission(): void {
  session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
    const avatarOwnsRequest = avatarWindow?.webContents.id === webContents.id;
    callback(permission === "media" && avatarOwnsRequest);
  });
}

function animateAvatarTo(targetX: number): void {
  if (!avatarWindow || avatarWindow.isDestroyed()) return;
  if (avatarMoveTimer) clearInterval(avatarMoveTimer);

  const [startX, startY] = avatarWindow.getPosition();
  const totalFrames = 88;
  let frame = 0;
  avatarWindow.webContents.send("companion:avatar-motion", "walking");

  avatarMoveTimer = setInterval(() => {
    if (!avatarWindow || avatarWindow.isDestroyed()) {
      if (avatarMoveTimer) clearInterval(avatarMoveTimer);
      avatarMoveTimer = null;
      return;
    }

    frame += 1;
    const t = Math.min(1, frame / totalFrames);
    const eased = 0.5 - Math.cos(Math.PI * t) / 2;
    const x = Math.round(startX + (targetX - startX) * eased);
    avatarWindow.setPosition(x, startY, false);

    if (t >= 1) {
      if (avatarMoveTimer) clearInterval(avatarMoveTimer);
      avatarMoveTimer = null;
      avatarWindow.webContents.send("companion:avatar-motion", "idle");
    }
  }, 28);
}

function roamAvatar(): void {
  if (!avatarWindow || avatarWindow.isDestroyed() || !avatarWindow.isVisible()) return;
  const display = screen.getDisplayMatching(avatarWindow.getBounds());
  const [currentX] = avatarWindow.getPosition();
  const width = avatarWindow.getBounds().width;
  const leftX = display.workArea.x + 18;
  const rightX = display.workArea.x + display.workArea.width - width - 18;
  const targetX = avatarAtRight ? leftX : rightX;
  avatarAtRight = !avatarAtRight;
  if (Math.abs(currentX - targetX) > 4) animateAvatarTo(targetX);
}

function scheduleAvatarRoam(): void {
  // Deliberately disabled until the real rigged avatar engine owns locomotion.
  // Sliding a static image across the desktop is not accepted as human movement.
  if (avatarRoamTimer) clearInterval(avatarRoamTimer);
  avatarRoamTimer = null;
}

function createTray(): void {
  tray = new Tray(nativeImage.createEmpty());
  const menu = Menu.buildFromTemplate([
    {
      label: "Open Companion Settings",
      click: () => {
        mainWindow?.show();
        mainWindow?.focus();
      },
    },
    {
      label: "Show Executive Companion",
      click: () => avatarWindow?.showInactive(),
    },
    { type: "separator" },
    {
      label: "Quit",
      click: () => {
        app.isQuitting = true;
        realtime?.stop();
        app.quit();
      },
    },
  ]);
  tray.setContextMenu(menu);
  tray.on("double-click", () => {
    mainWindow?.show();
    mainWindow?.focus();
  });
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
    avatarWindow?.showInactive();
    return snapshot();
  });

  ipcMain.handle("companion:disconnect", async () => {
    realtime?.stop();
    realtime = null;
    identity = await identityStore.clearPairing(identity);
    setStatus("unpaired");
    avatarWindow?.hide();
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

  ipcMain.handle("companion:show", () => {
    mainWindow?.show();
    mainWindow?.focus();
  });

  createWindow();
  createAvatarWindow();
  configureAvatarMicrophonePermission();
  createTray();
  await startRealtime();
  scheduleAvatarRoam();
});

app.on("window-all-closed", () => {
  // The Executive Companion remains active in the tray and avatar presence.
});

app.on("will-quit", () => {
  realtime?.stop();
  if (avatarMoveTimer) clearInterval(avatarMoveTimer);
  if (avatarRoamTimer) clearInterval(avatarRoamTimer);
});
