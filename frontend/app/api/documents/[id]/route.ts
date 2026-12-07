import type { NextRequest } from "next/server";

import { jsonError, passthroughJson } from "@/lib/bff";
import { serverDjangoFetch } from "@/lib/server-fetch";

type Context = { params: Promise<{ id: string }> };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Only a UUID may reach the Django path: never interpolate a raw segment. */
async function documentPath(context: Context): Promise<string | null> {
  const { id } = await context.params;
  return UUID.test(id) ? `/api/v1/documents/${id}` : null;
}

export async function GET(_request: Request, context: Context) {
  const path = await documentPath(context);
  if (!path) return jsonError("Document not found.", "not_found", 404);
  return passthroughJson(await serverDjangoFetch(path));
}

/**
 * DELETE /api/documents/<id>[?provisional=1]. The flag is forwarded on purpose:
 * it is the safe "abandon" of an upload (Django then only deletes a still
 * provisional document of the caller). Any other query parameter is dropped.
 */
export async function DELETE(request: NextRequest, context: Context) {
  const path = await documentPath(context);
  if (!path) return jsonError("Document not found.", "not_found", 404);
  const provisional = request.nextUrl.searchParams.get("provisional") === "1" ? "?provisional=1" : "";
  return passthroughJson(await serverDjangoFetch(`${path}${provisional}`, { method: "DELETE" }));
}
