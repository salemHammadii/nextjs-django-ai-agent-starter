"use client"

import * as React from "react"
import { Toaster as Sonner, ToasterProps } from "sonner"

import { useTheme } from "next-themes"

/**
 * Sonner: the global toaster, mounted once in `app/layout.tsx` (inside the
 * ThemeProvider). The theme follows `next-themes` and the colours align with the
 * popover/border tokens of the design system.
 */
const Toaster = ({ ...props }: ToasterProps) => {
  const { theme = "system" } = useTheme()

  return (
    <Sonner
      theme={theme as ToasterProps["theme"]}
      className="toaster group"
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
