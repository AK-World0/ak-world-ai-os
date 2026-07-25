import { NextResponse } from "next/server";
import { hasTrustedMutationOrigin } from "../../../../../lib/auth/origin";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../../lib/astra-server";

const ASTRA_OAUTH_STATE_COOKIE = "astra_oauth_state";

async function startGoogle(request: Request, turnstileToken = "", deviceId = "") {
  try {
    const url = new URL(`${AK_API_BASE_URL}/api/v1/astra/auth/google/start`);
    if (turnstileToken) url.searchParams.set("turnstile_token", turnstileToken);
    if (deviceId) url.searchParams.set("device_id", deviceId);
    const response = await fetch(url, {
      headers: astraBackendHeaders(deviceId ? { "X-Astra-Device-ID": deviceId } : undefined),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    const payload = await readBackendPayload(response) as Record<string, unknown>;
    if (!response.ok) return NextResponse.json(payload, { status: response.status });

    const authorizationUrl = typeof payload.authorization_url === "string" ? payload.authorization_url : "";
    if (!authorizationUrl) return NextResponse.json({ detail: "Google sign-in service returned an invalid authorization URL" }, { status: 502 });
    const state = new URL(authorizationUrl).searchParams.get("state") ?? "";
    if (!state) return NextResponse.json({ detail: "Google sign-in service did not return a state token" }, { status: 502 });

    const next = NextResponse.json({ authorization_url: authorizationUrl });
    next.cookies.set(ASTRA_OAUTH_STATE_COOKIE, state, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/api/astra/google",
      maxAge: 600
    });
    return next;
  } catch {
    return NextResponse.json({ detail: "Google sign-in service is unavailable" }, { status: 503 });
  }
}

export async function POST(request: Request) {
  if (!hasTrustedMutationOrigin(request)) {
    return NextResponse.json({ detail: "Cross-origin sign-in request rejected" }, { status: 403 });
  }
  let payload: Record<string, unknown> = {};
  try {
    payload = await request.json() as Record<string, unknown>;
  } catch {
    // Empty body is permitted while Turnstile is disabled.
  }
  return startGoogle(
    request,
    typeof payload.turnstile_token === "string" ? payload.turnstile_token : "",
    typeof payload.device_id === "string" ? payload.device_id : ""
  );
}

export async function GET(request: Request) {
  const url = new URL(request.url);
  return startGoogle(
    request,
    url.searchParams.get("turnstile_token") ?? "",
    url.searchParams.get("device_id") ?? ""
  );
}
