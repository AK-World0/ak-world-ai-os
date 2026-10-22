type Preview = { status: "waiting" | "ready"; expiresAt: number; scope: string;
  expectedName: string; phrase?: string; wakeMatched?: boolean };

// Explicit owner opt-in only; ephemeral memory, no persistence or logging.
export class VoiceRecognitionPreview {
  private value: Preview | null = null;
  constructor(private now: () => number = Date.now) {}
  clear() { this.value = null; }
  arm(scope: string, expectedName: string) {
    this.value = {status: "waiting", expiresAt: this.now() + 60000, scope,
      expectedName: expectedName.slice(0, 60)};
  }
  read(scope: string, allowed: boolean): {status: "off" | "waiting" | "ready";
    expectedName?: string; phrase?: string; wakeMatched?: boolean} {
    if (!allowed || this.value?.scope !== scope ||
        (this.value && this.now() >= this.value.expiresAt)) this.clear();
    if (!this.value) return {status: "off"} as const;
    const {scope: _scope, expiresAt: _expiresAt, ...result} = this.value;
    return result;
  }
  intercept(scope: string, allowed: boolean, phrase: unknown, wakeMatched: unknown) {
    if (this.read(scope, allowed).status !== "waiting" || typeof phrase !== "string") return false;
    this.value = {...this.value!, status: "ready", expiresAt: this.now() + 30000,
      phrase: phrase.replace(/[\u0000-\u001f\u007f]/g, " ").slice(0, 400),
      wakeMatched: wakeMatched === true};
    return true;
  }
}
