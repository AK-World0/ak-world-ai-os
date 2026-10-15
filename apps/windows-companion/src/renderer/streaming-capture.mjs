/** Bounded capture while authentication opens; no idle cloud microphone traffic. */
export class StreamingCapture {
  constructor(api, language) {
    this.api = api;
    this.token = crypto.randomUUID();
    this.cancelled = false;
    this.bytes = 0;
    this.chain = api.voiceStreamStart(language, this.token);
    this.chain.catch(() => {});
  }
  push(pcm) {
    if (this.cancelled) return;
    this.bytes += pcm.byteLength;
    if (this.bytes > 512000) { this.cancel(); return; }
    const copy = new Uint8Array(pcm);
    this.chain = this.chain.then(() => {
      if (this.cancelled) return;
      return this.api.voiceStreamPush(this.token, copy);
    });
    this.chain.catch(() => {});
  }
  async finish() {
    try {
      await this.chain;
      if (this.cancelled) return null;
      return await this.api.voiceStreamFinish(this.token);
    } catch (error) {
      return /authorization rejected/i.test(String(error?.message || error)) ? "" : null;
    }
    finally { this.cancel(); }
  }
  cancel() {
    if (this.cancelled) return;
    this.cancelled = true;
    // Cancel by renderer owner even if the connection has not returned its token.
    void this.api.voiceStreamCancel(this.token).catch(() => {});
  }
}
