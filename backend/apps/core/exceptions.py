"""Custom DRF exception handler: every error is `{error, code, details}`."""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)

_STATUS_CODE_MAP = {
    status.HTTP_400_BAD_REQUEST: "VALIDATION_ERROR",
    status.HTTP_401_UNAUTHORIZED: "NOT_AUTHENTICATED",
    status.HTTP_403_FORBIDDEN: "PERMISSION_DENIED",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_409_CONFLICT: "CONFLICT",
    status.HTTP_422_UNPROCESSABLE_ENTITY: "UNPROCESSABLE_ENTITY",
    status.HTTP_429_TOO_MANY_REQUESTS: "THROTTLED",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "INTERNAL_ERROR",
}


def _code_for_status(code):
    """Pure: HTTP status -> stable error code."""
    return _STATUS_CODE_MAP.get(code, f"ERROR_{code}")


def _parse_detail(data):
    """Pure: extract (error message, details) from DRF data."""
    if isinstance(data, dict):
        if "detail" in data:
            return str(data["detail"]), None
        return "Validation failed", data  # field errors
    if isinstance(data, list):
        return (str(data[0]) if data else "Error"), data
    return str(data), None


def custom_exception_handler(exc, context):
    """Normalise DRF errors to `{error, code, details}`.

    A code passed explicitly on the exception (snake_case, e.g.
    `ValidationError(..., code="invalid_page_size")`) wins over the code derived
    from the HTTP status. Otherwise the code is stable per status.
    """
    response = exception_handler(exc, context)
    if response is not None:
        message, details = _parse_detail(response.data)
        code = _code_for_status(response.status_code)
        codes = None
        if hasattr(exc, "get_codes"):
            try:
                codes = exc.get_codes()
            except Exception:  # noqa: BLE001 - an exception handler must not raise
                codes = None
        if isinstance(codes, str) and codes:
            code = codes
        response.data = {"error": message, "code": code, "details": details}
        return response
    # Unhandled exception: log the full trace server-side, return nothing sensitive.
    # Without this log a 500 is mute.
    logger.exception("Unhandled error on %s", context.get("view"))
    return Response(
        {"error": "Internal server error", "code": _code_for_status(500), "details": None},
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
