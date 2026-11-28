import { passthroughJson } from "@/lib/bff";
import { serverDjangoFetch } from "@/lib/server-fetch";

/** BFF me: the current user, with transparent session renewal. */
export async function GET() {
  return passthroughJson(await serverDjangoFetch("/api/v1/auth/me"));
}
