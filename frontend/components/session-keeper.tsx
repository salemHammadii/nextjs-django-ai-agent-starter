"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

import { ensureFreshSession, redirectToLogin } from "@/lib/session-client";

/**
 * Renews the session proactively (on mount, on focus, when the tab becomes
 * visible) so the access token never expires under the user's hands. Renders
 * nothing.
 */
export function SessionKeeper() {
  const pathname = usePathname();

  useEffect(() => {
    let cancelled = false;

    const refreshIfNeeded = async () => {
      if (cancelled || document.visibilityState === "hidden") return;
      const health = await ensureFreshSession();
      if (!cancelled && health === "expired") redirectToLogin(pathname + window.location.search);
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") void refreshIfNeeded();
    };

    void refreshIfNeeded();
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("focus", onVisibility);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("focus", onVisibility);
    };
  }, [pathname]);

  return null;
}
