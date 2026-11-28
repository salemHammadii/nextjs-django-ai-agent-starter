import type { NextRequest } from "next/server";

import { createAssistantRuntime } from "@/features/assistant/server";
import { AUTH_EXPIRED_CODE, decodeJwtClaims, isTokenExpired } from "@/lib/jwt-claims";
import { djangoFetchReadOnly } from "@/lib/server-fetch";

/**
 * CopilotKit runtime route. The assistant module provides the runtime; this file
 * only plugs it into Django (authentication + AG-UI gateway).
 */
const AGUI_URL = `${process.env.DJANGO_URL}/api/v1/chat/agui`;

/** `djangoFetchReadOnly` prefixes `DJANGO_URL` itself: give it the relative path. */
function relativePath(url: string): string {
  const parsed = new URL(url, AGUI_URL);
  return `${parsed.pathname}${parsed.search}`;
}

function readCookie(request: Request, name: string): string | undefined {
  return (request.headers.get("cookie") ?? "")
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`))
    ?.substring(name.length + 1);
}

const handler = createAssistantRuntime({
  basePath: "/api/copilotkit",
  agentUrl: AGUI_URL,
  // No cookie rotation during a stream: the Bearer comes from the `access`
  // cookie and a 401 is relayed as is (see lib/server-fetch.ts).
  fetchAgent: (url, init) => djangoFetchReadOnly(relativePath(url), { ...init, method: init?.method ?? "POST" }),
  // The user id comes from the (Django-signed) access token: threads are scoped to it.
  identifyUser: (request) => {
    const userId = decodeJwtClaims(readCookie(request, "access"))?.user_id;
    // `onRequest` already refused a missing/expired token; "anonymous" is never reached.
    const id = String(userId ?? "anonymous");
    return { id, name: id };
  },
  // Optimistic check (present and not expired); Django verifies the signature.
  onRequest: (request) => {
    const access = readCookie(request, "access");
    if (!access || isTokenExpired(access)) {
      throw new Response(JSON.stringify({ error: "Session expired. Sign in again.", code: AUTH_EXPIRED_CODE }), {
        status: 401,
        headers: { "content-type": "application/json" },
      });
    }
  },
});

export const GET = (req: NextRequest) => handler(req);
export const POST = (req: NextRequest) => handler(req);
export const PATCH = (req: NextRequest) => handler(req);
export const DELETE = (req: NextRequest) => handler(req);
