import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { jsonError, readJsonBody } from "@/lib/bff";
import { applyFullLogin, cookiesSecure } from "@/lib/auth-cookies";
import { ACCESS_TTL_SECONDS, tokenExpiresIn } from "@/lib/jwt-claims";
import { publicDjangoFetch } from "@/lib/server-fetch";

/** BFF 2FA verify: the temp token comes from the httpOnly cookie, the code from the form. */
export async function POST(request: NextRequest) {
  const tempToken = request.cookies.get("temp_2fa")?.value;
  if (!tempToken) {
    return jsonError("2FA session missing. Sign in again.", "invalid_temp_token", 401);
  }

  const parsed = await readJsonBody<{ code?: string }>(request);
  if (!parsed.ok) return parsed.response;
  const code = parsed.data.code;
  if (!code || !/^\d{6}$/.test(code)) {
    return jsonError("The code must be 6 digits.", "invalid_code", 400);
  }

  const res = await publicDjangoFetch("/api/v1/auth/2fa/verify", {
    method: "POST",
    body: JSON.stringify({ temp_token: tempToken, code }),
    signal: request.signal,
  });
  const data = await res.json().catch(() => null);

  if (!res.ok) return NextResponse.json(data ?? { error: "Verification failed." }, { status: res.status });

  const response = NextResponse.json(
    { user: data.user, expiresIn: tokenExpiresIn(data.access) ?? ACCESS_TTL_SECONDS },
    { status: 200 },
  );
  applyFullLogin(response, { access: data.access, refresh: data.refresh }, cookiesSecure(request));
  return response;
}
