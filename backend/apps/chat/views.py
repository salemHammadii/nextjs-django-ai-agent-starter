"""Chat gateway: the single entry point the browser (via the Next BFF) talks to."""
import logging

from django.conf import settings
from django.http import JsonResponse, StreamingHttpResponse
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer
from rest_framework.views import APIView

from apps.chat.services.agui import RunState, prepare_run, stream_run

logger = logging.getLogger(__name__)

SSE_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}


class EventStreamRenderer(BaseRenderer):
    """SSE renderer so DRF content negotiation accepts `text/event-stream`."""

    media_type = "text/event-stream"
    format = "event-stream"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


def _error(message: str, code: str, http_status: int) -> JsonResponse:
    # JsonResponse: this view only knows how to render SSE, but the client must be able to read the error.
    return JsonResponse({"error": message, "code": code}, status=http_status)


class AgentAguiView(APIView):
    """POST /api/v1/chat/agui: AG-UI entry point used by CopilotKit's `HttpAgent`."""

    permission_classes = [IsAuthenticated]
    throttle_scope = "agent"
    renderer_classes = [EventStreamRenderer]
    parser_classes = [JSONParser]

    def post(self, request):
        # DRF bypasses DATA_UPLOAD_MAX_MEMORY_SIZE for JSON: bound the body BEFORE reading it.
        limit = int(getattr(settings, "CHAT_BODY_MAX_BYTES", 5 * 1024 * 1024))
        try:
            size = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            size = 0
        if size > limit:
            return _error("The message is too large.", "body_too_large", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

        payload = request.data if isinstance(request.data, dict) else {}
        try:
            ctx = prepare_run(user=request.user, payload=payload)
        except ValueError as exc:
            return _error(str(exc), "invalid_payload", status.HTTP_400_BAD_REQUEST)

        state = RunState()

        async def stream():
            # ASYNC generator on purpose: under ASGI a sync generator is fully
            # consumed before the first byte is sent.
            async for chunk in stream_run(ctx, state):
                yield chunk
            # Exercise 6 (memory and conversations) hooks in here: save the transcript, generate a title...

        response = StreamingHttpResponse(stream(), content_type="text/event-stream")
        for key, value in SSE_HEADERS.items():
            response[key] = value
        return response
