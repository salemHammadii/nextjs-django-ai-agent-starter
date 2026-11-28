/**
 * JWT claim reading: a PURE module, importable from `proxy.ts` as well as from
 * Server Components and Route Handlers.
 *
 * The signature is NOT verified here: the signing key lives in Django. The real
 * check is Django's `IsAuthenticated`. This module only answers the optimistic
 * question "is the access token still inside its lifetime?", exactly what the
 * Next.js docs recommend for Proxy (read the cookie, no network call).
 */

export const ACCESS_TTL_SECONDS = 15 * 60;
export const REFRESH_TTL_SECONDS = 5 * 24 * 60 * 60;

/** Machine code exchanged between the BFF, the client and the UI. */
export const AUTH_EXPIRED_CODE = "AUTH_EXPIRED";

export type JwtClaims = {
  exp?: number;
  iat?: number;
  user_id?: string | number;
  token_type?: string;
};

function base64UrlDecode(segment: string): string | null {
  try {
    const normalized = segment.replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized.padEnd(normalized.length + ((4 - (normalized.length % 4)) % 4), "=");
    return atob(padded);
  } catch {
    return null;
  }
}

/** Decode a JWT payload without verifying the signature. */
export function decodeJwtClaims(token: string | null | undefined): JwtClaims | null {
  if (!token) return null;
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  const json = base64UrlDecode(parts[1]);
  if (!json) return null;
  try {
    const claims = JSON.parse(json) as unknown;
    return claims && typeof claims === "object" ? (claims as JwtClaims) : null;
  } catch {
    return null;
  }
}

/** `true` if the token is expired (or will be within `skewSeconds`). Unreadable = expired. */
export function isTokenExpired(token: string | null | undefined, skewSeconds = 0): boolean {
  const exp = decodeJwtClaims(token)?.exp;
  if (typeof exp !== "number") return true;
  return exp * 1000 - skewSeconds * 1000 <= Date.now();
}

/** Seconds left before expiry (null if `exp` is missing). */
export function tokenExpiresIn(token: string | null | undefined): number | null {
  const exp = decodeJwtClaims(token)?.exp;
  if (typeof exp !== "number") return null;
  return Math.max(0, Math.round(exp - Date.now() / 1000));
}

/**
 * Prevents open redirects: only an internal path (`/x`) is accepted, never an
 * absolute URL nor a protocol-relative one (`//evil.com`).
 *
 * Control characters are rejected too: the WHATWG URL parser STRIPS them before
 * resolving, so `/\t/evil.com` (from `?next=/%09/evil.com`) would become
 * `//evil.com`.
 */
export function sanitizeNextPath(value: string | null | undefined): string | null {
  if (!value) return null;
  if (!value.startsWith("/")) return null;
  if (value.startsWith("//")) return null;
  if (/[\u0000- \u007f\\]/.test(value)) return null;
  return value;
}

/** Build `/login?next=...` keeping a safe `next`. */
export function withSafeNext(loginPath: string, next: string | null | undefined): string {
  const safe = sanitizeNextPath(next);
  if (!safe || safe === loginPath) return loginPath;
  return `${loginPath}?next=${encodeURIComponent(safe)}`;
}
