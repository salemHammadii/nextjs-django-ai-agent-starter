import "server-only";

import { HttpAgent } from "@ag-ui/client";
import { CopilotRuntime, createCopilotRuntimeHandler } from "@copilotkit/runtime/v2";

export type AssistantRuntimeOptions = {
  /** Prefix of the runtime routes, e.g. `/api/copilotkit`. */
  basePath: string;
  /** AG-UI URL of the backend gateway (Django `/api/v1/chat/agui`). */
  agentUrl: string;
  /**
   * `fetch` to the gateway: this is where the host authenticates the user
   * (Bearer token, cookies...).
   */
  fetchAgent: (url: string, init?: RequestInit) => Promise<Response>;
  /**
   * Who is calling. CopilotKit scopes thread listing/clearing to this identity,
   * so one user never sees another user's threads.
   */
  identifyUser: (request: Request) => { id: string; name: string };
  /** Auth check before every route (throw a `Response` to refuse). */
  onRequest?: (request: Request) => void | Promise<void>;
  agentId?: string;
};

/**
 * CopilotKit runtime of the assistant (the BFF): ONE HTTP agent pointing at the
 * backend gateway. The browser talks to this runtime, the runtime talks to
 * Django, Django talks to agent-service. Nothing else.
 *
 * The runtime keeps its own thread history in memory (default runner). That is
 * enough for a single session; exercise 4 moves conversations to Django.
 */
export function createAssistantRuntime(options: AssistantRuntimeOptions) {
  const runtime = new CopilotRuntime({
    identifyUser: (request) => options.identifyUser(request),
    agents: {
      [options.agentId ?? "default"]: new HttpAgent({
        url: options.agentUrl,
        fetch: (url, init) => options.fetchAgent(url.toString(), init),
      }),
    },
  });

  const handler = createCopilotRuntimeHandler({
    runtime,
    basePath: options.basePath,
    hooks: {
      onRequest: async ({ request }) => {
        await options.onRequest?.(request);
      },
    },
  });

  return (request: Request) => handler(request);
}
