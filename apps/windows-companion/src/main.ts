import { claimCompanionInstance } from "./runtime/single-instance";
import { VoiceRecognitionPreview } from "./runtime/voice-recognition-preview";
import { runProjectWorkbenchSmoke } from "./runtime/project-smoke";
import { ProjectWorkbench } from "./runtime/project-runtime";
import { runControlledBrowserSmoke, configureBrowserOwner, openControlledBrowser, controlledBrowserInventory, closeControlledBrowsers } from "./runtime/browser-runtime";
import { CompanionWorkClient } from "./runtime/work-api";
import { StreamingTTS } from "./runtime/streaming-tts";
import { listGUIWindows } from "./runtime/gui-workflow";
import { StreamingVoice } from "./runtime/streaming-voice";
import { createHash } from "node:crypto";
import { spawn } from "node:child_process";
import { appendFile, copyFile, mkdir, readFile, rm, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import {
  app,
  BrowserWindow,
  dialog,
  globalShortcut,
  ipcMain,
  Menu,
  nativeImage,
  Notification,
  screen,
  session,
  Tray,
} from "electron";
import { claimPairing } from "./runtime/api";
import { executeLocalOwnerAction } from "./runtime/actions";
import { APP_NAME } from "./runtime/config";
import { IdentityStore } from "./runtime/identity";
import { identityForConnectionTarget, requireConnectionHealth } from "./runtime/connection-target";
import { notificationDisplayText } from "./runtime/notifications";
import { RealtimeClient } from "./runtime/realtime";
import { CommandExecutionGate } from "./runtime/execution-gate";
import { deviceVoiceRequest } from "./runtime/voice";
import { VoiceRequestScope } from "./runtime/voice-request-scope";
const streamingVoice = new StreamingVoice();
const streamingTTS = new StreamingTTS();
const voiceRequests = new VoiceRequestScope();
import { knownWindowsApp } from "./runtime/policy";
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
  quiet_until?: number;
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  agent_enabled: boolean;
  owner_name: string;
  avatar_scale: number;
  avatar_position: AvatarPosition;
  active_avatar_id: string;
  assistant_name?: string;
  wake_name?: string;
  preferred_language?: string;
  last_startup_briefing?: string;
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
  owner_name: "Boss",
  avatar_scale: 45,
  avatar_position: "right",
  active_avatar_id: "ak_bot_blue",
  assistant_name: "Executive Companion",
  wake_name: "Astra",
  preferred_language: "roman_ur",
  custom_model: null,
};

const MAX_CUSTOM_MODEL_BYTES = 100 * 1024 * 1024;
const SMOKE_MODE = process.argv.includes("--ak-smoke-test");

let cancelCompanionWork = async (): Promise<void> => {};
let mainWindow: BrowserWindow | null = null;
let avatarWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let identityStore: IdentityStore;
let identity: StoredIdentity;
const browserOwnerKey=()=>identity?.deviceId&&identity?.tenantId?`${identity.apiBaseUrl}|${identity.tenantId}|${identity.deviceId}`:"";
configureBrowserOwner(browserOwnerKey);
let realtime: RealtimeClient | null = null;
let connectionChangePending = false;
const executionGate = new CommandExecutionGate();
const projectWorkbench = new ProjectWorkbench(async record => {
  const folder=path.join(app.getPath("userData"),"project-receipts");
  await mkdir(folder,{recursive:true,mode:0o700});
  await appendFile(path.join(folder,"events.jsonl"),JSON.stringify({at:new Date().toISOString(),...record})+"\n",{mode:0o600});
});
let status: CompanionStatus = "unpaired";
let lastError: string | undefined;
let lastConnectedAt: string | undefined;
let avatarMoveTimer: NodeJS.Timeout | null = null;
let avatarPresenceEpoch = 0;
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
      owner_name: typeof parsed.owner_name === "string" && parsed.owner_name.trim() ? parsed.owner_name.trim().slice(0, 60) : "Boss",
      avatar_scale: (() => {
        const rawScale = Math.max(20, Math.min(180, Number(parsed.avatar_scale ?? 45) || 45));
        const robotId = String(parsed.active_avatar_id || DEFAULT_LOCAL_SETTINGS.active_avatar_id);
        return robotId.startsWith("ak_bot_") && rawScale === 70 ? 45 : rawScale;
      })(),
      avatar_position: parsed.avatar_position === "left" ? "left" : "right",
      assistant_name: typeof parsed.assistant_name === "string" && parsed.assistant_name.trim() ? parsed.assistant_name.trim().slice(0, 60) : "Executive Companion",
      wake_name: typeof parsed.wake_name === "string" && parsed.wake_name.trim() ? parsed.wake_name.trim().slice(0, 40) : "Astra",
      preferred_language: ["en","roman_ur","ur","hi","zh"].includes(String(parsed.preferred_language)) ? parsed.preferred_language : "roman_ur",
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

function dashboardOccupiesScreen(): boolean {
  return Boolean(
    mainWindow &&
    !mainWindow.isDestroyed() &&
    mainWindow.isVisible() &&
    !mainWindow.isMinimized()
  );
}

function companionRuntimeAllowed(settings: LocalAgentSettings = currentLocalSettings): boolean {
  return isPaired() && settings.agent_enabled && !settings.emergency_stop;
}

function avatarShouldBeVisible(settings: LocalAgentSettings = currentLocalSettings): boolean {
  return (
    companionRuntimeAllowed(settings) &&
    !dashboardOccupiesScreen()
  );
}

async function destroyAvatarWindow(): Promise<void> {
  voiceRequests.cancelAll();
  streamingVoice.cancelAll();
  streamingTTS.cancelAll();
  avatarPresenceEpoch += 1;

  if (avatarMoveTimer) {
    clearInterval(avatarMoveTimer);
    avatarMoveTimer = null;
  }

  if (!avatarWindow || avatarWindow.isDestroyed()) {
    avatarWindow = null;
    return;
  }

  const target = avatarWindow;
  avatarWindow = null;

  try { target.webContents.send("companion:avatar-motion", "idle"); } catch {}
  try { target.hide(); } catch {}
  try { target.destroy(); } catch {}
}

