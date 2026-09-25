import type { StoredIdentity } from "./types";

export async function deviceVoiceRequest(
  identity: StoredIdentity,
  secret: string,
  route: "profile" | "transcribe" | "synthesize" | "turn" | "briefing",
  method: "GET" | "PUT" | "POST",
  payload?: unknown,
): Promise<Record<string, unknown>> {
  if (!identity.deviceId || !identity.tenantId || !identity.apiBaseUrl) throw new Error("Pair the Windows Companion first.");
  const response = await fetch(`${identity.apiBaseUrl}/device-voice/${route}`, {
    method,
    headers: {
      "X-AK-Device-Secret": secret,
      ...(payload === undefined ? {} : { "content-type": "application/json" }),
    },
    body: payload === undefined ? undefined : JSON.stringify(payload),
    signal: AbortSignal.timeout(75_000),
  });
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : "Voice request failed.";
    throw new Error(detail);
  }
  return data;
}
