"""Rate-limiting rules.

- one broad per-user quota (`user`) against runaway scripts;
- strict scoped quotas only on what is expensive or attackable (login, 2FA,
  agent runs);
- no low shared quota on plain reads.
"""
from rest_framework.permissions import SAFE_METHODS
from rest_framework.throttling import ScopedRateThrottle


class WriteOnlyScopedRateThrottle(ScopedRateThrottle):
    """Applies the scope quota to unsafe methods only (POST, PATCH, DELETE...)."""

    def allow_request(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return super().allow_request(request, view)
