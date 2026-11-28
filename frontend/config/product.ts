/**
 * Branding in ONE place: rename the product here (and in the backend
 * `PRODUCT_NAME` / agent-service `PRODUCT_NAME`) to make it yours.
 */
export const PRODUCT = {
  name: process.env.NEXT_PUBLIC_PRODUCT_NAME ?? "Next.js Django AI Agent Starter",
  assistantName: process.env.NEXT_PUBLIC_ASSISTANT_NAME ?? "Starter Assistant",
  description: "Open source starter to build AI agents on top of a Django app.",
} as const;
