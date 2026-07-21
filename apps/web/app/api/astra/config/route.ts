import { NextResponse } from "next/server";
import { AK_API_BASE_URL, astraBackendHeaders, readBackendPayload } from "../../../../lib/astra-server";

export async function GET() {
  try {
    const response = await fetch(`${AK_API_BASE_URL}/api/v1/astra/public/config`, {
      headers: astraBackendHeaders(),
      cache: "no-store",
      signal: AbortSignal.timeout(15_000)
    });
    const payload = await readBackendPayload(response);
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json({ detail: "Astra configuration service is unavailable" }, { status: 503 });
  }
}
