// Abort requests by renderer and phase without exposing device credentials.
export class VoiceRequestScope {
  private readonly pending = new Map<string, AbortController>();
  begin(owner: number, phase: string): { signal: AbortSignal; finish: () => void } {
    const key = `${owner}:${phase}`;
    this.pending.get(key)?.abort();
    const controller = new AbortController();
    this.pending.set(key, controller);
    return {
      signal: controller.signal,
      finish: () => { if (this.pending.get(key) === controller) this.pending.delete(key); },
    };
  }
  cancelReply(owner: number): void {
    for (const [key, controller] of this.pending) {
      if (key.startsWith(`${owner}:`) && !key.endsWith(":transcribe")) {
        controller.abort(); this.pending.delete(key);
      }
    }
  }
  cancelAll(): void {
    for (const controller of this.pending.values()) controller.abort();
    this.pending.clear();
  }
}
