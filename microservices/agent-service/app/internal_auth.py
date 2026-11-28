"""Service-to-service authentication (`X-Internal-Token`).

Rules:
- `INTERNAL_TOKEN` empty + production -> 503 (fail closed: a forgotten variable
  must not leave the service open);
- `INTERNAL_TOKEN` empty + dev         -> authentication disabled (convenient locally);
- wrong token                          -> 403, compared in constant time;
- `/health` stays public (liveness probe): the dependency is set on the router.

The environment is read on every call (not through a cached `Settings`), so
the guard can never silently go stale.
"""
from __future__ import annotations

import os
import secrets

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader

# `auto_error=False`: `verify_internal_token` decides, because it must tell
# 503 (token missing in production) from 403 (wrong token).
internal_token_scheme = APIKeyHeader(name="X-Internal-Token", scheme_name="X-Internal-Token", auto_error=False)


def _is_production() -> bool:
    if (os.getenv("ENV") or "dev").strip().lower() == "production":
        return True
    return (os.getenv("INTERNAL_TOKEN_REQUIRED") or "").strip().lower() in {"1", "true", "yes"}


def verify_internal_token(request: Request, token: str | None = Depends(internal_token_scheme)) -> None:
    expected = (os.getenv("INTERNAL_TOKEN") or "").strip()
    provided = (token or request.headers.get("X-Internal-Token", "")).strip()

    if not expected:
        if _is_production():
            raise HTTPException(status_code=503, detail="INTERNAL_TOKEN is not configured: service closed.")
        return
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Invalid internal token")
