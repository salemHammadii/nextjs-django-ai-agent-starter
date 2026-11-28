/**
 * Central server helper: Django + session renewal.
 *
 * Three entry points, on purpose:
 *
 * 1. `serverDjangoFetch()`: **Route Handlers / Server Actions only**. May write
 *    cookies, so it can renew the session: 401 -> refresh rotation -> replay.
 * 2. `djangoFetchReadOnly()`: **Server Components and SSE streams**. NEVER
 *    rotates. Rotating during a render (or a stream that may be cancelled) makes
 *    Django blacklist the old refresh token while the browser never receives the
 *    new pair -> dead session until the next manual sign-in.
 * 3. `publicDjangoFetch()`: **auth routes** (login, 2FA). No session at all.
 *
 * Rotation is deduplicated per refresh token (`rotating`): two concurrent
 * requests must not consume the same refresh token twice.
 */
import "server-only";

import { cookies, headers } from "next/headers";

import { isAbortError, upstreamUnavailable } from "@/lib/bff";
import { clientIpFrom } from "@/lib/ip-client";
import { ACCESS_TTL_SECONDS, AUTH_EXPIRED_CODE, REFRESH_TTL_SECONDS } from "@/lib/jwt-claims";

const DJANGO_URL = process.env.DJANGO_URL;

/** How long a consumed refresh token is still considered "being rotated". */
const REFRESH_GRACE_MS = 5000;
/** The BFF never waits more than this for Django. */
const UPSTREAM_TIMEOUT_MS = 15_000;

type TokenPair = { access: string; refresh?: string };
type RotateOutcome = TokenPair | "unreachable" | "rejected";
const rotating = new Map<string, Promise<RotateOutcome>>();

async function cookieBase() {
  // Same source of truth as lib/auth-cookies.ts: COOKIE_SECURE forces, else HTTPS
  // is detected per request (a plain-HTTP intranet must keep a session).
  const forced = (process.env.COOKIE_SECURE ?? "").toLowerCase();
  const secure =
    forced === "true"
      ? true
      : forced === "false"
        ? false
        : (await headers()).get("x-forwarded-proto")?.split(",")[0]?.trim().toLowerCase() === "https";
  return { httpOnly: true as const, secure, sameSite: "lax" as const, path: "/" as const };
}

async function readCookie(name: "access" | "refresh"): Promise<string | undefined> {
  return (await cookies()).get(name)?.value;
}

async function persistSession(pair: TokenPair): Promise<void> {
  const store = await cookies();
  const base = await cookieBase();
  store.set("access", pair.access, { ...base, maxAge: ACCESS_TTL_SECONDS });
  if (pair.refresh) store.set("refresh", pair.refresh, { ...base, maxAge: REFRESH_TTL_SECONDS });
}

async function clearSessionCookies(): Promise<void> {
  const store = await cookies();
  store.delete("access");
  store.delete("refresh");
}

/** Normalised 401, instead of Django's mute one. */
function authExpiredResponse(): Response {
  return new Response(JSON.stringify({ error: "Session expired. Sign in again.", code: AUTH_EXPIRED_CODE }), {
    status: 401,
    headers: { "Content-Type": "application/json" },
  });
}

export type RenewResult =
  | { status: "renewed"; pair: TokenPair }
  /** Django unreachable: the session may still be valid, purge NOTHING. */
  | { status: "unreachable" }
  /** Django answered 401/403: the refresh token is dead -> purge + sign in again. */
  | { status: "rejected" }
  /** No refresh cookie. */
  | { status: "absent" };

