import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/**
 * A styled native <select>: accessible, no JS, works everywhere.
 * (shadcn's `Select` is richer; add it with `npx shadcn add select` if you need search or icons.)
 */
export function SelectField({ className, ...props }: ComponentProps<"select">) {
  return (
    <select
      className={cn(
        "h-9 rounded-md border border-input bg-background px-3 text-sm shadow-xs outline-none",
        "focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}
