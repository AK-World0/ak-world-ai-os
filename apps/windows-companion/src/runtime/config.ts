export const APP_NAME = "AK World Executive Companion";
export const APP_VERSION = "0.1.0";
export const DEFAULT_API_BASE_URL = "https://staging.akworldservice.com/api/v1";
export const MAX_TEXT_RESULT_BYTES = 4096;
export const RECONNECT_MIN_MS = 1_000;
export const RECONNECT_MAX_MS = 30_000;

export function realtimeUrl(apiBaseUrl: string): string {
  const parsed = new URL(apiBaseUrl);
  parsed.protocol = parsed.protocol === "https:" ? "wss:" : "ws:";
  parsed.pathname = parsed.pathname.replace(/\/+$/, "") + "/device-realtime/connect";
  parsed.search = "";
  parsed.hash = "";
  return parsed.toString();
}
