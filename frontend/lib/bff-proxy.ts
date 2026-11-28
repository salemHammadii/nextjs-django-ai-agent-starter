/**
 * Generic JSON proxy BFF -> Django for the business apps (library, tasks, ...).
 *
 * Adding an app of your own is ONE file:
 *
 *   // app/api/orders/[...path]/route.ts
 *   import { makeProxyHandlers } from "@/lib/bff-proxy";
 *   const handlers = makeProxyHandlers("orders");
 *   export const GET = handlers.GET; export const POST = handlers.POST;
 *   export const PATCH = handlers.PATCH; export const DELETE = handlers.DELETE;
 *
 * and `/api/orders/<anything>` reaches Django's `/api/v1/orders/<anything>`
 * with the session cookie turned into a Bearer token (and renewed on 401).
 *
 * Safety: the browser only chooses path SEGMENTS, and each one must be a plain
 * slug or id. No `..`, no `/`, no encoded tricks: the upstream path can never
 * leave `/api/v1/<prefix>/`.
 */
import type { NextRequest } from "next/server";

import { MAX_JSON_BODY_BYTES, assertBodyWithinLimit, jsonError, passthroughJson } from "@/lib/bff";
import { serverDjangoFetch } from "@/lib/server-fetch";

const SEGMENT = /^[A-Za-z0-9_-]+$/;

type Context = { params: Promise<{ path: string[] }> };

export function upstreamPath(prefix: string, segments: string[], search: string): string | null {
  if (segments.length === 0 || !segments.every((segment) => SEGMENT.test(segment))) return null;
  return `/api/v1/${prefix}/${segments.join("/")}${search}`;
}

async function forward(prefix: string, method: string, request: NextRequest, context: Context) {
  const { path } = await context.params;
  const target = upstreamPath(prefix, path ?? [], request.nextUrl.search);
  if (!target) return jsonError("Not found.", "not_found", 404);

  let body: string | undefined;
  if (method !== "GET") {
    const tooLarge = assertBodyWithinLimit(request, MAX_JSON_BODY_BYTES);
    if (tooLarge) return tooLarge;
    const raw = await request.text();
    if (raw.length > MAX_JSON_BODY_BYTES) return jsonError("Request too large.", "payload_too_large", 413);
    if (raw) {
      try {
        JSON.parse(raw);
      } catch {
        return jsonError("Invalid JSON body.", "invalid_payload", 400);
      }
      body = raw;
    }
  }

  return passthroughJson(
    await serverDjangoFetch(target, {
      method,
      body,
      headers: body ? { "Content-Type": "application/json" } : undefined,
    }),
  );
}

export function makeProxyHandlers(prefix: string) {
  return {
    GET: (request: NextRequest, context: Context) => forward(prefix, "GET", request, context),
    POST: (request: NextRequest, context: Context) => forward(prefix, "POST", request, context),
    PATCH: (request: NextRequest, context: Context) => forward(prefix, "PATCH", request, context),
    DELETE: (request: NextRequest, context: Context) => forward(prefix, "DELETE", request, context),
  };
}
