import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { readJsonBody } from "@/lib/bff";
import { applyFullLogin, applyTemp2FACookie, cookiesSecure } from "@/lib/auth-cookies";
import { ACCESS_TTL_SECONDS, tokenExpiresIn } from "@/lib/jwt-claims";
import { publicDjangoFetch } from "@/lib/server-fetch";

/**
 * BFF login: proxy to Django `/api/v1/auth/login`, then set the httpOnly
 * `access` + `refresh` cookies.
 *
 * - Django down -> **503 `upstream_unavailable`** (not an HTML 500), so the form
 *   says "server unavailable" instead of accusing the credentials.
 * - The 2FA `temp_token` is NOT returned as JSON: it stays in the httpOnly
 *   `temp_2fa` cookie, out of reach of any script on the page.
 */
export async function POST(request: NextRequest) {
  const parsed = await readJsonBody<{ identifier?: string; password?: string }>(request);
  if (!parsed.ok) return parsed.response;
  const { identifier, password } = parsed.data;

  if (!identifier || !password) {
    return NextResponse.json({ error: "Username and password required." }, { status: 400 });
  }

  const res = await publicDjangoFetch("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ identifier, password }),
    signal: request.signal,
  });
  const data = await res.json().catch(() => null);

  // OTP enabled on the backend: Django answers 202 {requires_2fa, temp_token}.
  if (res.status === 202 && data?.requires_2fa) {
    const response = NextResponse.json(
      { requires2FA: true, expiresIn: data.expires_in ?? 300, message: data.message },
      { status: 202 },
    );
    applyTemp2FACookie(response, data.temp_token, cookiesSecure(request));
    return response;
  }

  if (!res.ok) {
    // Propagate Django's error (401 invalid, 403 superuser/inactive, 429 throttle).
    return NextResponse.json(data ?? { error: "Sign-in failed." }, { status: res.status });
  }

  const response = NextResponse.json(
    // Only the access token expiry is exposed (a duration), never a token.
    { user: data.user, expiresIn: tokenExpiresIn(data.access) ?? ACCESS_TTL_SECONDS },
    { status: 200 },
  );
  applyFullLogin(response, { access: data.access, refresh: data.refresh }, cookiesSecure(request));
  return response;
}
