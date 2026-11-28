/**
 * Session handling on the CLIENT side.
 *
 * Tokens live in httpOnly cookies (invisible to JS): we only remember an expiry
 * timestamp in `sessionStorage`, a non-sensitive value. It lets us renew BEFORE
 * the access token expires (hence before any 401) and know what to do when a
 * request fails anyway.
 */
import { withSafeNext } from "@/lib/jwt-claims";

const STORAGE_KEY = "starter.session.exp";
/** Renew 90 s before the real expiry. */
const SKEW_MS = 90_000;

export type SessionHealth = "fresh" | "renewed" | "expired" | "unknown";

function storage(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

/** Remember when the current access token expires. */
export function markSessionFresh(expiresInSeconds: number): void {
  storage()?.setItem(STORAGE_KEY, String(Date.now() + expiresInSeconds * 1000));
}

export function clearSessionMark(): void {
  storage()?.removeItem(STORAGE_KEY);
}

/** `true` if the access token is expired or about to be (unknown = check). */
export function isSessionStale(): boolean {
  const raw = storage()?.getItem(STORAGE_KEY);
  const expiry = raw ? Number(raw) : NaN;
  if (!Number.isFinite(expiry)) return true;
  return expiry - SKEW_MS <= Date.now();
}

/**
 * Renew the session when needed.
 * - `fresh`:   access token still valid, no request;
 * - `renewed`: new pair obtained, cookies set;
 * - `expired`: refresh is dead -> cookies purged, the user must sign in again.
 *
 * `force = true` ignores the local marker: use it after a 401, because the
 * session may have been invalidated server-side while the local one looked fine.
 */
export async function ensureFreshSession(force = false): Promise<SessionHealth> {
  if (!force && !isSessionStale()) return "fresh";
  try {
    const res = await fetch("/api/auth/refresh", { method: "POST", cache: "no-store", credentials: "same-origin" });
    if (res.ok) {
      const data = (await res.json().catch(() => null)) as { expiresIn?: number } | null;
      markSessionFresh(data?.expiresIn ?? 900);
      return "renewed";
    }
    clearSessionMark();
    return res.status === 401 ? "expired" : "unknown";
  } catch {
    return "unknown";
  }
}

/** Clean redirect to the sign-in page, keeping the destination. */
export function redirectToLogin(next?: string): void {
  if (typeof window === "undefined") return;
  window.location.assign(withSafeNext("/login", next ?? window.location.pathname + window.location.search));
}

/** Call on a chat error: dead session -> sign out; otherwise renew so the user can resend. */
export async function recoverFromAuthError(next?: string): Promise<SessionHealth> {
  const health = await ensureFreshSession(true);
  if (health === "expired") redirectToLogin(next);
  return health;
}
