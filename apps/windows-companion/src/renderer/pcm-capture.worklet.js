/* Resample mono input to 16 kHz PCM16, one 100 ms frame per message. */
class PCMCapture extends AudioWorkletProcessor {
  constructor() {
    super(); this.phase = 0; this.sum = 0; this.count = 0; this.samples = [];
  }
  process(inputs) {
    const mono = inputs[0]?.[0];
    if (!mono) return true;
    const ratio = sampleRate / 16000;
    for (const value of mono) {
      this.sum += value; this.count += 1; this.phase += 1;
      if (this.phase >= ratio) {
        const sample = Math.max(-1, Math.min(1, this.sum / this.count));
        this.samples.push(Math.round(sample * (sample < 0 ? 32768 : 32767)));
        this.phase -= ratio; this.sum = 0; this.count = 0;
        if (this.samples.length === 1600) {
          const bytes = new ArrayBuffer(3200); const view = new DataView(bytes);
          this.samples.forEach((sample, i) => view.setInt16(i * 2, sample, true));
          this.port.postMessage(bytes, [bytes]); this.samples = [];
        }
      }
    }
    return true;
  }
}
registerProcessor("ak-pcm-capture", PCMCapture);
