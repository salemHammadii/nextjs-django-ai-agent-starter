import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { clearAuthCookiesOn } from "@/lib/auth-cookies";
import { ACCESS_TTL_SECONDS, sanitizeNextPath, tokenExpiresIn, withSafeNext } from "@/lib/jwt-claims";
import { renewSession } from "@/lib/server-fetch";

const HOME_PATH = "/chat";

/**
 * BFF refresh: uses the httpOnly `refresh` cookie to get a new pair. Django
 * rotates it, we update the cookies and return `expiresIn` (so the client knows
 * when to renew without reading the cookie).
 *
 * POST: called by the client (auto-renewal) -> JSON.
 * GET:  proxy bounce when the access token is expired -> redirect to `next`.
 *
 * Cookies are only purged when Django REFUSES the refresh token. If Django is
 * unreachable we answer 503 and keep the session.
 */
async function performRefresh(): Promise<{ ok: true; expiresIn: number } | { ok: false; response: NextResponse }> {
  const renewed = await renewSession();

  if (renewed.status === "renewed") {
    return { ok: true, expiresIn: tokenExpiresIn(renewed.pair.access) ?? ACCESS_TTL_SECONDS };
  }
  if (renewed.status === "unreachable") {
    return {
      ok: false,
      response: NextResponse.json(
        { error: "Server unavailable. Try again in a moment.", code: "upstream_unavailable" },
        { status: 503 },
      ),
    };
  }
  if (renewed.status === "absent") {
    return { ok: false, response: NextResponse.json({ error: "No session" }, { status: 401 }) };
  }
  // rejected: `renewSession` purged the store, purge the response too.
  const response = NextResponse.json({ error: "Session expired", code: "AUTH_EXPIRED" }, { status: 401 });
  return { ok: false, response: clearAuthCookiesOn(response) };
}

export async function POST() {
  const result = await performRefresh();
  if (!result.ok) return result.response;
  return NextResponse.json({ ok: true, expiresIn: result.expiresIn }, { headers: { "Cache-Control": "no-store" } });
}

/** RELATIVE redirect: the browser resolves it against the URL it asked for. */
function redirectTo(location: string): NextResponse {
  return new NextResponse(null, { status: 307, headers: { location } });
}

export async function GET(request: NextRequest) {
  const result = await performRefresh();
  const requestedNext = request.nextUrl.searchParams.get("next");

  if (!result.ok) {
    // Only go to /login if the session is DEAD; if Django is merely unreachable
    // send the user back to their page (the access token may still be valid).
    return redirectTo(
      result.response.status === 503
        ? (sanitizeNextPath(requestedNext) ?? HOME_PATH)
        : withSafeNext("/login", requestedNext),
    );
  }
  return redirectTo(sanitizeNextPath(requestedNext) ?? HOME_PATH);
}
