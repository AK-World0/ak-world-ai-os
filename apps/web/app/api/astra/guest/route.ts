import { NextResponse } from "next/server";
import { hasTrustedMutationOrigin } from "../../../../lib/auth/origin";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../lib/astra-server";

export async function POST(request: Request) {
  if (!hasTrustedMutationOrigin(request)) {
    return NextResponse.json({ detail: "Cross-origin Astra request rejected" }, { status: 403 });
  }
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid JSON request" }, { status: 400 });
  }
  const clientIp = (request.headers.get("x-forwarded-for") ?? request.headers.get("x-real-ip") ?? "unknown")
    .split(",", 1)[0]
    .trim();
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/public/guest-chat`, {
      method: "POST",
      headers: astraBackendHeaders({ "Content-Type": "application/json", "X-Forwarded-For": clientIp }),
      body: JSON.stringify(body),
      cache: "no-store",
      signal: request.signal
    });
    const payload = await readBackendPayload(response);
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json(
      { detail: "Astra AI could not reach the backend service.", code: "BACKEND_UNAVAILABLE", retryable: true },
      { status: 503 },
    );
  }
}
