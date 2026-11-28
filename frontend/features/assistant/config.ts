import type { CopilotChatLabels } from "@copilotkit/react-core/v2";

/**
 * Contract between the assistant module and the app hosting it.
 *
 * The module holds NO business knowledge: the assistant name, the first
 * suggestions and the routes all come from this config. Later exercises add
 * fields here (tool renderers, HITL cards, conversation list URL...).
 */
export type AssistantSuggestion = { title: string; message: string };

export type AssistantConfig = {
  /** Displayed name of the assistant. */
  name: string;
  /** Agent id in the CopilotKit runtime (must match `app/api/copilotkit`). */
  agentId?: string;
  /** CopilotKit runtime route (the BFF), e.g. `/api/copilotkit`. */
  runtimeUrl: string;
  labels?: Partial<CopilotChatLabels>;
  /** Proposals shown on the empty conversation. */
  suggestions?: AssistantSuggestion[];
};
