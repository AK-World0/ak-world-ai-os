import { copyFile, mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import { app, BrowserWindow, ipcMain, Menu, nativeImage, Notification, screen, session, Tray, dialog } from "electron";
import { claimPairing } from "./runtime/api";
import { APP_NAME } from "./runtime/config";
import { IdentityStore } from "./runtime/identity";
import { notificationDisplayText } from "./runtime/notifications";
import { RealtimeClient } from "./runtime/realtime";
import { deviceVoiceRequest } from "./runtime/voice";
import type { CompanionSnapshot, CompanionStatus, DeviceNotificationEvent, StoredIdentity } from "./runtime/types";


const AK_RIGGED_AVATAR_MODEL_MAX_BYTES = 80 * 1024 * 1024;

type LocalAvatarModelMetadata = {
  schema_version: 1;
  original_name: string;
  stored_file: string;
  format: "vrm" | "glb";
  size_bytes: number;
  sha256: string;
  imported_at: string;
};

type PublicAvatarModelInfo = {
  installed: boolean;
  original_name?: string;
  format?: "vrm" | "glb";
  size_bytes?: number;
  sha256?: string;
  imported_at?: string;
};

function avatarModelDirectory(): string {
  return path.join(app.getPath("userData"), "rigged-avatars");
}

function avatarMetadataPath(): string {
  return path.join(avatarModelDirectory(), "active-model.json");
}

async function readAvatarModelMetadata(): Promise<LocalAvatarModelMetadata | null> {
  try {
    const raw = await readFile(avatarMetadataPath(), "utf8");
    const value = JSON.parse(raw) as LocalAvatarModelMetadata;
    if (
      value.schema_version !== 1 ||
      !value.stored_file ||
      (value.format !== "vrm" && value.format !== "glb")
    ) {
      return null;
    }
    return value;
  } catch {
    return null;
  }
}

function publicAvatarInfo(value: LocalAvatarModelMetadata | null): PublicAvatarModelInfo {
  if (!value) return { installed: false };
  return {
    installed: true,
    original_name: value.original_name,
    format: value.format,
    size_bytes: value.size_bytes,
    sha256: value.sha256,
    imported_at: value.imported_at,
  };
}

async function getPublicAvatarModelInfo(): Promise<PublicAvatarModelInfo> {
  const meta = await readAvatarModelMetadata();
  if (!meta) return { installed: false };

  const modelPath = path.join(avatarModelDirectory(), meta.stored_file);
  try {
    const info = await stat(modelPath);
    if (!info.isFile() || info.size !== meta.size_bytes) return { installed: false };
  } catch {
    return { installed: false };
  }

  return publicAvatarInfo(meta);
}

async function importRiggedAvatarModel(): Promise<PublicAvatarModelInfo> {
  const picked = await dialog.showOpenDialog({
    title: "Import corporate rigged avatar",
    properties: ["openFile"],
    filters: [
      { name: "Rigged avatar model", extensions: ["vrm", "glb"] },
    ],
  });

  if (picked.canceled || picked.filePaths.length !== 1) {
    return getPublicAvatarModelInfo();
  }

  const source = picked.filePaths[0];
  const extension = path.extname(source).toLowerCase();
  if (extension !== ".vrm" && extension !== ".glb") {
    throw new Error("Only .vrm or .glb rigged avatar files are allowed.");
  }

  const sourceStat = await stat(source);
  if (!sourceStat.isFile() || sourceStat.size < 1024) {
    throw new Error("Selected avatar model is invalid.");
  }
  if (sourceStat.size > AK_RIGGED_AVATAR_MODEL_MAX_BYTES) {
    throw new Error("Avatar model is larger than the 80 MB local safety limit.");
  }

  const format: "vrm" | "glb" = extension === ".vrm" ? "vrm" : "glb";
  const dir = avatarModelDirectory();
  await mkdir(dir, { recursive: true });

  const storedFile = `active-avatar.${format}`;
  const destination = path.join(dir, storedFile);
  await copyFile(source, destination);

  const bytes = await readFile(destination);
  const sha256 = createHash("sha256").update(bytes).digest("hex");

  const metadata: LocalAvatarModelMetadata = {
    schema_version: 1,
    original_name: path.basename(source),
    stored_file: storedFile,
    format,
    size_bytes: bytes.length,
    sha256,
    imported_at: new Date().toISOString(),
  };

  await writeFile(
    avatarMetadataPath(),
    `${JSON.stringify(metadata, null, 2)}\n`,
    { encoding: "utf8", mode: 0o600 },
  );

  const oldExtension = format === "vrm" ? "glb" : "vrm";
  await rm(path.join(dir, `active-avatar.${oldExtension}`), { force: true });

  return publicAvatarInfo(metadata);
}

async function readRiggedAvatarPayload(): Promise<{
  info: PublicAvatarModelInfo;
  base64: string;
} | null> {
  const meta = await readAvatarModelMetadata();
  if (!meta) return null;

  const modelPath = path.join(avatarModelDirectory(), meta.stored_file);
  const bytes = await readFile(modelPath);

  if (bytes.length !== meta.size_bytes) {
    throw new Error("Stored avatar model failed integrity-size validation.");
  }

  const sha256 = createHash("sha256").update(bytes).digest("hex");
  if (sha256 !== meta.sha256) {
    throw new Error("Stored avatar model failed integrity validation.");
  }

  return {
    info: publicAvatarInfo(meta),
    base64: bytes.toString("base64"),
  };
}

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

  ipcMain.handle(
    "companion:avatar-model-info",
    async () => getPublicAvatarModelInfo(),
  );

  ipcMain.handle(
    "companion:avatar-import-model",
    async () => {
      const info = await importRiggedAvatarModel();
      avatarWindow?.webContents.send("companion:avatar-model-changed", info);
      mainWindow?.webContents.send("companion:avatar-model-changed", info);
      return info;
    },
  );

  ipcMain.handle(
    "companion:avatar-model-payload",
    async () => readRiggedAvatarPayload(),
  );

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
