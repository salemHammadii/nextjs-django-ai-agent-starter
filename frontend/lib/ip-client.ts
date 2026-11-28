/**
 * Real browser IP, forwarded to Django in `X-Client-IP`.
 *
 * `X-Forwarded-For` is written by the CLIENT unless a trusted reverse proxy
 * rewrites it: Next.js only fills it when absent, it never overwrites it. The
 * first element is therefore chosen by the attacker, and trusting it would let
 * them bypass the login throttle.
 *
 * Rule: `TRUSTED_PROXY_HOPS` = number of trusted reverse proxies in front of
 * Next.js (nginx, a load balancer...), each APPENDING the address it sees to
 * `X-Forwarded-For`. The browser IP is then the element `TRUSTED_PROXY_HOPS`
 * positions from the end. At 0 (default) the IP is unknown: nothing is sent
 * rather than a forged value, and Django relies on its per-account throttle.
 */

const IPV4 = /^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}$/;
const IPV6 = /^[0-9a-fA-F:.]{2,45}$/;

function isIp(value: string): boolean {
  return IPV4.test(value) || (value.includes(":") && IPV6.test(value));
}

export function trustedProxyHops(): number {
  const raw = Number.parseInt(process.env.TRUSTED_PROXY_HOPS ?? "0", 10);
  return Number.isFinite(raw) && raw > 0 ? raw : 0;
}

/** Browser IP from `X-Forwarded-For`, or `""` if it cannot be trusted. */
export function clientIpFrom(xForwardedFor: string | null, hops = trustedProxyHops()): string {
  if (hops <= 0 || !xForwardedFor) return "";
  const chain = xForwardedFor
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
  const candidate = chain[chain.length - hops] ?? "";
  return isIp(candidate) ? candidate : "";
}
