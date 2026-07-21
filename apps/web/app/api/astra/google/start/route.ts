import { NextResponse } from "next/server";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../../lib/astra-server";

const ASTRA_OAUTH_STATE_COOKIE = "astra_oauth_state";

export async function GET() {
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/auth/google/start`, {
      headers: astraBackendHeaders(),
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
