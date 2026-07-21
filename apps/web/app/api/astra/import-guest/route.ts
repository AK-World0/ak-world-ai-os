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
  let body: { workspace?: string; prompt?: string; answer?: string; metadata?: Record<string, unknown> };
  try { body = await request.json(); } catch { return NextResponse.json({ detail: "Invalid JSON request" }, { status: 400 }); }
  const workspace = String(body.workspace ?? "").trim();
  if (!workspace) return NextResponse.json({ detail: "Workspace is required" }, { status: 400 });
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/workspaces/${encodeURIComponent(workspace)}/import-guest`, {
      method: "POST",
      headers: astraBackendHeaders({ "Content-Type": "application/json", Authorization: `Bearer ${token}` }),
      body: JSON.stringify({ prompt: body.prompt, answer: body.answer, metadata: body.metadata ?? {} }),
      cache: "no-store",
      signal: AbortSignal.timeout(20_000)
    });
    const payload = await readBackendPayload(response);
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json({ detail: "Guest conversation import is unavailable" }, { status: 503 });
  }
}
