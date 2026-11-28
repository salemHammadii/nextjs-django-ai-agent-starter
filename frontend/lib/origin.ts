/**
 * CSRF protection for the BFF Route Handlers (`/api/*`).
 *
 * Session cookies are `SameSite=Lax`. Lax blocks a POST coming from another
 * SITE, but a site is a registrable domain: every `*.example.com` is
 * "same-site", so a compromised sub-domain could call the BFF with the victim's
 * cookies. Server Actions already check `Origin` (Next.js), Route Handlers do
 * not: we do it here.
 *
 * Rule, for every method that writes (POST, PUT, PATCH, DELETE):
 * - `Sec-Fetch-Site` present and not `same-origin` / `none` -> refuse;
 * - `Origin` present whose host is neither `Host`, nor `X-Forwarded-Host`, nor
 *   a host of `ALLOWED_ORIGINS` (comma separated, for a reverse proxy that
 *   rewrites `Host`) -> refuse.
 *
 * Both headers are set by the browser and cannot be forged by a web page.
 */

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

type Headers = { get(name: string): string | null };

function hostOf(url: string): string | null {
  try {
    return new URL(url).host.toLowerCase();
  } catch {
    return null;
  }
}

function allowedHosts(headers: Headers): Set<string> {
  const hosts = new Set<string>();
  for (const value of [headers.get("host"), headers.get("x-forwarded-host")]) {
    const first = value?.split(",")[0]?.trim().toLowerCase();
    if (first) hosts.add(first);
  }
  for (const origin of (process.env.ALLOWED_ORIGINS ?? "").split(",")) {
    const host = origin.trim() ? hostOf(origin.trim()) : null;
    if (host) hosts.add(host);
  }
  return hosts;
}

/** `true` if the request must be refused as cross-site. */
export function isCrossSiteRequest(method: string, headers: Headers): boolean {
  if (SAFE_METHODS.has(method.toUpperCase())) return false;

  const site = headers.get("sec-fetch-site")?.toLowerCase();
  if (site && site !== "same-origin" && site !== "none") return true;

  const origin = headers.get("origin");
  if (!origin) return false; // non-browser client: no CSRF possible
  const host = origin === "null" ? null : hostOf(origin);
  return host === null || !allowedHosts(headers).has(host);
}
