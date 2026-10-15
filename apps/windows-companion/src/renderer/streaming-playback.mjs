/** Returns false only before any audio was accepted, permitting a nonduplicating fallback. */
export async function streamPlayback(api, text, language, play, current) {
  const token = crypto.randomUUID();
  let acceptedAudio = false;
  const safeNext = () => api.voiceTTSNext(token).then(packet => ({packet}),error => ({error}));
  try {
    await api.voiceTTSStart({text, preferred_language:language}, token);
    if (!current()) return true;
    let next = safeNext();
    while (current()) {
      const {packet, error} = await next;
      if (!current()) return true;
      if (error) throw error;
      if (packet.type === "done") {
        if (!acceptedAudio) throw new Error("Streaming synthesis returned no audio.");
        return true;
      }
      if (packet.type !== "audio" || !packet.audio_base64) throw new Error("Invalid streaming synthesis audio.");
      acceptedAudio = true;
      next = safeNext(); // One playback credit ahead, never an unbounded stream buffer.
      await play(packet);
    }
    return true;
  } catch (error) {
    if (!current()) return true;
    if (acceptedAudio || /authorization rejected/i.test(String(error?.message || error))) throw error; // Never replay the whole reply after partial speech.
    return false;
  } finally {
    await api.voiceTTSCancel(token).catch(() => {});
  }
}
