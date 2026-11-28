"""Logging: request id, context on every line, structured format.

Why: in production an error is read in mixed logs (Django, Celery worker,
agent-service). Without a shared identifier you cannot link "the 500 at 2:02 pm"
to the user's request, nor to the agent call it triggered.

This module follows the standard practice (an `X-Request-ID` header, a
`request_id` field on every line, JSON in production):

- `RequestIdMiddleware` reuses the `X-Request-ID` received (BFF, reverse proxy) or
  creates one, keeps it for the request and returns it in the response;
- `ContextFilter` adds `request_id`, `user_id`, `method` and `path` to every line
  emitted during the request, without changing any `logger.*` call;
- `JsonFormatter` writes one JSON line per event (`LOG_FORMAT=json`), readable by
  Loki / ELK / Datadog; plain text stays the default in development;
- `current_request_id()` lets outgoing calls (`apps.core.proxy`) propagate the id.

Usage rule: `logger = logging.getLogger(__name__)`, `%s` formatting (no f-string),
business context in `extra={...}`, never a secret or personal data in a message.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from asgiref.sync import iscoroutinefunction, markcoroutinefunction

#: Standard header (no custom prefix): reverse proxies and APMs know it.
HEADER = "X-Request-ID"
_META = "HTTP_X_REQUEST_ID"
#: A received id is only reused when it is safe to write into a log.
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_request: ContextVar[object | None] = ContextVar("logged_request", default=None)
_id: ContextVar[str | None] = ContextVar("request_id", default=None)

#: Standard attributes of a LogRecord: everything else comes from `extra=`.
_STANDARD_ATTRIBUTES = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", None, None)).keys() | {"message", "asctime", "request_id", "user_id", "method", "path"}
)


def current_request_id() -> str | None:
    """Id of the current request (None outside a request: task, command)."""
    return _id.get()


def current_request():
    """Current Django request (None outside a request). Useful for audit: the author of a write is the request's user."""
    return _request.get()


def _request_id(request) -> str:
    received = (request.META.get(_META) or "").strip()
    return received if _VALID_ID.match(received) else uuid.uuid4().hex


class RequestIdMiddleware:
    """Sets the request id (sync AND async: the backend runs under ASGI)."""

    sync_capable = True
    async_capable = True

    def __init__(self, get_response):
        self.get_response = get_response
        if iscoroutinefunction(get_response):
            markcoroutinefunction(self)

    def _enter(self, request):
        identifier = _request_id(request)
        request.request_id = identifier
        return identifier, _id.set(identifier), _request.set(request)

    @staticmethod
    def _leave(response, identifier, tokens):
        response[HEADER] = identifier
        _id.reset(tokens[0])
        _request.reset(tokens[1])
        return response

    def __call__(self, request):
        if iscoroutinefunction(self):
            return self.__acall__(request)
        identifier, *tokens = self._enter(request)
        try:
            response = self.get_response(request)
        except BaseException:
            _id.reset(tokens[0])
            _request.reset(tokens[1])
            raise
        return self._leave(response, identifier, tokens)

    async def __acall__(self, request):
        identifier, *tokens = self._enter(request)
        try:
            response = await self.get_response(request)
        except BaseException:
            _id.reset(tokens[0])
            _request.reset(tokens[1])
            raise
        return self._leave(response, identifier, tokens)


class ContextFilter(logging.Filter):
    """Adds the current request's context to every line (never blocking)."""

    def filter(self, record: logging.LogRecord) -> bool:
        request = _request.get()
        record.request_id = _id.get() or "-"
        record.method = getattr(request, "method", None) or "-"
        record.path = getattr(request, "path", None) or "-"
        # DRF puts the authenticated user (JWT) on the Django request: it is known
        # when the view logs, not when the middleware is entered.
        user = getattr(request, "user", None)
        record.user_id = str(user.pk) if getattr(user, "is_authenticated", False) else "-"
        return True


class JsonFormatter(logging.Formatter):
    """One JSON line per event: fixed fields + `extra` + exception."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
        }
        line.update({key: value for key, value in vars(record).items() if key not in _STANDARD_ATTRIBUTES})
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False, default=str)


def build_logging_config(*, log_format: str, level: str, ldap_level: str) -> dict:
    """The `LOGGING` dict (pure, testable): text in development, JSON in production."""
    formatter = "json" if log_format == "json" else "text"
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"context": {"()": "apps.core.request_logging.ContextFilter"}},
        "formatters": {
            "text": {"format": "{asctime} {levelname:<7} {name} [{request_id}] {message}", "style": "{"},
            "json": {"()": "apps.core.request_logging.JsonFormatter"},
        },
        "handlers": {"console": {"class": "logging.StreamHandler", "formatter": formatter, "filters": ["context"]}},
        "root": {"handlers": ["console"], "level": level},
        "loggers": {
            "django": {"handlers": ["console"], "level": level, "propagate": False},
            # Django's access log duplicates the ASGI server's.
            "django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False},
            # Directory: WARNING by default. At DEBUG, ldap3 writes the bind exchanges:
            # only turn it on for the time of a diagnosis.
            "django_python3_ldap": {"handlers": ["console"], "level": ldap_level, "propagate": False},
            "ldap3": {"handlers": ["console"], "level": ldap_level, "propagate": False},
        },
    }
