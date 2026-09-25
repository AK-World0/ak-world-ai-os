import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("akCompanion", {
  avatarModelInfo: () => ipcRenderer.invoke("companion:avatar-model-info"),
  avatarImportModel: () => ipcRenderer.invoke("companion:avatar-import-model"),
  avatarModelPayload: () => ipcRenderer.invoke("companion:avatar-model-payload"),
  onAvatarModelChanged: (listener: (info: unknown) => void) => {
    const wrapped = (_event: Electron.IpcRendererEvent, info: unknown) => listener(info);
    ipcRenderer.on("companion:avatar-model-changed", wrapped);
    return () => ipcRenderer.removeListener("companion:avatar-model-changed", wrapped);
  },

  voiceProfile: () => ipcRenderer.invoke("companion:voice-profile"),
  voiceProfileUpdate: (payload: unknown) => ipcRenderer.invoke("companion:voice-profile-update", payload),
  voiceTranscribe: (payload: unknown) => ipcRenderer.invoke("companion:voice-transcribe", payload),
  voiceTurn: (payload: unknown) => ipcRenderer.invoke("companion:voice-turn", payload),
  getSnapshot: () => ipcRenderer.invoke("companion:get-snapshot"),
  claimPairing: (pairingToken: string) =>
    ipcRenderer.invoke("companion:claim-pairing", pairingToken),
  disconnect: () => ipcRenderer.invoke("companion:disconnect"),
  setAutostart: (enabled: boolean) =>
    ipcRenderer.invoke("companion:set-autostart", enabled),
  showApp: () => ipcRenderer.invoke("companion:show"),
  onSnapshot: (listener: (snapshot: unknown) => void) => {
    const handler = (_event: unknown, snapshot: unknown) => listener(snapshot);
    ipcRenderer.on("companion:snapshot", handler);
    return () => ipcRenderer.removeListener("companion:snapshot", handler);
  },
  onAvatarMotion: (listener: (state: string) => void) => {
    const handler = (_event: unknown, state: unknown) => listener(String(state || "idle"));
    ipcRenderer.on("companion:avatar-motion", handler);
    return () => ipcRenderer.removeListener("companion:avatar-motion", handler);
  },
});
