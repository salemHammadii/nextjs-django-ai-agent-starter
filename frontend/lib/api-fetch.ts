/**
 * apiJson: call the BFF from the browser, in one single shape.
 *
 * Replaces the block copied everywhere:
 *   const res = await fetch(...); const data = await res.json().catch(() => null);
 *   if (!res.ok) setError(data?.error ?? "...");
 *
 * Contract: NEVER throws (except an AbortSignal cancellation, left to bubble up).
 * The result is a discriminated union: test `ok`, no try/catch, no JSON.parse.
 *
 * - network failure -> `{ ok: false, status: 0, message }`;
 * - the proxy answering the /login page with a 200 (dead session) -> redirect to
 *   sign-in and a silent `{ ok: false, status: 401 }`;
 * - 204 / empty body -> `data: null`;
 * - HTTP failure -> `message` = `error` (BFF/Django envelope), else `detail`,
 *   else `fallback`.
 */
import { redirectToLogin } from "@/lib/session-client";

export type ApiResult<T> =
  | { ok: true; status: number; data: T }
  | {
      ok: false;
      status: number;
      message: string;
      /** Raw JSON error body (fields in error, code...), if any. */
      body: unknown;
      /** A session redirect is in progress: display nothing. */
      silent: boolean;
    };

export type ApiOptions = Omit<RequestInit, "body"> & {
  /** Object serialised as JSON (+ `Content-Type`). For FormData use `body`. */
  json?: unknown;
  body?: BodyInit | null;
  /** Message shown when the server provides none. */
  fallback?: string;
};

const NETWORK_MESSAGE = "Server unreachable. Try again in a moment.";

function messageFrom(body: unknown): string | null {
  if (typeof body !== "object" || body === null) return null;
  const { error, detail } = body as { error?: unknown; detail?: unknown };
  if (typeof error === "string" && error) return error;
  if (typeof detail === "string" && detail) return detail;
  return null;
}

export async function apiJson<T = unknown>(
  url: string,
  { json, fallback = "Operation failed.", headers, ...init }: ApiOptions = {},
): Promise<ApiResult<T>> {
  const requestHeaders = new Headers(headers);
  if (json !== undefined) requestHeaders.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: requestHeaders,
      body: json !== undefined ? JSON.stringify(json) : init.body,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    return { ok: false, status: 0, message: NETWORK_MESSAGE, body: null, silent: false };
  }

  const isJson = (res.headers.get("content-type") ?? "").includes("application/json");

  // A 200 HTML means the proxy returned /login (expired session), not an API answer.
  if (res.ok && res.status !== 204 && !isJson) {
    redirectToLogin();
    return { ok: false, status: 401, message: "Session expired.", body: null, silent: true };
  }

  const body: unknown = isJson ? await res.json().catch(() => null) : null;
  if (res.ok) return { ok: true, status: res.status, data: body as T };

  return { ok: false, status: res.status, message: messageFrom(body) ?? fallback, body, silent: false };
}
