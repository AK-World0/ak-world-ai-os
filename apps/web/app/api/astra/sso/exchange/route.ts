import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { DEFAULT_SESSION_MAX_AGE_SECONDS, SESSION_COOKIE_NAME } from "../../../../../lib/auth/constants";
import { hasTrustedMutationOrigin } from "../../../../../lib/auth/origin";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../../lib/astra-server";

export async function POST(request: Request) {
  if (!hasTrustedMutationOrigin(request)) return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
  let body: unknown;
  try { body = await request.json(); } catch { return NextResponse.json({ detail: "Invalid JSON request" }, { status: 400 }); }
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/sso/exchange`, {
      method: "POST",
      headers: astraBackendHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    const payload = await readBackendPayload(response) as Record<string, unknown>;
    if (!response.ok) return NextResponse.json(payload, { status: response.status });
    const accessToken = typeof payload.access_token === "string" ? payload.access_token : "";
    if (!accessToken) return NextResponse.json({ detail: "SSO exchange did not return a session token" }, { status: 502 });
    const cookieStore = await cookies();
    cookieStore.set(SESSION_COOKIE_NAME, accessToken, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: Number(process.env.AK_SESSION_MAX_AGE_SECONDS ?? DEFAULT_SESSION_MAX_AGE_SECONDS)
    });
    return NextResponse.json({ user: payload.user, workspaces: payload.workspaces });
  } catch {
    return NextResponse.json({ detail: "SSO exchange service is unavailable" }, { status: 503 });
  }
}
