import { NextResponse } from "next/server";

import { clearAuthCookies, getAccessToken, getRefreshToken } from "@/lib/auth-cookies";

const DJANGO_URL = process.env.DJANGO_URL;

/** BFF logout: blacklist the refresh token in Django, then purge the cookies. */
export async function POST() {
  const [refresh, access] = await Promise.all([getRefreshToken(), getAccessToken()]);

  if (refresh) {
    await fetch(`${DJANGO_URL}/api/v1/auth/logout`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(access ? { Authorization: `Bearer ${access}` } : {}) },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    }).catch(() => null); // best effort: purge the cookies anyway
  }

  await clearAuthCookies();
  return NextResponse.json({ ok: true });
}
