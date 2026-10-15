// Chirp3 does not receive speaking_rate in the existing relay contract.
// Apply its saved pace once at playback; other voices already use server-side pacing.
export function playbackRateForVoice(profile = {}) {
  const voice = String(profile.voice_name || "").trim();
  if (voice && !voice.includes("Chirp3-HD")) return 1;
  const rate = Number(profile.speaking_rate ?? 1);
  return Number.isFinite(rate) ? Math.max(.75, Math.min(1.35, rate)) : 1;
}
