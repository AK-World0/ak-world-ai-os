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
  let body: { target_workspace?: string };
  try { body = await request.json(); } catch { return NextResponse.json({ detail: "Invalid JSON request" }, { status: 400 }); }
  const target = String(body.target_workspace ?? "").trim();
  if (!target) return NextResponse.json({ detail: "Target workspace is required" }, { status: 400 });
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/sso/ticket`, {
      method: "POST",
      headers: astraBackendHeaders({ "Content-Type": "application/json", Authorization: `Bearer ${token}` }),
      body: JSON.stringify({ target_workspace: target }),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    const payload = await readBackendPayload(response) as Record<string, unknown>;
    if (!response.ok) return NextResponse.json(payload, { status: response.status });
    const ticket = typeof payload.ticket === "string" ? payload.ticket : "";
    if (!ticket) return NextResponse.json({ detail: "SSO service did not return a ticket" }, { status: 502 });
    const base = (process.env.AK_BUSINESS_OS_BASE_URL ?? "https://staging.akworldservice.com").replace(/\/$/, "");
    const destination = `${base}/sso/consume#ticket=${encodeURIComponent(ticket)}&workspace=${encodeURIComponent(target)}`;
    return NextResponse.json({ destination });
  } catch {
    return NextResponse.json({ detail: "Business OS handoff service is unavailable" }, { status: 503 });
  }
}
