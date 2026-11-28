"""Throttles for the authentication routes.

Two complementary protections, because the browser IP is not always known
(see `apps.core.ip_client`):

- **per IP** (`ClientIPScopedRateThrottle`): the scope quota when the IP is
  known; otherwise all BFF requests share a wider `<scope>_unknown_ip` bucket so
  an attacker cannot lock the whole organisation out;
- **per account** (`LoginIdentifierThrottle`): N tries per minute on one
  identifier regardless of IP; this is what stops brute force.

Refresh has its own scope counted **per user** (`RefreshThrottle`): counted per
IP, every user behind the BFF would share the same quota.
"""
from __future__ import annotations

import hashlib

import jwt
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle

from apps.core.ip_client import ip_client


class ClientIPScopedRateThrottle(ScopedRateThrottle):
    """Per real browser IP; wider shared bucket when it is unknown."""

    def allow_request(self, request, view):
        self._ip = ip_client(request)
        return super().allow_request(request, view)

    def get_rate(self):
        if getattr(self, "_ip", None) is None:
            rates = self.THROTTLE_RATES
            return rates.get(f"{self.scope}_unknown_ip") or rates.get(self.scope)
        return super().get_rate()

    def get_ident(self, request) -> str:
        return self._ip or "unknown-ip"

    def get_cache_key(self, request, view):
        suffix = "" if self._ip else "_unknown_ip"
        return self.cache_format % {"scope": f"{self.scope}{suffix}", "ident": self.get_ident(request)}


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


class LoginIdentifierThrottle(SimpleRateThrottle):
    """N tries per minute on one identifier (account), all IPs combined."""

    scope = "login_account"

    def get_cache_key(self, request, view):
        identifier = ""
        if isinstance(request.data, dict):
            identifier = str(request.data.get("identifier") or "").strip().lower()
        if not identifier:
            return None
        return self.cache_format % {"scope": self.scope, "ident": _fingerprint(identifier)}


class RefreshThrottle(SimpleRateThrottle):
    """Refresh quota per user (claim of the refresh token), else per IP.

    The signature is not verified here: the key only spreads the quota, the
    serializer verifies the token afterwards.
    """

    scope = "refresh"

    def get_cache_key(self, request, view):
        raw = request.data.get("refresh") if isinstance(request.data, dict) else None
        ident = None
        if isinstance(raw, str) and raw:
            try:
                ident = jwt.decode(raw, options={"verify_signature": False}).get("user_id")
            except jwt.PyJWTError:
                ident = None
        if ident is None:
            ident = ip_client(request) or "unknown-ip"
        return self.cache_format % {"scope": self.scope, "ident": _fingerprint(str(ident))}