async function syncAvatarPresence(
  settings: LocalAgentSettings = currentLocalSettings,
): Promise<void> {
  currentLocalSettings = settings;

  if (!companionRuntimeAllowed(settings)) {
    await destroyAvatarWindow();
    return;
  }

  if (!avatarWindow || avatarWindow.isDestroyed()) {
    // Dashboard-first: create the runtime only when the owner reveals the
    // live desktop presence. Subsequent dashboard inspection merely hides it.
    if (!avatarShouldBeVisible(settings)) return;
    const expectedEpoch = ++avatarPresenceEpoch;
    await loadAvatarWindow(settings, expectedEpoch);
    return;
  }

  avatarWindow.webContents.send("companion:local-settings", settings);
  if (avatarShouldBeVisible(settings)) {
    if (!avatarWindow.isVisible()) avatarWindow.showInactive();
  } else if (avatarWindow.isVisible()) {
    // Keep the explicitly activated microphone/session alive while the owner
    // reads activity. Offline and Emergency Stop still destroy the runtime.
    avatarWindow.hide();
  }
}

function publishSnapshot(): void {
  const value = snapshot();
  mainWindow?.webContents.send("companion:snapshot", value);
  avatarWindow?.webContents.send("companion:snapshot", value);
  tray?.setToolTip(`${APP_NAME} — ${value.status}`);
  void syncAvatarPresence();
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
      if (avatarWindow && !avatarWindow.isDestroyed() && avatarShouldBeVisible()) {
        avatarWindow.webContents.send("companion:executive-notification", { ...content, id: event.payload.notification_id, priority: event.payload.priority });
      }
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

  realtime = new RealtimeClient(identity, secret, setStatus, showExecutiveNotification, executionGate);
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
    backgroundColor: "#f5f8ff",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  await mainWindow.loadFile(rendererFile("index.html"));

  const resyncPresentation = () => {
    setTimeout(() => void syncAvatarPresence(currentLocalSettings), 40);
  };

  mainWindow.on("show", resyncPresentation);
  mainWindow.on("focus", resyncPresentation);
  mainWindow.on("restore", resyncPresentation);
  mainWindow.on("minimize", resyncPresentation);
  mainWindow.on("hide", resyncPresentation);

  if (!SMOKE_MODE && showDashboard) {
    mainWindow.show();
    mainWindow.focus();
  }

  mainWindow.on("close", (event) => {
    if (!app.isQuitting && !SMOKE_MODE) {
      event.preventDefault();
      mainWindow?.hide();
      resyncPresentation();
    }
  });
}

function avatarBounds(position: AvatarPosition): Electron.Rectangle {
  const display = screen.getPrimaryDisplay();
  const width = 300;
  const height = Math.min(560, Math.max(500, display.workArea.height - 180));
  const x =
    position === "left"
      ? display.workArea.x + 18
      : display.workArea.x + display.workArea.width - width - 18;
  const y = display.workArea.y + display.workArea.height - height - 8;
  return { x, y, width, height };
}

async function loadAvatarWindow(
  settings: LocalAgentSettings,
  expectedEpoch = avatarPresenceEpoch,
): Promise<void> {
  const createdWindow = new BrowserWindow({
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
      // Non-focusable desktop presence must keep VAD and speech animation clocks running.
      backgroundThrottling: false,
    },
  });

  avatarWindow = createdWindow;

  createdWindow.setAlwaysOnTop(true, "floating");
  createdWindow.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: false });
  createdWindow.setIgnoreMouseEvents(true, { forward: true });

  createdWindow.on("closed", () => {
    if (avatarWindow === createdWindow) avatarWindow = null;
  });

  await createdWindow.loadFile(rendererFile("avatar.html"));

  if (SMOKE_MODE) return;

  const stillCurrent =
    avatarWindow === createdWindow &&
    expectedEpoch === avatarPresenceEpoch &&
    companionRuntimeAllowed(currentLocalSettings);

  if (!stillCurrent) {
    try { createdWindow.hide(); } catch {}
    try { createdWindow.destroy(); } catch {}
    if (avatarWindow === createdWindow) avatarWindow = null;
    return;
  }

  createdWindow.webContents.send("companion:local-settings", currentLocalSettings);
  if (avatarShouldBeVisible(currentLocalSettings)) createdWindow.showInactive();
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

async function animateAvatarRoam(deltaX: number, durationMs = 1100): Promise<boolean> {
  if (!avatarWindow || avatarWindow.isDestroyed() || !avatarShouldBeVisible()) return false;
  const display = screen.getDisplayMatching(avatarWindow.getBounds());
  const [startX, startY] = avatarWindow.getPosition();
  const bounds = avatarWindow.getBounds();
  const minX = display.workArea.x + 10;
  const maxX = display.workArea.x + display.workArea.width - bounds.width - 10;
  const targetX = Math.max(minX, Math.min(maxX, startX + Math.round(deltaX)));
  if (Math.abs(targetX - startX) < 4) return false;

  if (avatarMoveTimer) clearInterval(avatarMoveTimer);
  avatarWindow.webContents.send("companion:avatar-motion", "walking");

  await new Promise<void>((resolve) => {
    const frames = Math.max(24, Math.round(durationMs / 20));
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
      avatarWindow.setPosition(Math.round(startX + (targetX - startX) * eased), startY, false);
      if (t >= 1) {
        if (avatarMoveTimer) clearInterval(avatarMoveTimer);
        avatarMoveTimer = null;
        avatarWindow.webContents.send("companion:avatar-motion", "idle");
        resolve();
      }
    }, 20);
  });
  return true;
}

type AvatarModelSlot = "female" | "male" | "robot" | "custom";

type AvatarModelMeta = {
  original_name: string;
  stored_file: string;
  format: "vrm" | "glb";
  size_bytes: number;
  sha256: string;
  imported_at: string;
  slot: AvatarModelSlot;
};

function normalizeAvatarModelSlot(value: unknown): AvatarModelSlot {
  return value === "female" || value === "male" || value === "robot"
    ? value
    : "custom";
}

