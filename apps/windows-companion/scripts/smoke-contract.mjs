export const requiredSmokeMarkers = [
  "AK_ENTERPRISE_DASHBOARD_REDESIGN=PASS",
  "AK_VOICE_WAKE_GATE_SMOKE=PASS",
  "AK_PCM_WORKLET_CSP_SMOKE=PASS",
  "AK_AVATAR_SMOKE=PASS",
  "AK_BUNDLED_CC0_FEMALE=PASS",
  "AK_BUNDLED_CC0_MALE=PASS",
  "AK_RUNTIME_SMOKE=PASS",
];

export function smokeFailure(code, signal, output) {
  if (signal || code !== 0) return `Electron smoke exited with code=${code} signal=${signal || "none"}`;
  if (output.includes("AK_RUNTIME_FATAL")) return "Fatal runtime error despite zero exit code.";
  const missing = requiredSmokeMarkers.filter(marker => !output.includes(marker));
  return missing.length ? `Missing smoke evidence: ${missing.join(", ")}` : "";
}

