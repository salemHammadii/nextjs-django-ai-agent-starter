"""Refresh-token rotation: maximum session length and concurrent rotations.

Two problems solved here:

1. **Endless sessions.** simplejwt grants a fresh lifetime on every rotation.
   The session end (`session_exp`, fixed at login) is copied and caps each new token.
2. **Concurrent rotations.** Two requests (two tabs, two BFF instances)
   presenting the same refresh at once: the second would get a 401 because the
   first blacklisted it. The result of a rotation is therefore kept
   `JWT_REFRESH_GRACE_SECONDS` seconds in the shared cache, keyed by the
   fingerprint of the presented refresh, and a lock makes the concurrent request
   wait instead of failing.
"""
from __future__ import annotations

import hashlib
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework_simplejwt.exceptions import AuthenticationFailed
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from .auth_sessions import (
    SESSION_EXP_CLAIM,
    cap_expiry,
    session_still_valid,
    token_matches_current_generation,
)

_PREFIX = "starter:auth:rotation:"
_MAX_WAIT_S = 3.0
_WAIT_STEP_S = 0.05


def _grace_s() -> int:
    return int(getattr(settings, "JWT_REFRESH_GRACE_SECONDS", 10))


def _key(raw: str) -> str:
    return _PREFIX + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read(key: str):
    try:
        return cache.get(key)
    except Exception:
        return None


def _wait_for_result(key: str) -> dict | None:
    deadline = time.monotonic() + _MAX_WAIT_S
    while time.monotonic() < deadline:
        result = _read(key)
        if result:
            return result
        time.sleep(_WAIT_STEP_S)
    return None


def _check_user(refresh) -> None:
    user_id = refresh.payload.get(api_settings.USER_ID_CLAIM)
    user = get_user_model().objects.filter(**{api_settings.USER_ID_FIELD: user_id}).first()
    if user is None or not api_settings.USER_AUTHENTICATION_RULE(user):
        raise AuthenticationFailed("No active account for this token.", code="no_active_account")


def _rotate(raw: str) -> dict:
    refresh = RefreshToken(raw)  # signature, expiry, blacklist
    if not token_matches_current_generation(refresh):
        raise AuthenticationFailed("Session invalidated. Please sign in again.", code="global_logout")
    if not session_still_valid(refresh):
        raise AuthenticationFailed("Session expired. Please sign in again.", code="session_max")
    _check_user(refresh)

    limit = int(refresh[SESSION_EXP_CLAIM])
    access = refresh.access_token
    cap_expiry(access, limit)
    refresh.blacklist()
    refresh.set_jti()
    refresh.set_exp()
    refresh.set_iat()
    cap_expiry(refresh, limit)
    refresh.outstand()
    return {"access": str(access), "refresh": str(refresh)}


def rotate_refresh(raw: str) -> dict:
    """New pair for `raw`, idempotent during the grace window."""
    key = _key(raw)
    already = _read(key)
    if already:
        return already

    lock = f"{key}:lock"
    try:
        acquired = cache.add(lock, 1, _grace_s())
    except Exception:
        acquired = True  # cache down: rotate without coordination
    if not acquired:
        awaited = _wait_for_result(key)
        if awaited:
            return awaited

    try:
        result = _rotate(raw)
        if _grace_s() > 0:
            try:
                cache.set(key, result, _grace_s())
            except Exception:
                pass
        return result
    finally:
        if acquired:
            try:
                cache.delete(lock)
            except Exception:
                pass
