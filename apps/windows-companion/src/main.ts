import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import {
  app,
  BrowserWindow,
  dialog,
  ipcMain,
  Menu,
  nativeImage,
  Notification,
  screen,
  session,
  Tray,
} from "electron";
import { claimPairing } from "./runtime/api";
import { APP_NAME } from "./runtime/config";
import { IdentityStore } from "./runtime/identity";
import { notificationDisplayText } from "./runtime/notifications";
import { RealtimeClient } from "./runtime/realtime";
import { deviceVoiceRequest } from "./runtime/voice";
import type {
  CompanionSnapshot,
  CompanionStatus,
  DeviceNotificationEvent,
  StoredIdentity,
} from "./runtime/types";

type AvatarPosition = "left" | "right";

type LocalAgentSettings = {
  schema_version: 1;
  mic_muted: boolean;
  emergency_stop: boolean;
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  agent_enabled: boolean;
  avatar_scale: number;
  avatar_position: AvatarPosition;
  active_avatar_id: string;
  custom_model?: {
    original_name: string;
    stored_file: string;
    format: "vrm" | "glb";
    size_bytes: number;
    sha256: string;
    imported_at: string;
  } | null;
};

const DEFAULT_LOCAL_SETTINGS: LocalAgentSettings = {
  schema_version: 1,
  mic_muted: false,
  emergency_stop: false,
  quiet_hours_enabled: false,
  quiet_hours_start: "22:00",
  quiet_hours_end: "07:00",
  agent_enabled: false,
  avatar_scale: 100,
  avatar_position: "right",
  active_avatar_id: "executive_female_1",
  custom_model: null,
};

const MAX_CUSTOM_MODEL_BYTES = 100 * 1024 * 1024;
const SMOKE_MODE = process.argv.includes("--ak-smoke-test");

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
let currentLocalSettings: LocalAgentSettings = { ...DEFAULT_LOCAL_SETTINGS };

function isPaired(): boolean {
  return Boolean(identity?.deviceId && identity?.tenantId && identity?.secretPrefix);
}

function rendererFile(name: string): string {
  return path.join(app.getAppPath(), "dist-renderer", name);
}

function localSettingsPath(): string {
  return path.join(app.getPath("userData"), "agent-master-settings.json");
}

function customModelDirectory(): string {
  return path.join(app.getPath("userData"), "rigged-avatars");
}

async function loadLocalSettings(): Promise<LocalAgentSettings> {
  try {
    const raw = await readFile(localSettingsPath(), "utf8");
    const parsed = JSON.parse(raw) as Partial<LocalAgentSettings>;
    return {
      ...DEFAULT_LOCAL_SETTINGS,
      ...parsed,
      schema_version: 1,
      agent_enabled: parsed.agent_enabled === true,
      avatar_scale: Math.max(20, Math.min(180, Number(parsed.avatar_scale ?? 100) || 100)),
      avatar_position: parsed.avatar_position === "left" ? "left" : "right",
      custom_model: parsed.custom_model ?? null,
    };
  } catch {
    return { ...DEFAULT_LOCAL_SETTINGS };
  }
}

