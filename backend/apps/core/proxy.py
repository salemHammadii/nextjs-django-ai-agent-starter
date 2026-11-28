"""Django -> microservice helpers (httpx, `X-Internal-Token`)."""
import httpx
from django.conf import settings

from apps.core.request_logging import HEADER, current_request_id


def internal_headers() -> dict[str, str]:
    """Headers every internal call carries: service token + request id."""
    headers = {"Content-Type": "application/json"}
    token = getattr(settings, "INTERNAL_TOKEN", "")
    if token:
        headers["X-Internal-Token"] = token
    # Correlation: the microservice logs under the same id as the Django request.
    request_id = current_request_id()
    if request_id:
        headers[HEADER] = request_id
    return headers


async def async_proxy_stream(
    url: str, json_data: dict, timeout: float = 120, extra_headers: dict | None = None
):
    """Async SSE POST: yields raw bytes as they arrive.

    Use it for every `StreamingHttpResponse` served under ASGI. Django consumes
    a *synchronous* generator entirely before sending the first byte, so tokens
    would only show up at the end of the run. An async generator is iterated
    natively, frame by frame.

    Raises `RuntimeError` on HTTP >= 400 (the caller turns it into an AG-UI
    `RUN_ERROR` event).
    """
    headers = {**internal_headers(), **(extra_headers or {})}

    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", url, json=json_data, headers=headers, timeout=timeout) as resp:
            if resp.status_code >= 400:
                body = (await resp.aread()).decode("utf-8", errors="replace")[:300]
                raise RuntimeError(f"HTTP {resp.status_code}: {body}")
            async for chunk in resp.aiter_bytes():
                if chunk:
                    yield chunk