/** ONE rotation per refresh token (deduplicated + windowed). Writes no cookie. */
async function rotateOnce(refresh: string): Promise<RotateOutcome> {
  const running = rotating.get(refresh);
  if (running) return running;

  const task = (async (): Promise<RotateOutcome> => {
    let res: Response;
    try {
      res = await fetch(`${DJANGO_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
        cache: "no-store",
        signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      });
    } catch {
      return "unreachable"; // network/DNS/timeout: NOT a revocation
    }
    if (res.status === 401 || res.status === 403) return "rejected";
    if (!res.ok) return "unreachable";
    const data = (await res.json().catch(() => null)) as { access?: string; refresh?: string } | null;
    if (!data?.access) return "rejected";
    return { access: data.access, refresh: data.refresh };
  })();

  rotating.set(refresh, task);
  const forget = () => rotating.delete(refresh);
  void task.then(() => setTimeout(forget, REFRESH_GRACE_MS), forget);
  return task;
}

/**
 * Renew the session and write the cookies. Route Handlers / Server Actions only.
 *
 * Cookies are purged ONLY when Django refuses the token (`rejected`). If Django
 * is unreachable the session is kept: purging would sign everyone out on a
 * simple backend restart.
 */
export async function renewSession(): Promise<RenewResult> {
  const refresh = await readCookie("refresh");
  if (!refresh) return { status: "absent" };

  const pair = await rotateOnce(refresh);
  if (pair === "unreachable") return { status: "unreachable" };
  if (pair === "rejected") {
    await clearSessionCookies();
    return { status: "rejected" };
  }
  await persistSession(pair);
  return { status: "renewed", pair };
}

function buildFetch(path: string, init: RequestInit, token?: string) {
  return fetch(`${DJANGO_URL}${path}`, {
    ...init,
    headers: {
      ...(init.headers as Record<string, string> | undefined),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    cache: "no-store",
  });
}

/** A network failure becomes a 503, never an exception (an AbortError is re-thrown). */
async function safeFetch(path: string, init: RequestInit, token?: string): Promise<Response> {
  try {
    return await buildFetch(path, init, token);
  } catch (err) {
    if (isAbortError(err)) throw err;
    return upstreamUnavailable();
  }
}

/** Django fetch with automatic session renewal. Route Handlers / Server Actions only. */
export async function serverDjangoFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const h = await headers();
  // Never the first X-Forwarded-For element (chosen by the browser): see lib/ip-client.ts.
  const clientIp = clientIpFrom(h.get("x-forwarded-for"));
  const clientUa = h.get("user-agent") ?? "";

  const augmented: RequestInit = {
    ...init,
    headers: {
      ...(init.headers as Record<string, string> | undefined),
      ...(clientIp ? { "X-Client-IP": clientIp } : {}),
      ...(clientUa ? { "X-Client-User-Agent": clientUa } : {}),
    },
  };

  const res = await safeFetch(path, augmented, await readCookie("access"));
  if (res.status !== 401) return res;

  const renewed = await renewSession();
  if (renewed.status === "renewed") return safeFetch(path, augmented, renewed.pair.access);
  if (renewed.status === "unreachable" || renewed.status === "absent") return upstreamUnavailable();
  return authExpiredResponse();
}

/** Django fetch WITHOUT touching the session: Server Components and SSE streams. */
export async function djangoFetchReadOnly(path: string, init: RequestInit = {}): Promise<Response> {
  return safeFetch(path, init, await readCookie("access"));
}

/**
 * Django fetch for PUBLIC auth routes (login, 2FA). Never touches cookies; the
 * Route Handler decides what to set. It factors out what every public route ends
 * up duplicating: the real client IP in `X-Client-IP` (Django only sees the BFF
 * otherwise, which breaks both the audit and the throttles), a timeout, and the
 * conversion of a network failure into a 503.
 */
export async function publicDjangoFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const h = await headers();
  const clientIp = clientIpFrom(h.get("x-forwarded-for"));
  const clientUa = h.get("user-agent") ?? "";
  const finalHeaders: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
    ...(clientIp ? { "X-Client-IP": clientIp } : {}),
    ...(clientUa ? { "X-Client-User-Agent": clientUa } : {}),
  };
  if (init.body && !finalHeaders["Content-Type"]) finalHeaders["Content-Type"] = "application/json";

  const signals = [AbortSignal.timeout(UPSTREAM_TIMEOUT_MS)];
  if (init.signal) signals.push(init.signal);

  try {
    return await fetch(`${DJANGO_URL}${path}`, {
      ...init,
      headers: finalHeaders,
      cache: "no-store",
      signal: AbortSignal.any(signals),
    });
  } catch (err) {
    if (isAbortError(err)) throw err;
    return upstreamUnavailable();
  }
}
