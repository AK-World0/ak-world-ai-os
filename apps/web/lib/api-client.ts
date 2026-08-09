export class ApiClientError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly payload?: unknown
  ) {
    super(message);
    this.name = "ApiClientError";
  }
}

function readableApiDetail(value: unknown): string | null {
  if (typeof value === "string") return value.trim() || null;
  if (Array.isArray(value)) {
    const messages = value.map((item) => readableApiDetail(item)).filter((item): item is string => Boolean(item));
    return messages.length ? messages.join(" · ") : null;
  }
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    for (const key of ["message", "error", "detail", "msg"]) {
      const nested = readableApiDetail(record[key]);
      if (nested) return nested;
    }
    try {
      const encoded = JSON.stringify(record);
      return encoded && encoded !== "{}" ? encoded : null;
    } catch {
      return null;
    }
  }
  if (value === null || value === undefined) return null;
  return String(value);
}

export async function apiFetch<T>(input: string, init?: RequestInit): Promise<T> {
  const hasBody = Boolean(init?.body);
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const response = await fetch(input, {
    ...init,
    cache: "no-store",
    headers: {
      ...(hasBody && !isFormData ? { "Content-Type": "application/json" } : {}),
      ...init?.headers
    }
  });

  const contentType = response.headers.get("content-type") ?? "";
  const payload = contentType.includes("application/json")
    ? await response.json().catch(() => null)
    : await response.text().catch(() => "");

  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "detail" in payload
        ? readableApiDetail((payload as { detail?: unknown }).detail)
        : readableApiDetail(payload);
    throw new ApiClientError(detail ?? `Request failed with status ${response.status}`, response.status, payload);
  }

  return payload as T;
}

export function formatRelativeTime(value: string): string {
  const date = new Date(value);
  const diffMs = date.getTime() - Date.now();
  const abs = Math.abs(diffMs);
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  if (abs < 60_000) return rtf.format(Math.round(diffMs / 1000), "second");
  if (abs < 3_600_000) return rtf.format(Math.round(diffMs / 60_000), "minute");
  if (abs < 86_400_000) return rtf.format(Math.round(diffMs / 3_600_000), "hour");
  return rtf.format(Math.round(diffMs / 86_400_000), "day");
}

export function humanizeAction(value: string): string {
  return value
    .replaceAll(".", " ")
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}
