"""Real browser IP and User-Agent, as reported by the Next.js BFF.

Architecture: browser -> (reverse proxy) -> Next.js (BFF) -> Django. Django only
sees the BFF; the BFF forwards the browser's IP in `X-Client-IP`.

That header is only believed when it comes from an address of the BFF declared in
`BFF_TRUSTED_IPS` (default: loopback). A client calling Django directly cannot
choose its IP. The BFF itself only fills `X-Client-IP` when it can determine it
(`TRUSTED_PROXY_HOPS`, see `frontend/lib/ip-client.ts`): without a trusted reverse
proxy the IP is unknown and is `None`, never a value supplied by the browser.
"""
from __future__ import annotations

import ipaddress

from django.conf import settings


def _bff_networks() -> list:
    raw = getattr(settings, "BFF_TRUSTED_IPS", ["127.0.0.1", "::1"])
    if isinstance(raw, str):
        raw = raw.split(",")
    networks = []
    for value in raw:
        value = (value or "").strip()
        if value:
            try:
                networks.append(ipaddress.ip_network(value, strict=False))
            except ValueError:
                continue
    return networks


def comes_from_bff(request) -> bool:
    """Does the request come from a trusted BFF address?"""
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR") or "")
    except ValueError:
        return False
    return any(address in network for network in _bff_networks())


def ip_client(request) -> str | None:
    """The browser's IP, or `None` if unknown.

    - request from the BFF: `X-Client-IP` if present and well formed, else `None`
      (the BFF's IP is not the browser's: better `None` than a lie);
    - any other caller: its own `REMOTE_ADDR`.
    """
    if not comes_from_bff(request):
        return request.META.get("REMOTE_ADDR") or None
    header = (request.META.get("HTTP_X_CLIENT_IP") or "").strip()
    try:
        return str(ipaddress.ip_address(header)) if header else None
    except ValueError:
        return None


def user_agent_client(request) -> str:
    """The browser's User-Agent (relayed by the BFF), capped at 500 characters."""
    if comes_from_bff(request):
        header = request.META.get("HTTP_X_CLIENT_USER_AGENT")
        if header:
            return header[:500]
    return request.META.get("HTTP_USER_AGENT", "")[:500]
