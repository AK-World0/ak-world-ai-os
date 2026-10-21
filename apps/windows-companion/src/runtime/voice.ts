import type { StoredIdentity } from "./types";

export async function deviceVoiceRequest(
  identity: StoredIdentity,
  secret: string,
  route: "projects/permissions" | "projects/propose" | `workforce/plans/${string}` | `workforce/session/${string}` | `reminders/${string}` | "workforce/plans" | "reminders" | "gui/permissions" | "gui/workflows" | "capabilities" | "profile" | "transcribe" | "synthesize" | "turn" | "briefing" | "workforce" | "workforce/jobs",
  method: "GET" | "PUT" | "POST" | "PATCH",
  payload?: unknown,
  signal?: AbortSignal,
): Promise<Record<string, unknown>> {
  if (!identity.deviceId || !identity.tenantId || !identity.apiBaseUrl) throw new Error("Pair the Windows Companion first.");
  const response = await fetch(`${identity.apiBaseUrl}/device-voice/${route}`, {
    method,
    headers: {
      "X-AK-Device-Secret": secret,
      ...(payload === undefined ? {} : { "content-type": "application/json" }),
    },
    body: payload === undefined ? undefined : JSON.stringify(payload),
    signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(75_000)]) : AbortSignal.timeout(75_000),
  });
  const raw = await response.text();
  let data: Record<string, unknown> = {};
  try {
    data = raw ? (JSON.parse(raw) as Record<string, unknown>) : {};
  } catch {
    data = {};
  }

  if (!response.ok) {
    const detail = data.detail;
    let message = "Voice request failed.";

    if (typeof detail === "string" && detail.trim()) {
      message = detail.trim();
    } else if (Array.isArray(detail)) {
      const parts = detail
        .map((item) => {
          if (!item || typeof item !== "object") return "";
          const row = item as Record<string, unknown>;
          const loc = Array.isArray(row.loc) ? row.loc.slice(1).join(".") : "";
          const msg = typeof row.msg === "string" ? row.msg : "Invalid value";
          return loc ? `${loc}: ${msg}` : msg;
        })
        .filter(Boolean);
      if (parts.length) message = parts.join("; ");
    } else if (raw && raw.length < 400) {
      message = raw;
    }

    throw Object.assign(new Error(`Voice request ${response.status}: ${message}`), { status: response.status });
  }
  return data;
}

