import { cookies } from "next/headers";
import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "../../../../lib/auth/constants";
import { hasTrustedMutationOrigin } from "../../../../lib/auth/origin";

const API_BASE_URL = process.env.AK_API_URL ?? "http://127.0.0.1:8000";

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });

  const { path } = await context.params;
  if (!path.length || path.some((segment) => segment === ".." || segment.includes("/"))) {
    return NextResponse.json({ detail: "Invalid API path" }, { status: 400 });
  }

  const upstreamUrl = new URL(`${API_BASE_URL}/${path.map(encodeURIComponent).join("/")}`);
  request.nextUrl.searchParams.forEach((value, key) => upstreamUrl.searchParams.append(key, value));

  const headers = new Headers();
  headers.set("Authorization", `Bearer ${token}`);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("Content-Type", contentType);
  const googleDriveToken = request.headers.get("x-astra-google-drive-token");
  if (googleDriveToken) headers.set("X-Astra-Google-Drive-Token", googleDriveToken);

  const method = request.method.toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    if (!hasTrustedMutationOrigin(request)) {
      return NextResponse.json({ detail: "Cross-origin API mutation rejected" }, { status: 403 });
    }
  }
  const body = method === "GET" || method === "HEAD" ? undefined : await request.arrayBuffer();

  const isConversationGeneration = method === "POST"
    && /^api\/v1\/workspaces\/[^/]+\/intelligence\/workspace\/conversations\/[^/]+\/messages$/.test(path.join("/"));
  const isGoogleDriveImport = method === "POST"
    && /^api\/v1\/astra\/workspaces\/[^/]+\/attachments\/google-drive$/.test(path.join("/"));
  const isRealtimeToken = method === "POST"
    && /^api\/v1\/astra\/workspaces\/[^/]+\/realtime\/token$/.test(path.join("/"));
  const isRealtimeCall = method === "POST"
    && /^api\/v1\/astra\/workspaces\/[^/]+\/realtime\/call$/.test(path.join("/"));
  const upstreamSignal = isConversationGeneration
    ? request.signal
    : AbortSignal.timeout(
        (isRealtimeToken || isRealtimeCall) ? 60_000
          : (contentType?.includes("multipart/form-data") || isGoogleDriveImport) ? 120_000
          : 30_000,
      );

  try {
    const response = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: upstreamSignal
    });
    const responseHeaders = new Headers();
    const responseContentType = response.headers.get("content-type");
    if (responseContentType) responseHeaders.set("Content-Type", responseContentType);
    responseHeaders.set("Cache-Control", "no-store");

    if (response.status === 401) {
      cookieStore.set(SESSION_COOKIE_NAME, "", { path: "/", maxAge: 0 });
    }

    // Pass the upstream body through instead of buffering it. This preserves
    // progressive/SSE-capable responses while remaining valid for JSON/binary APIs.
    return new NextResponse(response.body, { status: response.status, headers: responseHeaders });
  } catch (error) {
    const name = error instanceof Error ? error.name : "";
    if (name === "TimeoutError" || name === "AbortError") {
      return NextResponse.json(
        { detail: "The backend request timed out before it completed.", code: "BACKEND_TIMEOUT", retryable: true },
        { status: 504 },
      );
    }
    return NextResponse.json(
      { detail: "Astra AI could not reach the backend service.", code: "BACKEND_UNAVAILABLE", retryable: true },
      { status: 503 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
