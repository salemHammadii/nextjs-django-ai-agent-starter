"use client";

import { CopilotKit } from "@copilotkit/react-core/v2";
import "@copilotkit/react-core/v2/styles.css";
import type { ReactNode } from "react";

import "../theme.css";
import type { AssistantConfig } from "../config";

/**
 * Mount ONCE, high in the tree (the layout of the signed-in pages).
 *
 * - `enableInspector={false}`: otherwise the SDK shows its floating inspector
 *   on localhost.
 * - `showDevConsole={false}`: otherwise the SDK shows its own error banners
 *   (stack traces) on localhost; failures are rendered by the chat itself.
 * - `messageFilter`: only the LAST message is sent to the server. The agent's
 *   memory lives server-side (its checkpointer, keyed by thread id): resending
 *   the whole history on every turn would duplicate messages.
 */
export function AssistantProvider({ config, children }: { config: AssistantConfig; children: ReactNode }) {
  return (
    <CopilotKit
      runtimeUrl={config.runtimeUrl}
      agentId={config.agentId ?? "default"}
      messageFilter={(messages) => messages.slice(-1)}
      enableInspector={false}
      showDevConsole={false}
      useSingleEndpoint={false}
    >
      {children}
    </CopilotKit>
  );
}
