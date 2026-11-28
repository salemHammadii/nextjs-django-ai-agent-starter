/**
 * BFF auth cookie helpers (server side only).
 *
 * Two complementary APIs, ONE source of truth for the options:
 *  - `apply*(response, ...)`: write `Set-Cookie` on a NextResponse. This is what
 *    Route Handlers use (explicit, reliable);
 *  - `get*()` / `clearAuthCookies()`: the `cookies()` store, reserved for Server
 *    Functions (a Server Component render cannot write cookies).
 *
 * Tokens NEVER leave the server: the browser only receives `expiresIn` (a
 * duration), never `access` / `refresh` / `temp_token`.
 */
import { cookies } from "next/headers";
import type { NextRequest, NextResponse } from "next/server";

import { ACCESS_TTL_SECONDS, REFRESH_TTL_SECONDS } from "@/lib/jwt-claims";

const IS_PROD = process.env.NODE_ENV === "production";

/** Optional override from the env: "true" or "false". Absent -> detection. */
const COOKIE_SECURE_FORCED = (process.env.COOKIE_SECURE ?? "").toLowerCase();

export const TEMP_2FA_TTL_SECONDS = 5 * 60;
export const ACCESS_COOKIE = "access";
export const REFRESH_COOKIE = "refresh";
export const TEMP_2FA_COOKIE = "temp_2fa";

/** HTTPS known for a request: `x-forwarded-proto` (reverse proxy) wins, else the URL scheme. */
export function httpsFromProto(request?: NextRequest): boolean {
  const forwarded = request?.headers.get("x-forwarded-proto");
  if (forwarded) return forwarded.split(",")[0].trim().toLowerCase() === "https";
  try {
    return request?.nextUrl.protocol === "https:";
  } catch {
    return false;
  }
}

/**
 * `secure` flag for ONE cookie write, computed per request.
 *
 * Fixed at startup (`IS_PROD`) it breaks a plain-HTTP intranet: the browser
 * silently drops `Secure` cookies and "nothing happens" after login. Order: env
 * override -> HTTPS detected from the request -> prod/dev default.
 */
export function cookiesSecure(request?: NextRequest): boolean {
  if (COOKIE_SECURE_FORCED === "true") return true;
  if (COOKIE_SECURE_FORCED === "false") return false;
  if (request) return httpsFromProto(request);
  return IS_PROD;
}

/** httpOnly, SameSite=Lax, path=/, host-only (no Domain). */
export const COOKIE_BASE = { httpOnly: true, sameSite: "lax" as const, path: "/" } as const;

type TokenPair = { access: string; refresh?: string };

export function applyAuthCookies(response: NextResponse, tokens: TokenPair, secure = cookiesSecure()): NextResponse {
  response.cookies.set(ACCESS_COOKIE, tokens.access, { ...COOKIE_BASE, secure, maxAge: ACCESS_TTL_SECONDS });
  if (tokens.refresh) {
    response.cookies.set(REFRESH_COOKIE, tokens.refresh, { ...COOKIE_BASE, secure, maxAge: REFRESH_TTL_SECONDS });
  }
  return response;
}

export function applyTemp2FACookie(response: NextResponse, tempToken: string, secure = cookiesSecure()): NextResponse {
  response.cookies.set(TEMP_2FA_COOKIE, tempToken, { ...COOKIE_BASE, secure, maxAge: TEMP_2FA_TTL_SECONDS });
  return response;
}

/** Set the tokens and drop the temporary 2FA cookie (end of the sign-in). */
export function applyFullLogin(response: NextResponse, tokens: TokenPair, secure = cookiesSecure()): NextResponse {
  applyAuthCookies(response, tokens, secure);
  response.cookies.delete(TEMP_2FA_COOKIE);
  return response;
}

export function clearAuthCookiesOn(response: NextResponse): NextResponse {
  response.cookies.delete(ACCESS_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
  response.cookies.delete(TEMP_2FA_COOKIE);
  return response;
}

/** Store-based deletion: Server Functions only. */
export async function clearAuthCookies(): Promise<void> {
  const store = await cookies();
  store.delete(ACCESS_COOKIE);
  store.delete(REFRESH_COOKIE);
  store.delete(TEMP_2FA_COOKIE);
}

export async function getAccessToken(): Promise<string | undefined> {
  return (await cookies()).get(ACCESS_COOKIE)?.value;
}

export async function getRefreshToken(): Promise<string | undefined> {
  return (await cookies()).get(REFRESH_COOKIE)?.value;
}
