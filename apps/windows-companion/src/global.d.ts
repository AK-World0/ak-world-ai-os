export {};

declare global {
  interface Window {
    akCompanion: {
      getSnapshot(): Promise<unknown>;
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
      voiceTranscribe(payload: unknown): Promise<any>;
      voiceSynthesize(payload: unknown): Promise<any>;
      voiceTurn(payload: unknown): Promise<any>;
      voiceCancelReply(): Promise<boolean>;
      claimStartupBriefing(): Promise<boolean>;
      voiceBriefing(): Promise<any>;
      verifiedWorkforce(): Promise<any>;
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

