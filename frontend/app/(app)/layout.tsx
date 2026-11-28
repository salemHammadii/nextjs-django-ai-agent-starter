import { cookies } from "next/headers";
import type { ReactNode } from "react";

import { AppShell } from "@/components/app-shell";
import { SessionKeeper } from "@/components/session-keeper";
import { TooltipProvider } from "@/components/ui/tooltip";
import { assistantConfig } from "@/config/assistant";
import { AssistantProvider } from "@/features/assistant";

/** Layout of every signed-in page: sidebar + top bar, session renewal and the assistant provider. */
export default async function AppLayout({ children }: { children: ReactNode }) {
  // The sidebar remembers its state in a cookie so the first paint already matches it.
  const defaultOpen = (await cookies()).get("sidebar_state")?.value !== "false";

  return (
    <TooltipProvider>
      <AssistantProvider config={assistantConfig}>
        <SessionKeeper />
        <AppShell defaultOpen={defaultOpen}>{children}</AppShell>
      </AssistantProvider>
    </TooltipProvider>
  );
}
