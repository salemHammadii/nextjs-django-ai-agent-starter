import type { NextRequest } from "next/server";

import { assertBodyWithinLimit, jsonError, passthroughJson } from "@/lib/bff";
import { serverDjangoFetch } from "@/lib/server-fetch";

/** Upload cap at the BFF door; Django enforces its own (DOCUMENT_MAX_UPLOAD_BYTES). */
const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;

/** GET /api/documents?q=... : the list, or the search results. */
export async function GET(request: NextRequest) {
  return passthroughJson(await serverDjangoFetch(`/api/v1/documents${request.nextUrl.search}`));
}

/** POST /api/documents: multipart upload, relayed as is. */
export async function POST(request: NextRequest) {
  const tooLarge = assertBodyWithinLimit(request, MAX_UPLOAD_BYTES);
  if (tooLarge) return tooLarge;

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return jsonError("Invalid upload.", "invalid_payload", 400);
  }
  // No Content-Type here: fetch sets the multipart boundary itself.
  return passthroughJson(await serverDjangoFetch("/api/v1/documents", { method: "POST", body: form }));
}
