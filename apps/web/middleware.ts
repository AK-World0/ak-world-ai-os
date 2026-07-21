import { NextRequest, NextResponse } from "next/server";
import { SESSION_COOKIE_NAME } from "./lib/auth/constants";

function hostname(request: NextRequest): string {
  return (request.headers.get("host") ?? request.nextUrl.hostname)
    .split(":", 1)[0]
    .trim()
    .toLowerCase();
}

function isAstraHost(request: NextRequest): boolean {
  const host = hostname(request);
  return host === "astraai.pro" || host === "www.astraai.pro";
}

export function middleware(request: NextRequest) {
  if (isAstraHost(request)) {
    if (request.nextUrl.pathname === "/") {
      const rewriteUrl = request.nextUrl.clone();
      rewriteUrl.pathname = "/astra";
      return NextResponse.rewrite(rewriteUrl);
    }

    if (request.nextUrl.pathname.startsWith("/app/")) {
      const businessBase = process.env.AK_BUSINESS_OS_BASE_URL ?? "https://staging.akworldservice.com";
      return NextResponse.redirect(new URL(`${request.nextUrl.pathname}${request.nextUrl.search}`, businessBase));
    }
  }

  if (!isAstraHost(request) && request.nextUrl.pathname.startsWith("/astra")) {
    return NextResponse.redirect(new URL("/", request.url));
  }

  if (request.nextUrl.pathname.startsWith("/app/")) {
    const token = request.cookies.get(SESSION_COOKIE_NAME)?.value;
    if (!token) {
      const loginUrl = new URL("/login", request.url);
      loginUrl.searchParams.set("next", `${request.nextUrl.pathname}${request.nextUrl.search}`);
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/", "/app/:path*", "/astra/:path*"]
};
