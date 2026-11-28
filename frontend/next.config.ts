import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Add the LAN IP you browse from if you open the dev server from another
  // machine (a restart of `next dev` is required).
  allowedDevOrigins: (process.env.ALLOWED_DEV_ORIGINS ?? "127.0.0.1")
    .split(",")
    .map((origin) => origin.trim())
    .filter(Boolean),
  // Security headers on every response. The CSP is deliberately minimal (no
  // `script-src`): it forbids framing by a third-party site, plugins and
  // <base>/<form> hijacking without breaking Next's and CopilotKit's scripts.
  // A strict script CSP needs nonces (do it with the HTTPS production setup).
  async headers() {
    return [
      {
        // Not on document files: their own CSP (`sandbox`, set by Django) must win.
        source: "/((?!api/documents/).*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), geolocation=(), payment=(), usb=()" },
          {
            key: "Content-Security-Policy",
            value: "frame-ancestors 'self'; base-uri 'self'; form-action 'self'; object-src 'none'",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