async function saveLocalSettings(next: LocalAgentSettings): Promise<void> {
  await mkdir(path.dirname(localSettingsPath()), { recursive: true });
  await writeFile(localSettingsPath(), `${JSON.stringify(next, null, 2)}\n`, {
    encoding: "utf8",
    mode: 0o600,
  });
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

function avatarShouldBeVisible(settings: LocalAgentSettings = currentLocalSettings): boolean {
  return isPaired() && settings.agent_enabled && !settings.emergency_stop;
}

function syncAvatarVisibility(settings: LocalAgentSettings = currentLocalSettings): void {
  currentLocalSettings = settings;
  if (!avatarWindow || avatarWindow.isDestroyed()) return;
  if (avatarShouldBeVisible(settings)) {
    if (!avatarWindow.isVisible()) avatarWindow.showInactive();
  } else {
    avatarWindow.hide();
  }
}

function publishSnapshot(): void {
  const value = snapshot();
  mainWindow?.webContents.send("companion:snapshot", value);
  avatarWindow?.webContents.send("companion:snapshot", value);
  tray?.setToolTip(`${APP_NAME} — ${value.status}`);
  syncAvatarVisibility();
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
    const notification = new Notification({
      title: content.title,
      body: content.body,
      silent: false,
    });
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

async function loadDashboardWindow(showDashboard = true): Promise<void> {
  mainWindow = new BrowserWindow({
    width: 1180,
    height: 820,
    minWidth: 900,
    minHeight: 640,
    show: false,
    title: `${APP_NAME} — Owner Dashboard`,
    backgroundColor: "#07111f",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  await mainWindow.loadFile(rendererFile("index.html"));
  if (!SMOKE_MODE && showDashboard) {
    mainWindow.show();
    mainWindow.focus();
  }

  mainWindow.on("close", (event) => {
    if (!app.isQuitting && !SMOKE_MODE) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
}

function avatarBounds(position: AvatarPosition): Electron.Rectangle {
  const display = screen.getPrimaryDisplay();
  const width = 430;
  const height = Math.min(820, Math.max(620, display.workArea.height - 24));
  const x =
    position === "left"
      ? display.workArea.x + 16
      : display.workArea.x + display.workArea.width - width - 16;
  const y = display.workArea.y + display.workArea.height - height - 6;
  return { x, y, width, height };
}

async function loadAvatarWindow(settings: LocalAgentSettings): Promise<void> {
  avatarWindow = new BrowserWindow({
    ...avatarBounds(settings.avatar_position),
    show: false,
    frame: false,
    transparent: true,
    backgroundColor: "#00000000",
    hasShadow: false,
    resizable: false,
    movable: false,
    minimizable: false,
    maximizable: false,
    fullscreenable: false,
    skipTaskbar: true,
    focusable: false,
    alwaysOnTop: true,
    title: `${APP_NAME} Agent`,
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

  await avatarWindow.loadFile(rendererFile("avatar.html"));
  if (!SMOKE_MODE) syncAvatarVisibility(settings);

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

async function animateAvatarPosition(position: AvatarPosition): Promise<void> {
  if (!avatarWindow || avatarWindow.isDestroyed()) return;

  const target = avatarBounds(position);
  const [startX, startY] = avatarWindow.getPosition();
  if (Math.abs(startX - target.x) < 4) return;

  if (avatarMoveTimer) clearInterval(avatarMoveTimer);
  avatarWindow.webContents.send("companion:avatar-motion", "walking");

  await new Promise<void>((resolve) => {
    const frames = 70;
    let frame = 0;
    avatarMoveTimer = setInterval(() => {
      if (!avatarWindow || avatarWindow.isDestroyed()) {
        if (avatarMoveTimer) clearInterval(avatarMoveTimer);
        avatarMoveTimer = null;
        resolve();
        return;
      }

      frame += 1;
      const t = Math.min(1, frame / frames);
      const eased = 0.5 - Math.cos(Math.PI * t) / 2;
      const x = Math.round(startX + (target.x - startX) * eased);
      avatarWindow.setPosition(x, startY, false);

      if (t >= 1) {
        if (avatarMoveTimer) clearInterval(avatarMoveTimer);
        avatarMoveTimer = null;
        avatarWindow.webContents.send("companion:avatar-motion", "idle");
        resolve();
      }
    }, 20);
  });
}

async function importCustomAvatarModel(): Promise<LocalAgentSettings> {
  const picked = await dialog.showOpenDialog({
    title: "Import a licensed rigged human avatar",
    properties: ["openFile"],
    filters: [{ name: "Rigged avatar", extensions: ["vrm", "glb"] }],
  });

  if (picked.canceled || picked.filePaths.length !== 1) {
    return loadLocalSettings();
  }

  const source = picked.filePaths[0];
  const extension = path.extname(source).toLowerCase();
  if (extension !== ".vrm" && extension !== ".glb") {
    throw new Error("Only .vrm and .glb rigged avatar files are accepted.");
  }

  const sourceStat = await stat(source);
  if (!sourceStat.isFile() || sourceStat.size < 1024) {
    throw new Error("Selected avatar model is invalid.");
  }
  if (sourceStat.size > MAX_CUSTOM_MODEL_BYTES) {
    throw new Error("Selected avatar exceeds the 100 MB local safety limit.");
  }

  const dir = customModelDirectory();
  await mkdir(dir, { recursive: true });
  const format: "vrm" | "glb" = extension === ".vrm" ? "vrm" : "glb";
  const storedFile = `active-custom.${format}`;
  const destination = path.join(dir, storedFile);
  await copyFile(source, destination);

  const bytes = await readFile(destination);
  const sha256 = createHash("sha256").update(bytes).digest("hex");

  const settings = await loadLocalSettings();
  const next: LocalAgentSettings = {
    ...settings,
    active_avatar_id: "custom",
    custom_model: {
      original_name: path.basename(source),
      stored_file: storedFile,
      format,
      size_bytes: bytes.length,
      sha256,
      imported_at: new Date().toISOString(),
    },
  };

  await saveLocalSettings(next);

  const old = format === "vrm" ? "glb" : "vrm";
  await rm(path.join(dir, `active-custom.${old}`), { force: true });

  mainWindow?.webContents.send("companion:local-settings", next);
  avatarWindow?.webContents.send("companion:local-settings", next);
  return next;
}

async function customAvatarPayload(): Promise<
  | {
      info: NonNullable<LocalAgentSettings["custom_model"]>;
      base64: string;
    }
  | null
> {
  const settings = await loadLocalSettings();
  const meta = settings.custom_model;
  if (!meta) return null;

  const modelPath = path.join(customModelDirectory(), meta.stored_file);
  const bytes = await readFile(modelPath);
  if (bytes.length !== meta.size_bytes) {
    throw new Error("Stored custom avatar failed size validation.");
  }

  const sha256 = createHash("sha256").update(bytes).digest("hex");
  if (sha256 !== meta.sha256) {
    throw new Error("Stored custom avatar failed integrity validation.");
  }

  return { info: meta, base64: bytes.toString("base64") };
}

function createTray(): void {
  tray = new Tray(nativeImage.createEmpty());
  const menu = Menu.buildFromTemplate([
    {
      label: "Open Owner Dashboard",
      click: () => {
        mainWindow?.show();
        mainWindow?.focus();
      },
    },
    {
      label: "Agent presence is controlled from the Owner Dashboard",
      enabled: false,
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

async function runSmokeCheck(): Promise<void> {
  if (!mainWindow || !avatarWindow) throw new Error("Smoke windows were not created.");

  const dashboardOk = await mainWindow.webContents.executeJavaScript(
    "Boolean(document.querySelector('#dashboard-root') && window.akCompanion && typeof window.akCompanion.getSnapshot === 'function')",
    true,
  );
  const avatarBridgeOk = await avatarWindow.webContents.executeJavaScript(
    "Boolean(document.querySelector('#avatar-canvas') && window.akCompanion && typeof window.akCompanion.voiceTurn === 'function' && typeof window.__akAvatarSmokeLoad === 'function')",
    true,
  );

  if (!dashboardOk || !avatarBridgeOk) {
    throw new Error(`Renderer smoke failed dashboard=${dashboardOk} avatarBridge=${avatarBridgeOk}`);
  }

  const diagnostics = await avatarWindow.webContents.executeJavaScript(
    "window.__akAvatarSmokeLoad()",
    true,
  ) as Record<string, unknown>;

  const skinnedMeshes = Number(diagnostics?.skinnedMeshes || 0);
  const texturedMaterials = Number(diagnostics?.texturedMaterials || 0);
  const bones = Number(diagnostics?.bones || 0);
  const loaded = diagnostics?.loaded === true;
  const vrm = diagnostics?.vrm === true;
  const relaxedPose = diagnostics?.relaxedPose === true;

  if (!loaded || !vrm || !relaxedPose || skinnedMeshes < 1 || texturedMaterials < 1 || bones < 10) {
    throw new Error(
      `Avatar physical smoke failed loaded=${loaded} vrm=${vrm} relaxed=${relaxedPose} skinned=${skinnedMeshes} textures=${texturedMaterials} bones=${bones}`,
    );
  }

  console.log(
    `AK_AVATAR_SMOKE=PASS skinned=${skinnedMeshes} textures=${texturedMaterials} bones=${bones}`,
  );
  console.log("AK_RUNTIME_SMOKE=PASS");
}

app.whenReady().then(async () => {
  try {
    app.setName(APP_NAME);
    if (process.platform === "win32") {
      app.setAppUserModelId("com.akworld.executivecompanion");
    }

    identityStore = new IdentityStore(app.getPath("userData"));
    identity = await identityStore.loadIdentity();
    const initialLocalSettings = await loadLocalSettings();
    currentLocalSettings = initialLocalSettings;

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
      syncAvatarVisibility();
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

    ipcMain.handle("companion:voice-synthesize", async (_event, payload: unknown) => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Secure device credential is unavailable.");
      return deviceVoiceRequest(identity, secret, "synthesize", "POST", payload);
    });

    ipcMain.handle("companion:voice-turn", async (_event, payload: unknown) => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Secure device credential is unavailable.");
      return deviceVoiceRequest(identity, secret, "turn", "POST", payload);
    });

    ipcMain.handle("companion:voice-briefing", async () => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Secure device credential is unavailable.");
      return deviceVoiceRequest(identity, secret, "briefing", "GET");
    });

    ipcMain.handle("companion:local-settings-get", () => loadLocalSettings());

    ipcMain.handle("companion:local-settings-update", async (_event, patch: unknown) => {
      if (!patch || typeof patch !== "object" || Array.isArray(patch)) {
        throw new Error("Invalid local setting payload.");
      }

      const current = await loadLocalSettings();
      const raw = patch as Record<string, unknown>;
      const next: LocalAgentSettings = {
        ...current,
        mic_muted:
          typeof raw.mic_muted === "boolean" ? raw.mic_muted : current.mic_muted,
        emergency_stop:
          typeof raw.emergency_stop === "boolean"
            ? raw.emergency_stop
            : current.emergency_stop,
        quiet_hours_enabled:
          typeof raw.quiet_hours_enabled === "boolean"
            ? raw.quiet_hours_enabled
            : current.quiet_hours_enabled,
        quiet_hours_start:
          typeof raw.quiet_hours_start === "string"
            ? raw.quiet_hours_start.slice(0, 5)
            : current.quiet_hours_start,
        quiet_hours_end:
          typeof raw.quiet_hours_end === "string"
            ? raw.quiet_hours_end.slice(0, 5)
            : current.quiet_hours_end,
        agent_enabled:
          typeof raw.agent_enabled === "boolean"
            ? raw.agent_enabled
            : current.agent_enabled,
        avatar_scale:
          typeof raw.avatar_scale === "number" && Number.isFinite(raw.avatar_scale)
            ? Math.max(20, Math.min(180, Math.round(raw.avatar_scale)))
            : current.avatar_scale,
        avatar_position:
          raw.avatar_position === "left" || raw.avatar_position === "right"
            ? raw.avatar_position
            : current.avatar_position,
        active_avatar_id:
          typeof raw.active_avatar_id === "string"
            ? raw.active_avatar_id.slice(0, 80)
            : current.active_avatar_id,
        custom_model: current.custom_model,
        schema_version: 1,
      };

      await saveLocalSettings(next);
      currentLocalSettings = next;
      mainWindow?.webContents.send("companion:local-settings", next);
      avatarWindow?.webContents.send("companion:local-settings", next);

      if (next.avatar_position !== current.avatar_position) {
        void animateAvatarPosition(next.avatar_position);
      }

      syncAvatarVisibility(next);
      return next;
    });

    ipcMain.handle("companion:avatar-import-model", () => importCustomAvatarModel());
    ipcMain.handle("companion:avatar-custom-payload", () => customAvatarPayload());

    ipcMain.handle("companion:show", () => {
      mainWindow?.show();
      mainWindow?.focus();
      return true;
    });

    ipcMain.handle("companion:hide-dashboard", () => {
      mainWindow?.hide();
      return true;
    });

    const openedAtLogin = app.getLoginItemSettings().wasOpenedAtLogin === true;
    const showDashboard = !openedAtLogin || !initialLocalSettings.agent_enabled;
    await loadDashboardWindow(showDashboard);
    await loadAvatarWindow(initialLocalSettings);
    configureAvatarMicrophonePermission();

    if (SMOKE_MODE) {
      await runSmokeCheck();
      app.isQuitting = true;
      app.quit();
      return;
    }

    createTray();
    await startRealtime();

    mainWindow?.webContents.send("companion:local-settings", initialLocalSettings);
    avatarWindow?.webContents.send("companion:local-settings", initialLocalSettings);
  } catch (error) {
    const message = error instanceof Error ? error.stack || error.message : String(error);
    console.error("AK_RUNTIME_FATAL", message);
    if (SMOKE_MODE) {
      process.exitCode = 1;
      app.quit();
    } else {
      dialog.showErrorBox(
        "AK Executive Companion could not start",
        error instanceof Error ? error.message : "Unknown startup error.",
      );
      app.quit();
    }
  }
});

app.on("window-all-closed", () => {
  // Stay alive in tray during normal operation.
});

app.on("will-quit", () => {
  realtime?.stop();
  if (avatarMoveTimer) clearInterval(avatarMoveTimer);
});
