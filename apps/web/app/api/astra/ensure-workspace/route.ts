import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "../../../../lib/auth/constants";
import { hasTrustedMutationOrigin } from "../../../../lib/auth/origin";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../lib/astra-server";

export async function POST(request: Request) {
  if (!hasTrustedMutationOrigin(request)) return NextResponse.json({ detail: "Cross-origin request rejected" }, { status: 403 });
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/auth/ensure-workspace`, {
      method: "POST",
      headers: astraBackendHeaders({ Authorization: `Bearer ${token}` }),
      cache: "no-store",
      signal: AbortSignal.timeout(20_000)
    });
    const payload = await readBackendPayload(response) as Record<string, unknown>;
    return NextResponse.json({ user: payload.user, workspaces: payload.workspaces }, { status: response.status });
  } catch {
    return NextResponse.json({ detail: "Astra account service is unavailable" }, { status: 503 });
  }
}
