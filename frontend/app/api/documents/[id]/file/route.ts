import type { NextRequest } from "next/server";

import { jsonError, passthroughJson } from "@/lib/bff";
import { serverDjangoFetch } from "@/lib/server-fetch";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** GET /api/documents/<id>/file?disposition=inline|attachment : the bytes, streamed. */
export async function GET(request: NextRequest, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!UUID.test(id)) return jsonError("Document not found.", "not_found", 404);

  const disposition = request.nextUrl.searchParams.get("disposition") === "inline" ? "?disposition=inline" : "";
  const res = await serverDjangoFetch(`/api/v1/documents/${id}/file${disposition}`);
  if (!res.ok) return passthroughJson(res);

  // Stream the body; copy only the headers that matter. A user file is never
  // interpreted differently from the type Django declared.
  const headers = new Headers();
  for (const name of ["content-type", "content-disposition", "content-length", "content-security-policy"]) {
    const value = res.headers.get(name);
    if (value) headers.set(name, value);
  }
  headers.set("X-Content-Type-Options", "nosniff");
  // The CSP (`sandbox` for everything but PDFs) is Django's: it is copied above.
  // The file may only be framed by our own pages (next.config.ts skips this path).
  headers.set("X-Frame-Options", "SAMEORIGIN");
  headers.set("Cache-Control", "private, no-store");
  return new Response(res.body, { status: 200, headers });
}
