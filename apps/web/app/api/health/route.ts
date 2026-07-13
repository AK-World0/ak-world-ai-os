import { NextResponse } from "next/server";

const API_BASE_URL = process.env.AK_API_URL ?? "http://127.0.0.1:8000";

export async function GET() {
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/health/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(5_000)
    });
    const payload = await response.json().catch(() => ({ status: "invalid_backend_response" }));
    return NextResponse.json(
      {
        status: response.ok ? "ready" : "not_ready",
        service: "AK World AI Business OS Web",
        backend: payload
      },
      {
        status: response.ok ? 200 : 503,
        headers: { "Cache-Control": "no-store" }
      }
    );
  } catch {
    return NextResponse.json(
      { status: "not_ready", service: "AK World AI Business OS Web", backend: { status: "unavailable" } },
      { status: 503, headers: { "Cache-Control": "no-store" } }
    );
  }
}
