import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { isTokenExpired, sanitizeNextPath, withSafeNext } from "@/lib/jwt-claims";
import { isCrossSiteRequest } from "@/lib/origin";

/**
 * Proxy (Next 16's replacement of `middleware.ts`): OPTIMISTIC checks only.
 * We read the cookie and NEVER make a network call here (it runs on every
 * request, prefetches included). The check that counts stays in Django
 * (`IsAuthenticated`).
 *
 * Three cases:
 * 1. no session cookie            -> /login?next=...
 * 2. access expired, refresh alive -> bounce through the Route Handler
 *    `/api/auth/refresh` (the only place allowed to write cookies), which renews
 *    and sends the user back to `next`. GET/HEAD only: a 307 on a POST (Server
 *    Action, SSE stream) would replay the body.
 * 3. valid access                  -> pass.
 */
const PUBLIC_PATHS = ["/login", "/2fa", "/api/auth", "/api/copilotkit"];
const REFRESH_PATH = "/api/auth/refresh";
const ACCESS_SKEW_SECONDS = 60;
const HOME_PATH = "/chat";

function isPublicPath(pathname: string): boolean {
  return PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

function isStaticAsset(pathname: string): boolean {
  return pathname.startsWith("/_next") || pathname.startsWith("/_static") || pathname === "/favicon.ico";
}

/**
 * ABSOLUTE, same-origin `Location`. Two traps force this construction:
 * - no relative URL: Next 16's middleware adapter re-parses every proxy
 *   `Location` and a relative one crashes the request (500);
 * - not `request.nextUrl.origin`: it derives from the LISTEN address
 *   (`http://0.0.0.0:3000` in dev), not from `Host`, so the browser would be
 *   sent to `0.0.0.0`.
 * The origin therefore comes from the `Host` header (exactly what the browser
 * typed), with `x-forwarded-proto` for the scheme behind a TLS proxy. An invalid
 * Host falls back to a relative URL.
 */
const HOST_HEADER_RE = /^[a-zA-Z0-9.\-]+(?::\d+)?$|^\[[0-9a-fA-F:]+\](?::\d+)?$/;

function redirectTo(request: NextRequest, location: string): NextResponse {
  const host = request.headers.get("host") ?? "";
  const proto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim() ?? "http";
  const origin = HOST_HEADER_RE.test(host) ? `${proto}://${host}` : "";
  return new NextResponse(null, { status: 307, headers: { location: origin ? `${origin}${location}` : location } });
}

function redirectToLogin(request: NextRequest, pathname: string): NextResponse {
  return redirectTo(request, withSafeNext("/login", pathname + request.nextUrl.search));
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (isStaticAsset(pathname)) return NextResponse.next();

  // CSRF: a Route Handler that writes only accepts the same origin (lib/origin.ts).
  if (pathname.startsWith("/api/") && isCrossSiteRequest(request.method, request.headers)) {
    return NextResponse.json({ error: "Request refused (origin not allowed).", code: "origin_refused" }, { status: 403 });
  }

  const access = request.cookies.get("access")?.value;
  const refresh = request.cookies.get("refresh")?.value;

  if (isPublicPath(pathname)) {
    // /login while the session is still alive -> back to `next`.
    if (pathname === "/login" && access && !isTokenExpired(access, ACCESS_SKEW_SECONDS)) {
      return redirectTo(request, sanitizeNextPath(request.nextUrl.searchParams.get("next")) ?? HOME_PATH);
    }
    return NextResponse.next();
  }

  // Static file outside a route (svg, png): let it through.
  if (pathname.includes(".")) return NextResponse.next();

  if (!access && !refresh) return redirectToLogin(request, pathname);

  const expired = !access || isTokenExpired(access, ACCESS_SKEW_SECONDS);
  if (expired) {
    if (refresh && (request.method === "GET" || request.method === "HEAD")) {
      return redirectTo(request, `${REFRESH_PATH}?next=${encodeURIComponent(pathname + request.nextUrl.search)}`);
    }
    if (!refresh) return redirectToLogin(request, pathname);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|placeholder.svg).*)"],
};
