"""Request id, per-line context, JSON format."""
from __future__ import annotations

import asyncio
import json
import logging
import sys

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from apps.core.request_logging import ContextFilter, JsonFormatter, RequestIdMiddleware, build_logging_config, current_request_id


def _record(message="hello", **extra) -> logging.LogRecord:
    record = logging.LogRecord("apps.test", logging.INFO, __file__, 1, message, None, None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_reuses_a_received_id_and_returns_it():
    seen = {}

    def view(request):
        seen["id"] = current_request_id()
        return HttpResponse("ok")

    response = RequestIdMiddleware(view)(RequestFactory().get("/x", HTTP_X_REQUEST_ID="abc12345-def"))

    assert seen["id"] == "abc12345-def"
    assert response["X-Request-ID"] == "abc12345-def"
    assert current_request_id() is None  # outside a request nothing leaks from one request to the next


@pytest.mark.parametrize("received", ["", "short", "a b c d e f g h", "x" * 65, "<script>alert(1)</script>"])
def test_creates_an_id_when_the_received_one_is_missing_or_dubious(received):
    response = RequestIdMiddleware(lambda r: HttpResponse())(RequestFactory().get("/x", HTTP_X_REQUEST_ID=received))
    assert response["X-Request-ID"] != received
    assert len(response["X-Request-ID"]) == 32


def test_the_filter_adds_the_request_context():
    lines = []

    def view(request):
        record = _record()
        ContextFilter().filter(record)
        lines.append(record)
        return HttpResponse()

    RequestIdMiddleware(view)(RequestFactory().post("/api/v1/tasks", HTTP_X_REQUEST_ID="req-000001"))

    record = lines[0]
    assert (record.request_id, record.method, record.path, record.user_id) == ("req-000001", "POST", "/api/v1/tasks", "-")


def test_the_filter_never_blocks_outside_a_request():
    record = _record()
    assert ContextFilter().filter(record) is True
    assert record.request_id == "-"


def test_json_format_with_extra_and_exception():
    record = _record("task %s created", task_id="t-1", request_id="req-1", user_id="7", method="POST", path="/p")
    record.args = ("Alpha",)
    try:
        raise ValueError("boom")
    except ValueError:
        record.exc_info = sys.exc_info()

    line = json.loads(JsonFormatter().format(record))

    assert line["message"] == "task Alpha created"
    assert line["task_id"] == "t-1"
    assert line["request_id"] == "req-1"
    assert line["level"] == "INFO"
    assert "ValueError: boom" in line["exception"]


def test_json_in_production_and_a_quiet_directory():
    config = build_logging_config(log_format="json", level="INFO", ldap_level="WARNING")
    assert config["handlers"]["console"]["formatter"] == "json"
    assert config["loggers"]["ldap3"]["level"] == "WARNING"
    assert build_logging_config(log_format="text", level="DEBUG", ldap_level="DEBUG")["handlers"]["console"]["formatter"] == "text"


def test_async_asgi_mode():
    seen = {}

    async def view(request):
        seen["id"] = current_request_id()
        return HttpResponse()

    middleware = RequestIdMiddleware(view)
    response = asyncio.run(middleware(RequestFactory().get("/x", HTTP_X_REQUEST_ID="async-0001")))

    assert seen["id"] == "async-0001"
    assert response["X-Request-ID"] == "async-0001"
