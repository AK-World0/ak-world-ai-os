import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "../../../../lib/auth/constants";

const API_BASE_URL = process.env.AK_API_URL ?? "http://127.0.0.1:8000";

export async function GET() {
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });

  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    const payload = await response.json().catch(() => ({ detail: "Authentication service returned an invalid response" }));
    if (response.status === 401) {
      cookieStore.set(SESSION_COOKIE_NAME, "", { path: "/", maxAge: 0 });
    }
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json({ detail: "Authentication service is unavailable" }, { status: 503 });
  }
}
