"use client";

import { useState, type ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { Header } from "@/components/header";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";

/**
 * The frame of every signed-in page: sidebar on the left, top bar with the global
 * search, and the page below. The page area never scrolls itself: each page owns its
 * scroll (a list scrolls, the chat keeps its composer pinned at the bottom).
 */
export function AppShell({ children, defaultOpen = true }: { children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <SidebarProvider defaultOpen={defaultOpen} open={open} onOpenChange={setOpen}>
      <AppSidebar />
      {/* Cancels the "inset" card (margin, radius, shadow): the top bar spans the whole width. */}
      <SidebarInset className="flex h-svh min-w-0 flex-col overflow-hidden md:peer-data-[variant=inset]:m-0 md:peer-data-[variant=inset]:rounded-none md:peer-data-[variant=inset]:shadow-none md:peer-data-[variant=inset]:peer-data-[state=collapsed]:ml-0">
        <Header />
        <div className="min-h-0 flex-1 overflow-hidden">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  );
}
