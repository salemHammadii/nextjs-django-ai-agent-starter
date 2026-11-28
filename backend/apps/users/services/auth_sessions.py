"""JWT issuing and global session revocation."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.users.models import AuthSecurityEvent, AuthSecurityState

AUTH_GENERATION_CLAIM = "auth_generation"
SESSION_EXP_CLAIM = "session_exp"
AUTH_GENERATION_CACHE_KEY = "starter:auth:global-generation"
AUTH_GENERATION_CACHE_TTL = 60


def _read_cache() -> int | None:
    try:
        value = cache.get(AUTH_GENERATION_CACHE_KEY)
    except Exception:
        return None
    return int(value) if value is not None else None


def _write_cache(value: int) -> None:
    try:
        cache.set(AUTH_GENERATION_CACHE_KEY, value, AUTH_GENERATION_CACHE_TTL)
    except Exception:
        pass


def _clear_cache() -> None:
    try:
        cache.delete(AUTH_GENERATION_CACHE_KEY)
    except Exception:
        pass


def get_current_auth_generation() -> int:
    """Active generation, falling back to the database if the cache fails."""
    cached = _read_cache()
    if cached is not None:
        return cached
    state, _ = AuthSecurityState.objects.get_or_create(singleton_key="global")
    _write_cache(state.token_generation)
    return state.token_generation


def session_end(since: datetime | None = None) -> datetime:
    """Next weekly session reset strictly after `since`.

    Default: Friday 00:00 in `TIME_ZONE`. Tune with `JWT_SESSION_RESET_DAY`
    (Monday=0 ... Sunday=6) and `JWT_SESSION_RESET_HOUR`.
    """
    tz = ZoneInfo(settings.TIME_ZONE)
    now = (since or timezone.now()).astimezone(tz)
    day = int(getattr(settings, "JWT_SESSION_RESET_DAY", 4))
    hour = int(getattr(settings, "JWT_SESSION_RESET_HOUR", 0))
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    candidate += timedelta(days=(day - now.weekday()) % 7)
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


def cap_expiry(token, limit: int) -> None:
    """A token never outlives the session."""
    token["exp"] = min(int(token["exp"]), int(limit))


def session_still_valid(token: Any) -> bool:
    """Rejects a token without a session end, or whose session is over."""
    try:
        return int(token.get(SESSION_EXP_CLAIM)) > time.time()
    except (TypeError, ValueError):
        return False


def issue_token_pair(user) -> tuple[str, str]:
    """Issue ``(access, refresh)`` carrying the current generation and session end.

    The session end is fixed at login and copied on every rotation: refreshing
    never extends the session.
    """
    refresh = RefreshToken.for_user(user)
    refresh[AUTH_GENERATION_CLAIM] = get_current_auth_generation()
    limit = int(session_end().timestamp())
    refresh[SESSION_EXP_CLAIM] = limit
    cap_expiry(refresh, limit)
    access = refresh.access_token
    cap_expiry(access, limit)
    return str(access), str(refresh)


def token_matches_current_generation(token: Any) -> bool:
    """Explicitly rejects old tokens and tokens without the claim."""
    generation = token.get(AUTH_GENERATION_CLAIM)
    if generation is None:
        return False
    try:
        return int(generation) == get_current_auth_generation()
    except (TypeError, ValueError):
        return False


@transaction.atomic
def invalidate_all_sessions(*, triggered_by=None) -> dict[str, int]:
    """Invalidate every user JWT and record the operation."""
    state, _ = AuthSecurityState.objects.select_for_update().get_or_create(singleton_key="global")
    state.token_generation += 1
    state.updated_by = triggered_by
    state.save(update_fields=["token_generation", "updated_by", "updated_at"])

    outstanding = list(
        OutstandingToken.objects.filter(expires_at__gt=timezone.now())
        .exclude(blacklistedtoken__isnull=False)
        .only("pk")
    )
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token_id=token.pk) for token in outstanding],
        ignore_conflicts=True,
    )
    AuthSecurityEvent.objects.create(
        generation=state.token_generation,
        tokens_blacklisted=len(outstanding),
        triggered_by=triggered_by,
    )
    _clear_cache()
    _write_cache(state.token_generation)
    return {"generation": state.token_generation, "tokens_blacklisted": len(outstanding)}
