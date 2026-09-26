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
      onSnapshot(listener: (snapshot: any) => void): () => void;
    };
  }
}
