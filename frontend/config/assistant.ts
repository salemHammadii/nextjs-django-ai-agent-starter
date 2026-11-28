import type { AssistantConfig } from "@/features/assistant";

import { PRODUCT } from "./product";

/** The assistant of THIS app. Change names, labels and suggestions here. */
export const assistantConfig: AssistantConfig = {
  name: PRODUCT.assistantName,
  runtimeUrl: "/api/copilotkit",
  labels: {
    welcomeMessageText: "Hi! How can I help you today?",
    chatInputPlaceholder: "Type your message...",
  },
  suggestions: [
    { title: "What can you do?", message: "What can you do for me right now?" },
    { title: "Explain this project", message: "Explain in simple terms how an AI agent works." },
  ],
};
