/**
 * Shared BFF helpers.
 *
 * Goal: a backend outage must NEVER be mistaken for an authentication error.
 * An un-caught `fetch failed` used to become a 500 HTML page, which the form
 * could not parse and displayed as "Invalid credentials". Here every upstream
 * failure becomes a **503 `upstream_unavailable`**, hence an honest message.
 */
import { NextResponse } from "next/server";

/** 1 MiB is plenty for JSON bodies (forms, filters, prompts). */
export const MAX_JSON_BODY_BYTES = 1 * 1024 * 1024;

export const UPSTREAM_UNAVAILABLE = "upstream_unavailable";
export const PAYLOAD_TOO_LARGE = "payload_too_large";
export const INVALID_PAYLOAD = "invalid_payload";

export const UPSTREAM_UNAVAILABLE_MESSAGE = "Server unavailable. Try again in a moment.";

export function isAbortError(err: unknown): boolean {
  return err instanceof Error && err.name === "AbortError";
}

/** BFF error envelope, aligned with Django's `{error, code, details}`. */
export function jsonError(error: string, code: string, status: number): NextResponse {
  return NextResponse.json({ error, code, details: null }, { status });
}

/** Django unreachable (connection refused, timeout, DNS) -> 503. */
export function upstreamUnavailable(): NextResponse {
  return jsonError(UPSTREAM_UNAVAILABLE_MESSAGE, UPSTREAM_UNAVAILABLE, 503);
}

/** Reject an oversized body BEFORE reading it (`Content-Length` first). */
export function assertBodyWithinLimit(request: Request, maxBytes: number): NextResponse | null {
  const declared = Number(request.headers.get("content-length") ?? "0");
  if (Number.isFinite(declared) && declared > maxBytes) {
    return jsonError(
      `Request too large (max ${Math.round(maxBytes / (1024 * 1024))} MB).`,
      PAYLOAD_TOO_LARGE,
      413,
    );
  }
  return null;
}

/** Relay a Django response as is (status kept). */
export async function passthroughJson(res: Response): Promise<NextResponse> {
  if (res.status === 204) return new NextResponse(null, { status: 204 });
  try {
    return NextResponse.json(await res.json(), { status: res.status });
  } catch {
    // Unreadable body: never return an HTML/empty error page, keep the {error, code} contract.
    return jsonError("Unreadable response from the server.", "upstream_invalid", res.status);
  }
}

/** Guarded JSON read: too big -> 413, unreadable -> 400. */
export async function readJsonBody<T>(
  request: Request,
  maxBytes: number = MAX_JSON_BODY_BYTES,
): Promise<{ ok: true; data: T } | { ok: false; response: NextResponse }> {
  const tooLarge = assertBodyWithinLimit(request, maxBytes);
  if (tooLarge) return { ok: false, response: tooLarge };
  const raw = await request.text();
  if (raw.length > maxBytes) {
    return { ok: false, response: jsonError("Request too large.", PAYLOAD_TOO_LARGE, 413) };
  }
  try {
    return { ok: true, data: JSON.parse(raw) as T };
  } catch {
    return { ok: false, response: jsonError("Invalid JSON body.", INVALID_PAYLOAD, 400) };
  }
}
