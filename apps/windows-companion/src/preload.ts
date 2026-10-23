import { contextBridge, ipcRenderer } from "electron";

type Unsubscribe = () => void;

contextBridge.exposeInMainWorld("akCompanion", {
  getSnapshot: () => ipcRenderer.invoke("companion:get-snapshot"),
  setConnection: (target: string) => ipcRenderer.invoke("companion:set-connection", target),
  claimPairing: (pairingToken: string) =>
    ipcRenderer.invoke("companion:claim-pairing", pairingToken),
  disconnect: () => ipcRenderer.invoke("companion:disconnect"),
  setAutostart: (enabled: boolean) =>
    ipcRenderer.invoke("companion:set-autostart", enabled),
  showApp: () => ipcRenderer.invoke("companion:show"),
  hideDashboard: () => ipcRenderer.invoke("companion:hide-dashboard"),
  setAgentLive: (enabled: boolean) => ipcRenderer.invoke("companion:set-agent-live", enabled),
  localAppLaunch: (alias: string) => ipcRenderer.invoke("companion:local-app-launch", alias),
  localOwnerAction: (action: string, payload: Record<string, unknown>) =>
    ipcRenderer.invoke("companion:local-owner-action", action, payload),
  avatarRoam: (delta: number) => ipcRenderer.invoke("companion:avatar-roam", delta),

  voiceProfile: () => ipcRenderer.invoke("companion:voice-profile"),
  voiceProfileUpdate: (payload: unknown) =>
    ipcRenderer.invoke("companion:voice-profile-update", payload),
  projectWork: (action: string, payload?: unknown) => ipcRenderer.invoke("companion:project-work", action, payload),
  guiWorkflowHistory: () => ipcRenderer.invoke("companion:gui-workflow-history"),
  browserOpen: (url: string) => ipcRenderer.invoke("companion:browser-open", url),
  guiWindows: () => ipcRenderer.invoke("companion:gui-windows"),
  guiWorkflowRequest: (payload: unknown) => ipcRenderer.invoke("companion:gui-workflow-request", payload),
  voiceTTSStart: (payload: unknown, token: string) => ipcRenderer.invoke("companion:voice-tts-start", payload, token),
  voiceTTSNext: (token: string) => ipcRenderer.invoke("companion:voice-tts-next", token),
  voiceTTSCancel: (token: string) => ipcRenderer.invoke("companion:voice-tts-cancel", token),
  voiceCapabilities: () => ipcRenderer.invoke("companion:voice-capabilities"),
  voiceStreamStart: (language: string, token: string) => ipcRenderer.invoke("companion:voice-stream-start", language, token),
  voiceStreamPush: (token: string, frame: Uint8Array) => ipcRenderer.invoke("companion:voice-stream-push", token, frame),
  voiceStreamFinish: (token: string) => ipcRenderer.invoke("companion:voice-stream-finish", token),
  voiceStreamCancel: (token?: string) => ipcRenderer.invoke("companion:voice-stream-cancel", token),
  voiceTranscribe: (payload: unknown) =>
    ipcRenderer.invoke("companion:voice-transcribe", payload),
  voiceSynthesize: (payload: unknown) =>
    ipcRenderer.invoke("companion:voice-synthesize", payload),
  voiceTurn: (payload: unknown) =>
    ipcRenderer.invoke("companion:voice-turn", payload),
  voiceCancelReply: () => ipcRenderer.invoke("companion:voice-cancel-reply"),
  claimStartupBriefing: () => ipcRenderer.invoke("companion:claim-startup-briefing"),
  voiceBriefing: () => ipcRenderer.invoke("companion:voice-briefing"),
  verifiedWorkforce: () => ipcRenderer.invoke("companion:verified-workforce"),
  workAPI:(action:string,payload?:unknown)=>ipcRenderer.invoke("companion:work-api",action,payload),
  workStopStatus:()=>ipcRenderer.invoke("companion:work-stop-status"),
  onWorkStop:(listener:(status:unknown)=>void):Unsubscribe=>{
    const handler=(_event:unknown,status:unknown)=>listener(status);
    ipcRenderer.on("companion:work-stop",handler);return ()=>ipcRenderer.removeListener("companion:work-stop",handler);
  },
  internalWorkRequest: (payload: unknown) => ipcRenderer.invoke("companion:internal-work-request", payload),
  reportVoiceDiagnostic: (code: string) => ipcRenderer.invoke("companion:voice-diagnostic-event", code),
  voiceDiagnostics: () => ipcRenderer.invoke("companion:voice-diagnostics"),
  voicePreviewArm: () => ipcRenderer.invoke("companion:voice-preview-arm"),
  voicePreviewRead: () => ipcRenderer.invoke("companion:voice-preview-read"),
  voicePreviewClear: () => ipcRenderer.invoke("companion:voice-preview-clear"),
  voicePreviewListening: () => ipcRenderer.invoke("companion:voice-preview-listening"),
  voicePreviewIntercept: (text: string, matched: boolean) => ipcRenderer.invoke("companion:voice-preview-intercept", text, matched),

  localSettingsGet: () => ipcRenderer.invoke("companion:local-settings-get"),
  localSettingsUpdate: (payload: unknown) =>
    ipcRenderer.invoke("companion:local-settings-update", payload),

  avatarImportModel: (slot?: string) =>
    ipcRenderer.invoke("companion:avatar-import-model", slot),
  avatarCustomPayload: (slot?: string) =>
    ipcRenderer.invoke("companion:avatar-custom-payload", slot),

  onSnapshot: (listener: (snapshot: unknown) => void): Unsubscribe => {
    const handler = (_event: unknown, snapshot: unknown) => listener(snapshot);
    ipcRenderer.on("companion:snapshot", handler);
    return () => ipcRenderer.removeListener("companion:snapshot", handler);
  },

  onAvatarMotion: (listener: (state: string) => void): Unsubscribe => {
    const handler = (_event: unknown, state: unknown) =>
      listener(String(state || "idle"));
    ipcRenderer.on("companion:avatar-motion", handler);
    return () => ipcRenderer.removeListener("companion:avatar-motion", handler);
  },

  onLocalSettings: (listener: (settings: unknown) => void): Unsubscribe => {
    const handler = (_event: unknown, settings: unknown) => listener(settings);
    ipcRenderer.on("companion:local-settings", handler);
    return () => ipcRenderer.removeListener("companion:local-settings", handler);
  },

  onExecutiveNotification: (listener: (notification: unknown) => void): Unsubscribe => {
    const handler = (_event: unknown, notification: unknown) => listener(notification);
    ipcRenderer.on("companion:executive-notification", handler);
    return () => ipcRenderer.removeListener("companion:executive-notification", handler);
  },
});

