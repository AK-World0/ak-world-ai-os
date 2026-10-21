export {};

declare global {
  interface Window {
    akCompanion: {
      getSnapshot(): Promise<unknown>;
      setConnection(target: "staging" | "candidate"): Promise<any>;
      claimPairing(pairingToken: string): Promise<unknown>;
      disconnect(): Promise<unknown>;
      setAutostart(enabled: boolean): Promise<unknown>;
      showApp(): Promise<unknown>;
      hideDashboard(): Promise<unknown>;
      setAgentLive(enabled: boolean): Promise<any>;
      localAppLaunch(alias: string): Promise<any>;
      localOwnerAction(action: string, payload: Record<string, unknown>): Promise<any>;
      avatarRoam(delta: number): Promise<any>;
      localSettingsGet(): Promise<any>;
      localSettingsUpdate(payload: unknown): Promise<any>;
      voiceProfile(): Promise<any>;
      voiceProfileUpdate(payload: unknown): Promise<any>;
      projectWork(action:string,payload?:unknown):Promise<any>;
      guiWorkflowHistory(): Promise<any>;
      browserOpen(url: string): Promise<any>;
      guiWindows(): Promise<Array<{pid?: number; app: string; title: string; process_start_ms?: number; session_id?: string; page_url?: string}>>;
      guiWorkflowRequest(payload: unknown): Promise<any>;
      voiceTTSStart(payload: unknown, token: string): Promise<string>;
      voiceTTSNext(token: string): Promise<any>;
      voiceTTSCancel(token: string): Promise<void>;
      voiceCapabilities(): Promise<any>;
      voiceStreamStart(language: string, token: string): Promise<string>;
      voiceStreamPush(token: string, frame: Uint8Array): Promise<void>;
      voiceStreamFinish(token: string): Promise<string>;
      voiceStreamCancel(token?: string): Promise<void>;
      voiceTranscribe(payload: unknown): Promise<any>;
      voiceSynthesize(payload: unknown): Promise<any>;
      voiceTurn(payload: unknown): Promise<any>;
      voiceCancelReply(): Promise<boolean>;
      claimStartupBriefing(): Promise<boolean>;
      voiceBriefing(): Promise<any>;
      verifiedWorkforce(): Promise<any>;
      workAPI(action:string,payload?:unknown):Promise<any>;
      workStopStatus():Promise<any>;
      onWorkStop(listener:(status:any)=>void):()=>void;
      internalWorkRequest(payload: unknown): Promise<any>;
      reportVoiceDiagnostic(code: string): Promise<boolean>;
      voiceDiagnostics(): Promise<Array<{ code: string; at: string }>>;
      avatarImportModel(slot?: "female" | "male" | "robot" | "custom"): Promise<any>;
      avatarCustomPayload(slot?: "female" | "male" | "robot" | "custom"): Promise<any>;
      onSnapshot(listener: (snapshot: any) => void): () => void;
      onAvatarMotion(listener: (state: string) => void): () => void;
      onLocalSettings(listener: (settings: any) => void): () => void;
      onExecutiveNotification(listener: (notification: any) => void): () => void;
    };
  }
}
