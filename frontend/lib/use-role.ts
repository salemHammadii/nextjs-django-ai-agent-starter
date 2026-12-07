"use client";

/**
 * The current user's role, read once from `/api/auth/me` and cached for the
 * whole session of the page. UI only: it hides actions a reader may not use,
 * Django still enforces every rule.
 */
import { useEffect, useState } from "react";

import { apiJson } from "@/lib/api-fetch";

export type Role = "admin" | "reader";

export type Me = { username?: string; role?: Role; display_name?: string; email?: string | null };

let cached: Promise<Me | null> | null = null;

/** Shared, cached read of the current user. A failed read is not cached (it can be retried). */
export function loadMe(): Promise<Me | null> {
  cached ??= apiJson<Me>("/api/auth/me").then((result) => {
    if (!result.ok) cached = null;
    return result.ok ? result.data : null;
  });
  return cached;
}

/** For tests and after sign-out. */
export function resetMeCache(): void {
  cached = null;
}

/** Anything unknown is treated as a reader: the safe default for the UI. */
export const isAdminRole = (role: string | undefined | null): boolean => role === "admin";

export function useRole(): { role: Role | null; isAdmin: boolean; isLoading: boolean } {
  const [state, setState] = useState<{ role: Role | null; isLoading: boolean }>({ role: null, isLoading: true });

  useEffect(() => {
    let active = true;
    void loadMe().then((me) => active && setState({ role: me?.role ?? null, isLoading: false }));
    return () => {
      active = false;
    };
  }, []);

  return { ...state, isAdmin: isAdminRole(state.role) };
}
