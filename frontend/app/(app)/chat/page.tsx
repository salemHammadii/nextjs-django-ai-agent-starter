"use client";

import { assistantConfig } from "@/config/assistant";
import { AssistantChat } from "@/features/assistant";
import { recoverFromAuthError } from "@/lib/session-client";

/** Full-page chat: the whole page comes from the reusable assistant module. */
export default function ChatPage() {
  return <AssistantChat config={assistantConfig} onError={() => void recoverFromAuthError("/chat")} />;
}
