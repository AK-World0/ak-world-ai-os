import WebSocket from "ws";
import type { StoredIdentity } from "./types";

interface AudioPacket { type: "audio" | "done"; audio_base64?: string; mime_type?: string; alignment?: unknown; }
interface Session { token: string; socket: WebSocket; timer: NodeJS.Timeout;
  pending?: {resolve: (packet: AudioPacket) => void; reject: (error: Error) => void; timer: NodeJS.Timeout}; }
export class StreamingTTS {
  private sessions = new Map<number, Session>();
  private revoked = new Set<string>();
  async start(owner: number, identity: StoredIdentity, secret: string, payload: unknown, token: string): Promise<string> {
    if (this.revoked.has(token)) throw new Error("Synthesis stream was cancelled.");
    this.cancel(owner);
    if (!payload || typeof payload !== "object") throw new Error("Invalid synthesis request.");
    const request = payload as {text?: unknown;preferred_language?: unknown};
    if (typeof request.text !== "string" || !request.text.length || request.text.length > 3900 ||
        !["en", "roman_ur", "ur", "hi", "zh"].includes(String(request.preferred_language))) throw new Error("Invalid synthesis request.");
    const url = new URL(`${identity.apiBaseUrl}/device-voice/synthesize/stream`);
    if (url.protocol !== "https:" && url.hostname !== "localhost" && url.hostname !== "127.0.0.1") throw new Error("Synthesis requires HTTPS.");
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(url, {headers:{"X-AK-Device-Secret":secret},handshakeTimeout:5000,maxPayload:180000});
    const session: Session = {token,socket,timer:setTimeout(() => this.cancel(owner,token),120000)};
    this.sessions.set(owner,session);
    return new Promise((resolve,reject) => {
      const readyTimer = setTimeout(() => {reject(new Error("Streaming synthesis readiness timed out."));this.cancel(owner,token);},10000);
      let ready = false;
      const fail = (authorizationRejected = false) => {
        clearTimeout(readyTimer);
        const error = new Error(authorizationRejected ? "Streaming synthesis authorization rejected." : "Streaming synthesis unavailable.");
        if (!ready) reject(error);
        if (session.pending) { clearTimeout(session.pending.timer); session.pending.reject(error); session.pending = undefined; }
        this.cancel(owner,token);
      };
      socket.on("open", () => socket.send(JSON.stringify({text:request.text,preferred_language:request.preferred_language})));
      socket.on("error", () => fail());
      socket.on("close", code => fail(code === 4401 || code === 4403));
      socket.on("unexpected-response", (_request, response) => {
        response.resume(); fail(response.statusCode === 401 || response.statusCode === 403);
      });
      socket.on("message", raw => {
        try {
          const packet = JSON.parse(raw.toString());
          if (packet.type === "ready" && !ready) {ready=true;clearTimeout(readyTimer);resolve(token);return;}
          if (!session.pending || !["audio","done"].includes(packet.type)) throw new Error("Unsolicited synthesis packet.");
          if (packet.type === "audio" && (typeof packet.audio_base64 !== "string" || packet.audio_base64.length > 140000 ||
              packet.mime_type !== "audio/wav")) throw new Error("Invalid streamed audio.");
          const pending=session.pending;session.pending=undefined;clearTimeout(pending.timer);pending.resolve(packet);
        } catch {fail();}
      });
    });
  }
  next(owner: number, token: unknown): Promise<AudioPacket> {
    const session=this.sessions.get(owner);
    if (!session || session.token!==token || session.pending || session.socket.readyState!==WebSocket.OPEN) {
      return Promise.reject(new Error("Synthesis stream is not available."));
    }
    return new Promise((resolve,reject) => {
      const timer=setTimeout(() => this.cancel(owner,session.token),15000);
      session.pending={resolve,reject,timer};
      session.socket.send("next");
    });
  }
  cancel(owner: number, token?: string): void {
    if (token) this.revoked.add(token);
    if (this.revoked.size>256) this.revoked.delete(this.revoked.values().next().value!);
    const session=this.sessions.get(owner);
    if (!session || (token && session.token!==token)) return;
    this.revoked.add(session.token);this.sessions.delete(owner);clearTimeout(session.timer);
    if(session.pending){clearTimeout(session.pending.timer);session.pending.reject(new Error("Synthesis stream cancelled."));}
    session.socket.terminate();
  }
  cancelAll(): void {for(const owner of this.sessions.keys())this.cancel(owner);}
}
