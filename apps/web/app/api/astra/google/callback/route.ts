import { NextRequest, NextResponse } from "next/server";
import { DEFAULT_SESSION_MAX_AGE_SECONDS, SESSION_COOKIE_NAME } from "../../../../../lib/auth/constants";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../../lib/astra-server";

const ASTRA_OAUTH_STATE_COOKIE = "astra_oauth_state";
const ASTRA_PUBLIC_BASE_URL = process.env.ASTRA_PUBLIC_BASE_URL ?? "https://astraai.pro";

function redirectWithClearedState(request: NextRequest, path: string) {
  const response = NextResponse.redirect(new URL(path, ASTRA_PUBLIC_BASE_URL));
  response.cookies.set(ASTRA_OAUTH_STATE_COOKIE, "", {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/api/astra/google",
    maxAge: 0
  });
  return response;
}

export async function GET(request: NextRequest) {
  const code = request.nextUrl.searchParams.get("code") ?? "";
  const state = request.nextUrl.searchParams.get("state") ?? "";
  const expectedState = request.cookies.get(ASTRA_OAUTH_STATE_COOKIE)?.value ?? "";
  const error = request.nextUrl.searchParams.get("error");

  if (error) return redirectWithClearedState(request, `/?auth_error=${encodeURIComponent(error)}`);
  if (!code || !state) return redirectWithClearedState(request, "/?auth_error=missing_google_callback");
  if (!expectedState || state !== expectedState) {
    return redirectWithClearedState(request, "/?auth_error=google_state_mismatch");
  }

  try {
    const backendUrl = new URL(`${AK_API_BASE_URL}/api/v1/astra/auth/google/callback`);
    backendUrl.searchParams.set("code", code);
    backendUrl.searchParams.set("state", state);
    const response = await fetch(backendUrl, {
      headers: astraBackendHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(30_000)
    });
    const payload = await readBackendPayload(response) as Record<string, unknown>;
    if (!response.ok) {
      const detail = typeof payload.detail === "string" ? payload.detail : "Google sign-in failed";
      return redirectWithClearedState(request, `/?auth_error=${encodeURIComponent(detail)}`);
    }
    const accessToken = typeof payload.access_token === "string" ? payload.access_token : "";
    if (!accessToken) return redirectWithClearedState(request, "/?auth_error=missing_session_token");

    const next = redirectWithClearedState(request, "/");
    next.cookies.set(SESSION_COOKIE_NAME, accessToken, {
      httpOnly: true,
      sameSite: "lax",
      secure: process.env.NODE_ENV === "production",
      path: "/",
      maxAge: Number(process.env.AK_SESSION_MAX_AGE_SECONDS ?? DEFAULT_SESSION_MAX_AGE_SECONDS)
    });
    return next;
  } catch {
    return redirectWithClearedState(request, "/?auth_error=google_service_unavailable");
  }
}
