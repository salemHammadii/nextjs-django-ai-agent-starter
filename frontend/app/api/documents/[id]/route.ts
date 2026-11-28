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

export async function DELETE(_request: Request, context: Context) {
  const path = await documentPath(context);
  if (!path) return jsonError("Document not found.", "not_found", 404);
  return passthroughJson(await serverDjangoFetch(path, { method: "DELETE" }));
}
