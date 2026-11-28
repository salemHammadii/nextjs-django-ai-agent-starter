import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

import { jsonError } from "@/lib/bff";
import { TEMP_2FA_TTL_SECONDS, applyTemp2FACookie, cookiesSecure } from "@/lib/auth-cookies";
import { publicDjangoFetch } from "@/lib/server-fetch";

/**
 * BFF 2FA resend. The `temp_token` only travels in the httpOnly cookie: it is
 * never returned to the client. Django enforces the cooldown (429).
 */
export async function POST(request: NextRequest) {
  const tempToken = request.cookies.get("temp_2fa")?.value;
  if (!tempToken) {
    return jsonError("2FA session missing. Sign in again.", "invalid_temp_token", 401);
  }

  const res = await publicDjangoFetch("/api/v1/auth/2fa/send", {
    method: "POST",
    body: JSON.stringify({ temp_token: tempToken }),
    signal: request.signal,
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) return NextResponse.json(data ?? { error: "Resend failed." }, { status: res.status });

  const response = NextResponse.json(
    { message: data.message, expiresIn: data.expires_in ?? TEMP_2FA_TTL_SECONDS },
    { status: 200 },
  );
  if (data.temp_token) applyTemp2FACookie(response, data.temp_token, cookiesSecure(request));
  return response;
}
