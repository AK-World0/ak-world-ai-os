export const AK_API_BASE_URL = process.env.AK_API_URL ?? "http://127.0.0.1:8000";

export function astraBackendHeaders(extra?: HeadersInit): Headers {
  const headers = new Headers(extra);
  const secret = process.env.ASTRA_BFF_SECRET ?? "";
  if (secret) headers.set("X-Astra-Bff-Secret", secret);
  return headers;
}

export async function readBackendPayload(response: Response): Promise<unknown> {
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return response.json().catch(() => ({ detail: "Backend returned an invalid JSON response" }));
  }
  return response.text().catch(() => "");
}