function avatarSlotMetaPath(slot: AvatarModelSlot): string {
  return path.join(customModelDirectory(), `slot-${slot}.json`);
}

async function readAvatarSlotMeta(slot: AvatarModelSlot): Promise<AvatarModelMeta | null> {
  if (slot === "custom") {
    const settings = await loadLocalSettings();
    if (settings.custom_model) {
      return { ...settings.custom_model, slot: "custom" };
    }
  }

  try {
    const raw = await readFile(avatarSlotMetaPath(slot), "utf8");
    const parsed = JSON.parse(raw) as AvatarModelMeta;
    if (
      !parsed ||
      parsed.slot !== slot ||
      typeof parsed.stored_file !== "string" ||
      typeof parsed.sha256 !== "string"
    ) return null;
    return parsed;
  } catch {
    return null;
  }
}

async function importCustomAvatarModel(slotValue?: unknown): Promise<LocalAgentSettings> {
  const slot = normalizeAvatarModelSlot(slotValue);
  const title =
    slot === "female" ? "Import realistic female executive avatar" :
    slot === "male" ? "Import realistic male executive avatar" :
    slot === "robot" ? "Import custom rigged robot" :
    "Import licensed rigged avatar";

  const picked = await dialog.showOpenDialog({
    title,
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
  const storedFile = `slot-${slot}.${format}`;
  const destination = path.join(dir, storedFile);
  await copyFile(source, destination);

  const bytes = await readFile(destination);
  const sha256 = createHash("sha256").update(bytes).digest("hex");

  const meta: AvatarModelMeta = {
    original_name: path.basename(source),
    stored_file: storedFile,
    format,
    size_bytes: bytes.length,
    sha256,
    imported_at: new Date().toISOString(),
    slot,
  };

  await writeFile(
    avatarSlotMetaPath(slot),
    `${JSON.stringify(meta, null, 2)}
`,
    { encoding: "utf8", mode: 0o600 },
  );

  const oldFormat = format === "vrm" ? "glb" : "vrm";
  await rm(path.join(dir, `slot-${slot}.${oldFormat}`), { force: true });

  const settings = await loadLocalSettings();
  const activeAvatar =
    slot === "female" ? "human_female" :
    slot === "male" ? "human_male" :
    slot === "robot" ? "ak_bot_custom" :
    "custom";

  const next: LocalAgentSettings = {
    ...settings,
    active_avatar_id: activeAvatar,
    custom_model:
      slot === "custom"
        ? {
            original_name: meta.original_name,
            stored_file: meta.stored_file,
            format: meta.format,
            size_bytes: meta.size_bytes,
            sha256: meta.sha256,
            imported_at: meta.imported_at,
          }
        : settings.custom_model,
  };

  await saveLocalSettings(next);
  currentLocalSettings = next;
  mainWindow?.webContents.send("companion:local-settings", next);
  avatarWindow?.webContents.send("companion:local-settings", next);
  await syncAvatarPresence(next);
  return next;
}

async function customAvatarPayload(slotValue?: unknown): Promise<
  | { info: AvatarModelMeta; base64: string }
  | null
> {
  const slot = normalizeAvatarModelSlot(slotValue);
  const meta = await readAvatarSlotMeta(slot);
  if (!meta) return null;

  const modelPath = path.join(customModelDirectory(), meta.stored_file);
  const bytes = await readFile(modelPath);

  if (bytes.length !== meta.size_bytes) {
    throw new Error(`Stored ${slot} avatar failed size validation.`);
  }

  const sha256 = createHash("sha256").update(bytes).digest("hex");
  if (sha256 !== meta.sha256) {
    throw new Error(`Stored ${slot} avatar failed integrity validation.`);
  }

  return { info: meta, base64: bytes.toString("base64") };
}


async function takeCompanionOffline(emergency = false): Promise<void> {
  // Revoke before disk I/O so Stop cannot wait on a settings read.
  if (emergency) executionGate.setStopped(true);
  closeControlledBrowsers(); projectWorkbench.clear();
  void cancelCompanionWork();
  currentLocalSettings = {
    ...currentLocalSettings, agent_enabled: false,
    emergency_stop: emergency || currentLocalSettings.emergency_stop,
    mic_muted: emergency || currentLocalSettings.mic_muted,
  };
  await destroyAvatarWindow();
  const stored = await loadLocalSettings();
  const next: LocalAgentSettings = {
    ...stored,
    agent_enabled: false,
    mic_muted: emergency ? true : stored.mic_muted,
    emergency_stop: emergency ? true : stored.emergency_stop,
  };
  // Immediately revoke presence first. Persistence failures must never
  // leave an apparently stopped companion active in this session.
  currentLocalSettings = next;
  await destroyAvatarWindow();
  try { await saveLocalSettings(next); }
  finally {
    mainWindow?.webContents.send("companion:local-settings", next);
    rebuildTrayMenu();
  }
}

function rebuildTrayMenu(): void {
  if (!tray) return;
  const live =
    currentLocalSettings.agent_enabled === true &&
    currentLocalSettings.emergency_stop !== true;
  tray.setContextMenu(Menu.buildFromTemplate([
    {
      label: "Open Owner Dashboard",
      click: () => {
        mainWindow?.show();
        mainWindow?.focus();
        void syncAvatarPresence(currentLocalSettings);
      },
    },
    {
      label: live ? "Take Executive Agent Offline" : "Configure Agent & Make Live in Dashboard",
      click: () => {
        if (live) {
          void takeCompanionOffline(false).catch((error) =>
            console.error("AK_COMPANION_OFFLINE_FAILED", String(error)));
        } else {
          // No shortcut may silently bypass dashboard owner configuration.
          mainWindow?.show();
          mainWindow?.focus();
        }
      },
    },
    {
      label: "EMERGENCY STOP — mute and hide companion",
      click: () => {
        void takeCompanionOffline(true).catch((error) =>
          console.error("AK_COMPANION_EMERGENCY_STOP_FAILED", String(error)));
      },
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
  ]));
}

function createTray(): void {
  tray = new Tray(nativeImage.createEmpty());
  rebuildTrayMenu();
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
    "Boolean(document.querySelector('#dashboard-root') && window.akCompanion && typeof window.akCompanion.getSnapshot === 'function' && typeof window.__akDashboardAgentSmoke === 'function')",
    true,
  );
  const avatarBridgeOk = await avatarWindow.webContents.executeJavaScript(
    "Boolean(document.querySelector('#avatar-canvas') && window.akCompanion && typeof window.akCompanion.voiceTurn === 'function' && typeof window.__akAvatarSmokeLoad === 'function')",
    true,
  );

  if (!dashboardOk || !avatarBridgeOk) {
    throw new Error(`Renderer smoke failed dashboard=${dashboardOk} avatarBridge=${avatarBridgeOk}`);
  }

  const newDashboard = await mainWindow.webContents.executeJavaScript(
    'window.__akDashboardAgentSmoke("ak_bot_blue")', true,
  ) as Record<string, unknown>;
  if (newDashboard?.designVisible !== true || newDashboard?.previewLoaded !== true || newDashboard?.ownerPreviewIsIllustration !== true ||
      newDashboard?.rejectedMannequinBundled !== false) {
    throw new Error(`Enterprise dashboard visual smoke failed: ${JSON.stringify(newDashboard)}`);
  }
  const humanGate = await mainWindow.webContents.executeJavaScript(
    'window.__akDashboardAgentSmoke("human_female")', true,
  ) as Record<string, unknown>;
  if (humanGate?.rejectedMannequinBundled !== false || humanGate?.previewLoaded !== true) throw new Error("Rejected starter human fallback is not gated.");
  console.log("AK_ENTERPRISE_DASHBOARD_REDESIGN=PASS");
  console.log("AK_REJECTED_MANNEQUIN_ASSET_REMOVED=PASS");

  const voiceGate = await avatarWindow.webContents.executeJavaScript(
    "window.__akVoiceGateSmoke()", true,
  ) as Record<string, unknown>;
  if (voiceGate?.namedCommand !== true || voiceGate?.ambientIgnored !== true) {
    throw new Error(`Wake-first routing smoke failed: ${JSON.stringify(voiceGate)}`);
  }
  console.log("AK_VOICE_WAKE_GATE_SMOKE=PASS");
  const pcmWorklet = await avatarWindow.webContents.executeJavaScript("window.__akPCMWorkletSmoke()", true);
  if (pcmWorklet !== true) throw new Error("Packaged PCM worklet failed CSP/audio frame smoke.");
  console.log("AK_PCM_WORKLET_CSP_SMOKE=PASS");

  const diagnostics = await avatarWindow.webContents.executeJavaScript(
    "window.__akAvatarSmokeLoad()",
    true,
  ) as Record<string, unknown>;

  const skinnedMeshes = Number(diagnostics?.skinnedMeshes || 0);
  const texturedMaterials = Number(diagnostics?.texturedMaterials || 0);
  const bones = Number(diagnostics?.bones || 0);
  const parts = Number(diagnostics?.parts || 0);
  const loaded = diagnostics?.loaded === true;
  const vrm = diagnostics?.vrm === true;
  const procedural = diagnostics?.procedural === true;
  const expressive = diagnostics?.expressive === true;
  const animations = Number(diagnostics?.animations || 0);
  const relaxedPose = diagnostics?.relaxedPose === true;
  const inView = diagnostics?.inView === true;
  const validLegacyRobot = loaded && inView && procedural && relaxedPose && parts >= 12;
  const validExpressiveRobot =
    loaded && inView && expressive && relaxedPose && skinnedMeshes >= 1 && animations >= 8;
  const validCustomHuman = loaded && inView && vrm && relaxedPose && skinnedMeshes >= 1 && bones >= 10;

  if (!validLegacyRobot && !validExpressiveRobot && !validCustomHuman) {
    throw new Error(
      `Avatar smoke failed loaded=${loaded} inView=${inView} expressive=${expressive} animations=${animations} procedural=${procedural} parts=${parts} vrm=${vrm} relaxed=${relaxedPose} skinned=${skinnedMeshes} textures=${texturedMaterials} bones=${bones}`,
    );
  }

  console.log(
    `AK_AVATAR_SMOKE=PASS expressive=${expressive} animations=${animations} procedural=${procedural} parts=${parts} skinned=${skinnedMeshes} textures=${texturedMaterials} bones=${bones}`,
  );
  for (const gender of ["female", "male"]) {
    const humanResult = await avatarWindow.webContents.executeJavaScript(
      `window.__akAvatarSmokeHuman("${gender}")`, true,
    ) as Record<string, unknown>;
    if (humanResult?.loaded !== true || humanResult?.vrm !== true ||
        humanResult?.inView !== true || humanResult?.allScalesFullyVisible !== true || humanResult?.handsClearAcrossStates !== true || Number(humanResult?.bones || 0) < 10 ||
        Number(humanResult?.texturedMaterials || 0) < 1 ||
        Number(humanResult?.skinnedMeshes || 0) < 1 ||
        Number(humanResult?.phoneticMouthWeight || 0) < 0.8) {
      throw new Error(`Bundled ${gender} CC0 VRM smoke failed: ${JSON.stringify(humanResult)}`);
    }
    console.log(`AK_BUNDLED_CC0_${gender.toUpperCase()}=PASS`);
    if (gender === "female") {
      // Offline smoke avatar only: no owner desktop, documents, speech or credentials.
      const preview = await avatarWindow.webContents.capturePage();
      console.log("AK_HUMAN_POSE_PREVIEW=" + preview.resize({width:300}).toJPEG(75).toString("base64"));
    }
  }
  await runControlledBrowserSmoke();
  await runProjectWorkbenchSmoke();
  console.log("AK_RUNTIME_SMOKE=PASS");
}

const ownsCompanionSession = SMOKE_MODE || claimCompanionInstance(app, () => {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
});

if (ownsCompanionSession) app.whenReady().then(async () => {
  try {
    app.setName(APP_NAME);
    if (process.platform === "win32") {
      app.setAppUserModelId("com.akworld.executivecompanion");
    }

    identityStore = new IdentityStore(app.getPath("userData"));
    identity = await identityStore.loadIdentity();
    let initialLocalSettings = await loadLocalSettings();
    currentLocalSettings = initialLocalSettings;
    executionGate.setStopped(initialLocalSettings.emergency_stop);

    ipcMain.handle("companion:get-snapshot", () => snapshot());
    ipcMain.handle("companion:set-connection", async (_event, target: unknown) => {
      if (connectionChangePending) throw new Error("Connection check already running.");
      if (!isPaired()) throw new Error("Keep the existing pairing before changing connection.");
      if (currentLocalSettings.agent_enabled) throw new Error("Take the companion offline before changing connection.");
      const previous = identity;
      const next = identityForConnectionTarget(previous, target);
      connectionChangePending = true;
      try {
        // This first request carries no device credentials and never follows redirects.
        const response = await fetch(`${next.apiBaseUrl}/health/ready`, {
          redirect: "error", signal: AbortSignal.timeout(8000),
        });
        if (!response.ok) throw new Error("Selected server is unavailable. Existing connection preserved.");
        const health = await response.json() as { status?: string };
        requireConnectionHealth(target, health.status, response.headers.get("x-ak-companion-candidate"));
        const secret = await identityStore.loadSecret();
        if (!secret) throw new Error("Existing secure credential is unavailable. Pairing preserved.");
        await deviceVoiceRequest(next, secret, "profile", "GET");
        if (identity !== previous || currentLocalSettings.agent_enabled) {
          throw new Error("Device state changed during verification. Existing connection preserved.");
        }
        // Only the endpoint changes; never rewrite, clear or export the encrypted secret.
        await identityStore.saveIdentity(next);
        voiceRequests.cancelAll(); streamingVoice.cancelAll(); streamingTTS.cancelAll();
        realtime?.stop();
        closeControlledBrowsers(); projectWorkbench.clear();
        identity = next;
        await startRealtime();
        publishSnapshot();
        return snapshot();
      } catch {
        throw new Error("Connection could not be verified. Check server readiness and device permissions; pairing was retained.");
      } finally { connectionChangePending = false; }
    });


    ipcMain.handle("companion:claim-pairing", async (_event, token: unknown) => {
      if (typeof token !== "string" || token.trim().length < 20) {
        throw new Error("Enter a valid pairing token.");
      }

      const result = await claimPairing(identity, token);
      await identityStore.saveSecret(result.device_secret);
      closeControlledBrowsers(); projectWorkbench.clear();
      identity = {
        ...identity,
        deviceId: result.device_id,
        tenantId: result.tenant_id,
        secretPrefix: result.secret_prefix,
      };
      await identityStore.saveIdentity(identity);
      await startRealtime();
      void syncAvatarPresence();
      return snapshot();
    });

    ipcMain.handle("companion:disconnect", async () => {
      realtime?.stop();
      realtime = null;
      closeControlledBrowsers(); projectWorkbench.clear();
      identity = await identityStore.clearPairing(identity);
      setStatus("unpaired");
      await destroyAvatarWindow();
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

    const requireStreamingOwner = (senderId: number) => {
      if (senderId !== avatarWindow?.webContents.id || !currentLocalSettings?.agent_enabled ||
          currentLocalSettings?.emergency_stop || currentLocalSettings?.mic_muted) {
        throw new Error("Live companion microphone permission required.");
      }
    };
    ipcMain.handle("companion:gui-workflow-history", async () => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Pair the Companion first.");
      return deviceVoiceRequest(identity, secret, "gui/workflows", "GET");
    });
    ipcMain.handle("companion:gui-windows", async () => {
      const secret = await identityStore.loadSecret();
      if (!secret || currentLocalSettings.emergency_stop) throw new Error("Paired owner permission required.");
      const permission = await deviceVoiceRequest(identity, secret, "gui/permissions", "GET");
      if (permission.window_discovery !== true || currentLocalSettings.emergency_stop) throw new Error("Window read permission required.");
      return [...await listGUIWindows().catch(()=>[]),...controlledBrowserInventory()];
    });
    ipcMain.handle("companion:browser-open", async (event, url:unknown) => {
      if(event.sender.id!==mainWindow?.webContents.id||currentLocalSettings.emergency_stop)throw Error("Owner dashboard browser permission required.");
      const key=browserOwnerKey(),secret=await identityStore.loadSecret();
      if(!key||!secret)throw Error("Pair the Companion first.");
      const permission=await deviceVoiceRequest(identity,secret,"gui/permissions","GET");
      if(permission.window_discovery!==true||key!==browserOwnerKey()||currentLocalSettings.emergency_stop)throw Error("Browser scope permission unavailable.");
      return openControlledBrowser(url);
    });

    ipcMain.handle("companion:project-work", async (event, action: unknown, payload: any = {}) => {
      if (!mainWindow || event.sender.id !== mainWindow.webContents.id) throw Error("Use the owner dashboard for project work.");
      if (action === "stop") {projectWorkbench.cancel();return {stopped:true,original_changed:false};}
      const owner=browserOwnerKey();const ticket=executionGate.ticket();
      const allowed=()=>Boolean(owner && owner===browserOwnerKey() && !connectionChangePending &&
        !currentLocalSettings.emergency_stop && executionGate.allows(ticket));
      if(!allowed())throw Error("Project work stopped or owner unavailable.");
      const secret=await identityStore.loadSecret();
      if(!secret||!allowed())throw Error("Pair the Companion first.");
      const target={...identity};
      const permissions=await deviceVoiceRequest(target,secret,"projects/permissions","GET");
      if(!allowed()||permissions.read!==true)throw Error("Enable owner file-read permission for this paired Windows device.");
      const provider=(body:Record<string,unknown>)=>deviceVoiceRequest(target,secret,"projects/propose","POST",body);
      if(action==="select"){
        const picked=await dialog.showOpenDialog(mainWindow,{title:"Choose a small HTML/CSS/JavaScript source folder",properties:["openDirectory"]});
        if(picked.canceled)return null;
        if(!allowed())throw Error("Project selection revoked.");
        const fresh=await deviceVoiceRequest(target,secret,"projects/permissions","GET");
        if(!allowed()||fresh.read!==true)throw Error("File-read permission revoked.");
        return projectWorkbench.select(picked.filePaths[0],owner,allowed);
      }
      if(!payload||typeof payload!=="object"||typeof payload.id!=="string")throw Error("Select a workspace first.");
      if(action==="propose")return projectWorkbench.propose(payload.id,owner,payload.objective,provider,allowed);
      if(action==="run"){
        if(permissions.browser!==true)throw Error("Enable browser-control permission for sandboxed project tests.");
        return projectWorkbench.run(payload.id,owner,payload.approval_hash,payload.repairs===true,provider,allowed);
      }
      if(action==="export"){
        if(permissions.write!==true)throw Error("Enable owner file-write permission before exporting.");
        const picked=await dialog.showOpenDialog(mainWindow,{title:"Export passing project into a NEW subfolder; originals stay unchanged",properties:["openDirectory"]});
        if(picked.canceled)return null;
        const fresh=await deviceVoiceRequest(target,secret,"projects/permissions","GET");
        if(!allowed()||fresh.write!==true)throw Error("File-write permission revoked.");
        return projectWorkbench.export(payload.id,owner,picked.filePaths[0],allowed);
      }
      throw Error("Unknown project action.");
    });

    ipcMain.handle("companion:gui-workflow-request", async (_event, payload: unknown) => {
      if (currentLocalSettings.emergency_stop) throw new Error("Emergency Stop is active.");
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Pair the Companion first.");
      if (currentLocalSettings.emergency_stop) throw new Error("Emergency Stop is active.");
      return deviceVoiceRequest(identity, secret, "gui/workflows", "POST", payload);
    });
    ipcMain.handle("companion:voice-capabilities", async () => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Device credential unavailable.");
      return deviceVoiceRequest(identity, secret, "capabilities", "GET");
    });
    ipcMain.handle("companion:voice-tts-start", async (event, payload: unknown, token: unknown) => {
      requireStreamingOwner(event.sender.id);
      if (typeof token !== "string" || !/^[a-f0-9-]{36}$/.test(token)) throw new Error("Invalid synthesis token.");
      const request = voiceRequests.begin(event.sender.id, "synthesize");
      try {
        const secret = await identityStore.loadSecret();
        if (!secret || request.signal.aborted) throw new Error("Synthesis request cancelled or credential unavailable.");
        requireStreamingOwner(event.sender.id);
        return await streamingTTS.start(event.sender.id, identity, secret, payload, token);
      } finally { request.finish(); }
    });
    ipcMain.handle("companion:voice-tts-next", (event, token: unknown) => {
      requireStreamingOwner(event.sender.id);
      return streamingTTS.next(event.sender.id, token);
    });
    ipcMain.handle("companion:voice-tts-cancel", (event, token: unknown) => {
      if (typeof token === "string") streamingTTS.cancel(event.sender.id, token);
    });
    ipcMain.handle("companion:voice-stream-start", async (event, language: unknown, token: unknown) => {
      if (typeof token !== "string" || !/^[a-f0-9-]{36}$/.test(token)) throw new Error("Invalid stream token.");
      requireStreamingOwner(event.sender.id);
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Device credential unavailable.");
      requireStreamingOwner(event.sender.id);
      return streamingVoice.start(event.sender.id, identity, secret, language, token);
    });
    ipcMain.handle("companion:voice-stream-push", (event, token: unknown, frame: unknown) => {
      requireStreamingOwner(event.sender.id);
      streamingVoice.push(event.sender.id, token, frame);
    });
    ipcMain.handle("companion:voice-stream-finish", (event, token: unknown) => {
      requireStreamingOwner(event.sender.id);
      return streamingVoice.finish(event.sender.id, token);
    });
    ipcMain.handle("companion:voice-stream-cancel", (event, token: unknown) => {
      if (typeof token === "string") streamingVoice.cancel(event.sender.id, token);
      else streamingVoice.cancel(event.sender.id);
    });

    ipcMain.handle("companion:voice-transcribe", async (event, payload: unknown) => {
      const request = voiceRequests.begin(event.sender.id, "transcribe");
      try {
        const secret = await identityStore.loadSecret();
        if (!secret) throw new Error("Secure device credential is unavailable.");
        return await deviceVoiceRequest(identity, secret, "transcribe", "POST", payload, request.signal);
      } finally { request.finish(); }
    });

    ipcMain.handle("companion:voice-synthesize", async (event, payload: unknown) => {
      const request = voiceRequests.begin(event.sender.id, "synthesize");
      try {
        const secret = await identityStore.loadSecret();
        if (!secret) throw new Error("Secure device credential is unavailable.");
        return await deviceVoiceRequest(identity, secret, "synthesize", "POST", payload, request.signal);
      } finally { request.finish(); }
    });

    ipcMain.handle("companion:voice-turn", async (event, payload: unknown) => {
      const request = voiceRequests.begin(event.sender.id, "turn");
      try {
        const secret = await identityStore.loadSecret();
        if (!secret) throw new Error("Secure device credential is unavailable.");
        return await deviceVoiceRequest(identity, secret, "turn", "POST", payload, request.signal);
      } finally { request.finish(); }
    });

    ipcMain.handle("companion:voice-cancel-reply", (event) => {
      voiceRequests.cancelReply(event.sender.id);
      streamingTTS.cancel(event.sender.id);
      return true;
    });
    // Renderer sends no timestamp: main owns the local calendar day and pairing scope.
    ipcMain.handle("companion:claim-startup-briefing", async (event) => {
      if (!avatarWindow || event.sender.id !== avatarWindow.webContents.id ||
          !avatarShouldBeVisible() || currentLocalSettings.emergency_stop) return false;
      const now = new Date();
      const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
      const key = `${identity.tenantId}:${identity.deviceId}:${day}`;
      const settings = await loadLocalSettings();
      if (!avatarShouldBeVisible() || settings.last_startup_briefing === key) return false;
      const next = { ...settings, last_startup_briefing: key };
      await saveLocalSettings(next);
      currentLocalSettings = next;
      return true;
    });

    const voiceDiagnosticCodes = new Set([
      "renderer-ready", "mic-starting", "mic-acquired", "mic-start-timeout",
      "mic-ready", "mic-failed", "speech-captured", "transcript-received",
      "transcript-empty", "wake-matched", "wake-missed", "action-confirmed",
      "recognition-started", "voice-session-cancelled", "preview-consumed",
      "local-action-started", "local-action-launched", "local-action-failed",
      "wake-recognition-retry", "wake-retry-matched", "wake-retry-unmatched",
      "brain-request", "response-filtered", "request-failed", "playback-failed",
      "reply-ready", "playback-started", "job-queued", "job-completed", "job-unconfirmed",
    ]);
    const voiceDiagnosticHistory: { code: string; at: string; appVersion?: string; processId?: number }[] = [
      {code:"app-session-started", at:new Date().toISOString(), appVersion:app.getVersion(), processId:process.pid},
    ];
    ipcMain.handle("companion:voice-diagnostic-event", (event, code: unknown) => {
      if (!avatarWindow || avatarWindow.isDestroyed() || event.sender.id !== avatarWindow.webContents.id) return false;
      if (typeof code !== "string" || !voiceDiagnosticCodes.has(code)) return false;
      voiceDiagnosticHistory.push({ code, at: new Date().toISOString() });
      if (voiceDiagnosticHistory.length > 128) voiceDiagnosticHistory.shift();
      return true;
    });
    ipcMain.handle("companion:voice-diagnostics", () => voiceDiagnosticHistory.slice());

    const recognitionPreview = new VoiceRecognitionPreview();
    const previewScope = () => `${identity.apiBaseUrl}:${identity.tenantId}:${identity.deviceId}`;
    // Arming happens on the visible dashboard, which intentionally hides the
    // avatar. Consent/state, not current window visibility, gates this preview.
    const previewAllowed = () => isPaired() && currentLocalSettings.agent_enabled &&
      !currentLocalSettings.emergency_stop && !currentLocalSettings.mic_muted;
    const isDashboard = (sender: number) => !!mainWindow && !mainWindow.isDestroyed() && sender === mainWindow.webContents.id;
    ipcMain.handle("companion:voice-preview-arm", (event) => {
      if (!isDashboard(event.sender.id) || !previewAllowed()) return {status:"off"};
      recognitionPreview.arm(previewScope(), currentLocalSettings.wake_name || currentLocalSettings.assistant_name || "Astra");
      mainWindow!.minimize();
      return recognitionPreview.read(previewScope(), previewAllowed());
    });
    ipcMain.handle("companion:voice-preview-read", (event) => isDashboard(event.sender.id)
      ? recognitionPreview.read(previewScope(), previewAllowed()) : {status:"off"});
    ipcMain.handle("companion:voice-preview-clear", (event) => {
      if (!isDashboard(event.sender.id)) return false;
      recognitionPreview.clear(); return true;
    });
    ipcMain.handle("companion:voice-preview-intercept", (event, text: unknown, matched: unknown) => {
      if (!avatarWindow || avatarWindow.isDestroyed() || event.sender.id !== avatarWindow.webContents.id) return false;
      const intercepted = recognitionPreview.intercept(previewScope(), previewAllowed(), text, matched);
      if (intercepted) setTimeout(() => {
        if (recognitionPreview.read(previewScope(), previewAllowed()).status !== "ready" || !mainWindow || mainWindow.isDestroyed()) return;
        if (mainWindow.isMinimized()) mainWindow.restore();
        mainWindow.show(); mainWindow.focus();
      }, 100);
      return intercepted;
    });
    ipcMain.handle("companion:voice-preview-listening", (event) => {
      if (!avatarWindow || avatarWindow.isDestroyed() || event.sender.id !== avatarWindow.webContents.id) return false;
      return recognitionPreview.read(previewScope(), previewAllowed()).status === "waiting";
    });
    const previewExpiryTimer = setInterval(() => recognitionPreview.read(previewScope(), previewAllowed()), 1000);
    previewExpiryTimer.unref();

    const workClient = new CompanionWorkClient(async () => {
      const target={...identity};const secret=await identityStore.loadSecret();
      if (!secret || target.deviceId!==identity.deviceId || target.apiBaseUrl!==identity.apiBaseUrl) throw new Error("Paired owner required");
      return {key:`${target.tenantId}:${target.deviceId}:${target.apiBaseUrl}`,
        send:(request) => deviceVoiceRequest(target,secret,request.route as Parameters<typeof deviceVoiceRequest>[2],request.method,request.body,
          request.route.startsWith("workforce/session/")?AbortSignal.timeout(8000):undefined)};
    },status=>mainWindow?.webContents.send("companion:work-stop",status));
    cancelCompanionWork=()=>workClient.stop();
    const workHeartbeat=setInterval(()=>void workClient.heartbeat(),15000);workHeartbeat.unref();
    ipcMain.handle("companion:work-stop-status",()=>workClient.status);
    ipcMain.handle("companion:work-api",async(event,action:unknown,payload:unknown)=>{
      if (![mainWindow?.webContents.id,avatarWindow?.webContents.id].includes(event.sender.id)) throw new Error("Owner surface required");
      if (currentLocalSettings.emergency_stop && !["list-plans","read-plan","cancel-plan","list-reminders","cancel-reminder","ack-reminder","complete-reminder"].includes(String(action))) throw new Error("Emergency Stop is active");
      return workClient.request(action,payload);
    });

    ipcMain.handle("companion:internal-work-request", async (_event, payload: unknown) => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Secure device credential is unavailable.");
      return deviceVoiceRequest(identity, secret, "workforce/jobs", "POST", payload);
    });

    ipcMain.handle("companion:verified-workforce", async () => {
      const secret = await identityStore.loadSecret();
      if (!secret) throw new Error("Secure device credential is unavailable.");
      return deviceVoiceRequest(identity, secret, "workforce", "GET");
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
        quiet_until: typeof raw.quiet_until === "number" && Number.isFinite(raw.quiet_until)
          ? Math.max(0,Math.min(Date.now()+4*3600000,Math.round(raw.quiet_until))) : current.quiet_until,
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
        owner_name:
          typeof raw.owner_name === "string" && raw.owner_name.trim()
            ? raw.owner_name.trim().slice(0, 60)
            : current.owner_name,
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
        assistant_name: typeof raw.assistant_name === "string" && raw.assistant_name.trim()
          ? raw.assistant_name.trim().slice(0, 60) : current.assistant_name,
        wake_name: typeof raw.wake_name === "string" && raw.wake_name.trim()
          ? raw.wake_name.trim().slice(0, 40) : current.wake_name,
        preferred_language: typeof raw.preferred_language === "string"
          && ["en","roman_ur","ur","hi","zh"].includes(raw.preferred_language)
          ? raw.preferred_language : current.preferred_language,
        custom_model: current.custom_model,
        schema_version: 1,
      };

      if (next.emergency_stop) { closeControlledBrowsers(); projectWorkbench.clear(); executionGate.setStopped(true); void cancelCompanionWork(); }
      await saveLocalSettings(next);
      currentLocalSettings = next;
      executionGate.setStopped(next.emergency_stop);
      mainWindow?.webContents.send("companion:local-settings", next);
      avatarWindow?.webContents.send("companion:local-settings", next);

      if (next.avatar_position !== current.avatar_position) {
        void animateAvatarPosition(next.avatar_position);
      }

      await syncAvatarPresence(next);
      rebuildTrayMenu();
      return next;
    });

    ipcMain.handle("companion:set-agent-live", async (_event, enabled: unknown) => {
      if (enabled===false) {closeControlledBrowsers(); projectWorkbench.clear();void cancelCompanionWork();}
      if (typeof enabled !== "boolean") throw new Error("Invalid agent live state.");
      const current = await loadLocalSettings();
      const next = { ...current, agent_enabled: enabled, emergency_stop: enabled ? false : current.emergency_stop };
      if (next.emergency_stop) { closeControlledBrowsers(); projectWorkbench.clear(); executionGate.setStopped(true); void cancelCompanionWork(); }
      await saveLocalSettings(next);
      currentLocalSettings = next;
      executionGate.setStopped(next.emergency_stop);
      mainWindow?.webContents.send("companion:local-settings", next);
      await syncAvatarPresence(next);
      rebuildTrayMenu();
      return next;
    });

    ipcMain.handle("companion:avatar-roam", async (_event, delta: unknown) => {
      if (!currentLocalSettings.agent_enabled || currentLocalSettings.emergency_stop) return false;
      const raw = typeof delta === "number" && Number.isFinite(delta) ? delta : 70;
      return animateAvatarRoam(Math.max(-180, Math.min(180, raw)));
    });

    ipcMain.handle("companion:local-app-launch", async (_event, alias: unknown) => {
      if (!currentLocalSettings.agent_enabled || currentLocalSettings.emergency_stop) {
        throw new Error("Make the Executive Agent live before using voice device actions.");
      }
      const appInfo = knownWindowsApp(alias);
      const child = spawn(appInfo.exe, appInfo.args, {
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
      return { ok: true, app: appInfo.label };
    });

    ipcMain.handle("companion:local-owner-action", async (_event, action: unknown, payload: unknown) => {
      if (!currentLocalSettings.agent_enabled || currentLocalSettings.emergency_stop) {
        throw new Error("Make the Executive Agent live before using voice device actions.");
      }
      if (typeof action !== "string" || !payload || typeof payload !== "object" || Array.isArray(payload)) {
        throw new Error("Invalid local owner action request.");
      }
      const result = await executeLocalOwnerAction(action, payload as Record<string, unknown>);
      if (result.outcome !== "success") {
        throw new Error(result.errorMessage || "Local owner action failed.");
      }
      return result;
    });

    ipcMain.handle("companion:avatar-import-model", (_event, slot: unknown) =>
      importCustomAvatarModel(slot),
    );
    ipcMain.handle("companion:avatar-custom-payload", (_event, slot: unknown) =>
      customAvatarPayload(slot),
    );

    ipcMain.handle("companion:show", async () => {
      mainWindow?.show();
      mainWindow?.focus();
      await syncAvatarPresence(currentLocalSettings);
      return true;
    });

    ipcMain.handle("companion:hide-dashboard", async () => {
      mainWindow?.hide();
      await syncAvatarPresence(currentLocalSettings);
      return true;
    });

    // Explicit owner activation per app session: never resurrect a floating
    // companion or microphone merely because it was live before shutdown.
    if (!SMOKE_MODE && initialLocalSettings.agent_enabled) {
      initialLocalSettings = { ...initialLocalSettings, agent_enabled: false };
      await saveLocalSettings(initialLocalSettings);
      currentLocalSettings = initialLocalSettings;
    }
    await loadDashboardWindow(true);
    configureAvatarMicrophonePermission();

    if (SMOKE_MODE) {
      await loadAvatarWindow({ ...initialLocalSettings, agent_enabled: true });
      await runSmokeCheck();
      app.isQuitting = true;
      app.quit();
      return;
    }

    createTray();
    if (!globalShortcut.register("CommandOrControl+Alt+Escape", () => {
      void takeCompanionOffline(true).catch(() => {
        // Presence/tickets are revoked before persistence. Keep Stop active.
        executionGate.setStopped(true);
      });
    })) console.warn("Emergency Stop shortcut unavailable; use tray/dashboard Stop.");
    await startRealtime();
    await syncAvatarPresence(initialLocalSettings);

    mainWindow?.webContents.send("companion:local-settings", initialLocalSettings);
    avatarWindow?.webContents.send("companion:local-settings", initialLocalSettings);
  } catch (error) {
    const message = error instanceof Error ? error.stack || error.message : String(error);
    console.error("AK_RUNTIME_FATAL", message);
    if (SMOKE_MODE) {
      app.exit(1);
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
  closeControlledBrowsers(); projectWorkbench.clear();
  voiceRequests.cancelAll();
  streamingVoice.cancelAll();
  streamingTTS.cancelAll();
  globalShortcut.unregisterAll();
  realtime?.stop();
  if (avatarMoveTimer) clearInterval(avatarMoveTimer);
});
