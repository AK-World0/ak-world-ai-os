import WebSocket from "ws";
import type { StoredIdentity } from "./types";

/** Device credentials stay in main. Renderer receives only an owner-bound session token. */
export class StreamingVoice {
  private revoked = new Set<string>();
  private sessions = new Map<number, { token: string; socket: WebSocket; total: number; timer: NodeJS.Timeout;
    done: Promise<string>; resolve: (text: string) => void; reject: (error: Error) => void }>();

  async start(owner: number, identity: StoredIdentity, secret: string, language: unknown, token: string): Promise<string> {
    if (this.revoked.has(token)) throw new Error("Streaming session cancelled before readiness.");
    this.cancel(owner);
    if (typeof language !== "string" || !["en-US", "ur-IN", "hi-IN", "zh-CN"].includes(language)) {
      throw new Error("Unsupported streaming language.");
    }
    const url = new URL(`${identity.apiBaseUrl}/device-voice/stream`);
    if (url.protocol !== "https:" && url.hostname !== "localhost" && url.hostname !== "127.0.0.1") {
      throw new Error("Streaming voice requires HTTPS.");
    }
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.searchParams.set("language", language);
    const socket = new WebSocket(url, { headers: { "X-AK-Device-Secret": secret },
      handshakeTimeout: 5000, maxPayload: 16384 });
    let resolve!: (text: string) => void;
    let reject!: (error: Error) => void;
    const done = new Promise<string>((yes, no) => { resolve = yes; reject = no; });
    // Finish may not yet have been invoked when a provider fails.
    void done.catch(() => {});
    const timer = setTimeout(() => this.cancel(owner, token), 24_000);
    this.sessions.set(owner, { token, socket, total: 0, timer, done, resolve, reject });
    return new Promise<string>((yes, no) => {
      let ready = false;
      const readyTimeout = setTimeout(() => { no(new Error("Streaming readiness timed out.")); this.cancel(owner, token); }, 5000);
      const fail = (authorizationRejected = false) => {
        clearTimeout(readyTimeout);
        const error = new Error(authorizationRejected ? "Streaming microphone authorization rejected." : "Streaming speech unavailable.");
        if (!ready) no(error);
        reject(error);
        this.cancel(owner, token);
      };
      socket.on("error", () => fail());
      socket.on("close", code => fail(code === 4401 || code === 4403));
      socket.on("unexpected-response", (_request, response) => {
        response.resume(); fail(response.statusCode === 401 || response.statusCode === 403);
      });
      socket.on("message", (raw) => {
        try {
          const message = JSON.parse(raw.toString());
          if (message.type === "ready" && !ready) {
            ready = true; clearTimeout(readyTimeout); yes(token);
          } else if (message.type === "done" && typeof message.transcript === "string") {
            resolve(message.transcript.slice(0, 4000));
          }
        } catch { fail(); }
      });
    });
  }

  private session(owner: number, token: unknown) {
    const session = this.sessions.get(owner);
    if (!session || session.token !== token) throw new Error("Streaming session expired.");
    return session;
  }

  push(owner: number, token: unknown, value: unknown): void {
    const session = this.session(owner, token);
    if (!(value instanceof Uint8Array) || !value.byteLength || value.byteLength % 2 || value.byteLength > 6400) {
      throw new Error("Invalid PCM frame.");
    }
    session.total += value.byteLength;
    if (session.total > 512000 || session.socket.bufferedAmount > 64000 || session.socket.readyState !== WebSocket.OPEN) {
      this.cancel(owner, session.token);
      throw new Error("Streaming budget or backpressure exceeded.");
    }
    session.socket.send(value);
  }

  async finish(owner: number, token: unknown): Promise<string> {
    const session = this.session(owner, token);
    if (session.socket.readyState !== WebSocket.OPEN) throw new Error("Streaming connection closed.");
    session.socket.send("finish");
    try { return await session.done; }
    finally { this.cancel(owner, session.token); }
  }

  cancel(owner: number, token?: string): void {
    if (token) {
      this.revoked.add(token);
      if (this.revoked.size > 256) this.revoked.delete(this.revoked.values().next().value!);
    }
    const session = this.sessions.get(owner);
    if (!session || (token && token !== session.token)) return;
    this.revoked.add(session.token);
    this.sessions.delete(owner);
    clearTimeout(session.timer);
    session.reject(new Error("Streaming session cancelled."));
    session.socket.terminate();
  }

  cancelAll(): void { for (const owner of this.sessions.keys()) this.cancel(owner); }
}
