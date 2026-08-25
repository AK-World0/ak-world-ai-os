import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "../../../../../lib/auth/constants";
import { hasTrustedMutationOrigin } from "../../../../../lib/auth/origin";

const API_BASE_URL = process.env.AK_API_URL ?? "http://127.0.0.1:8000";

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ workspace: string }> },
) {
  if (!hasTrustedMutationOrigin(request)) {
    return NextResponse.json(
      { detail: { code: "ASTRA_UPLOAD_ORIGIN_REJECTED", message: "Cross-origin upload rejected." } },
      { status: 403 },
    );
  }

  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json(
      { detail: { code: "ASTRA_UPLOAD_SESSION_REQUIRED", message: "Your Astra session is no longer available. Sign in again, then retry the upload.", retryable: true } },
      { status: 401 },
    );
  }

  const { workspace } = await context.params;
  if (!workspace || workspace.length > 120 || !/^[A-Za-z0-9_-]+$/.test(workspace)) {
    return NextResponse.json({ detail: "Invalid workspace" }, { status: 400 });
  }

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return NextResponse.json({ detail: "Invalid upload form" }, { status: 400 });
  }
  const file = form.get("file");
  if (!(file instanceof File)) {
    return NextResponse.json({ detail: "A file is required" }, { status: 400 });
  }

  const upstreamForm = new FormData();
  upstreamForm.append("file", file, file.name);

  try {
    const response = await fetch(
      `${API_BASE_URL}/api/v1/astra/workspaces/${encodeURIComponent(workspace)}/attachments`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: upstreamForm,
        cache: "no-store",
        signal: AbortSignal.timeout(120_000),
      },
    );
    const payload = await response.json().catch(() => ({ detail: "Attachment service returned an invalid response" }));
    if (response.status === 401) {
      cookieStore.set(SESSION_COOKIE_NAME, "", { path: "/", maxAge: 0 });
      return NextResponse.json(
        { detail: { code: "ASTRA_UPLOAD_SESSION_EXPIRED", message: "Your Astra session expired before the file reached the analyzer. Sign in again, then retry the same file.", retryable: true } },
        { status: 401 },
      );
    }
    return NextResponse.json(payload, { status: response.status, headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    const name = error instanceof Error ? error.name : "";
    if (name === "TimeoutError" || name === "AbortError") {
      return NextResponse.json(
        { detail: { code: "ASTRA_UPLOAD_TIMEOUT", message: "The file upload timed out before the analyzer received it. Retry the same file.", retryable: true } },
        { status: 504 },
      );
    }
    return NextResponse.json(
      { detail: { code: "ASTRA_UPLOAD_BACKEND_UNAVAILABLE", message: "Astra could not reach the file service. Retry in a moment.", retryable: true } },
      { status: 503 },
    );
  }
}
