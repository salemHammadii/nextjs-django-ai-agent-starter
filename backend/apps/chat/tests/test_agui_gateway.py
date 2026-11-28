"""The AG-UI relay must stream live, stay safe and fail with valid AG-UI frames.

Under ASGI, Django consumes a *synchronous* generator entirely before sending
the first byte. These tests lock the opposite: the first frame reaches the
client while the agent is still running. A "gate" opened ONLY by the consumer
makes a buffering relay block and the test fail on timeout.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.test import AsyncClient
from rest_framework.test import APIClient

from apps.chat.services.agui import (
    RunState,
    allowed_forwarded_props,
    friendly_error,
    prepare_run,
    stream_run,
)

RUN_STARTED = {"type": "RUN_STARTED", "threadId": "t", "runId": "r"}
TOKEN_1 = {"type": "TEXT_MESSAGE_CONTENT", "messageId": "m", "delta": "Hel"}
TOKEN_2 = {"type": "TEXT_MESSAGE_CONTENT", "messageId": "m", "delta": "lo"}
RUN_FINISHED = {"type": "RUN_FINISHED", "threadId": "t", "runId": "r"}
GATE_TIMEOUT = 5  # seconds: a buffering relay would block here


def frame(event: dict) -> bytes:
    return f"data: {json.dumps(event)}\n\n".encode()


def types(chunks: list[bytes]) -> list[str]:
    return [json.loads(c[len(b"data: "):])["type"] for c in chunks]


@pytest.fixture
def ctx():
    user = SimpleNamespace(pk=42)
    payload = {"messages": [{"id": "1", "role": "user", "content": "Hi"}], "threadId": "abc", "runId": "r"}
    return prepare_run(user=user, payload=payload)


async def collect(ctx, fake_stream) -> tuple[bytes, RunState]:
    state = RunState()
    with patch("apps.chat.services.agui.async_proxy_stream", fake_stream):
        data = b"".join([c async for c in stream_run(ctx, state)])
    return data, state


class TestPrepareRun:
    def test_thread_id_is_namespaced_by_user(self, ctx):
        assert ctx.thread_id == "42:abc"
        assert ctx.payload["threadId"] == "42:abc"

    def test_identity_is_set_by_the_server_not_the_client(self):
        payload = {
            "messages": [],
            "threadId": "t",
            "forwardedProps": {"user_id": "999", "node_name": "evil", "command": {"goto": "x", "resume": "ok"}},
        }
        ctx = prepare_run(user=SimpleNamespace(pk=7), payload=payload)
        assert ctx.payload["forwardedProps"] == {"user_id": "7", "command": {"resume": "ok"}}

    @pytest.mark.parametrize("payload", [{}, {"messages": "no", "threadId": "t"}, {"messages": [], "threadId": " "}])
    def test_invalid_payload_is_rejected(self, payload):
        with pytest.raises(ValueError):
            prepare_run(user=SimpleNamespace(pk=1), payload=payload)

    def test_forwarded_props_whitelist(self):
        assert allowed_forwarded_props("nope") == {}
        assert allowed_forwarded_props({"command": {"goto": "x"}}) == {}


class TestStreaming:
    def test_frames_are_relayed_before_the_run_ends(self, ctx):
        async def scenario():
            gate = asyncio.Event()

            async def agent(*_a, **_k):
                yield frame(RUN_STARTED)
                yield frame(TOKEN_1)
                await asyncio.wait_for(gate.wait(), GATE_TIMEOUT)
                yield frame(TOKEN_2)
                yield frame(RUN_FINISHED)

            state, received = RunState(), []
            with patch("apps.chat.services.agui.async_proxy_stream", agent):
                async for chunk in stream_run(ctx, state):
                    received.append(chunk)
                    if len(received) == 2:  # client got the 1st token, agent still running
                        assert state.completed is False
                        gate.set()
            return received, state

        received, state = asyncio.run(scenario())
        assert types(received) == ["RUN_STARTED", "TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_CONTENT", "RUN_FINISHED"]
        assert state.assistant_text == "Hello"
        assert state.completed is True

    def test_frame_split_across_chunks_is_reassembled(self, ctx):
        async def agent(*_a, **_k):
            raw = frame(TOKEN_1) + frame(RUN_FINISHED)
            yield frame(RUN_STARTED)[:7]
            yield frame(RUN_STARTED)[7:] + raw[:5]
            yield raw[5:]

        data, state = asyncio.run(collect(ctx, agent))
        assert data.count(b"\n\n") == 3
        assert state.completed is True

    def test_timeout_gives_a_readable_run_error(self, ctx):
        async def agent(*_a, **_k):
            yield frame(RUN_STARTED)
            raise httpx.ReadTimeout("too slow")

        data, state = asyncio.run(collect(ctx, agent))
        text = data.decode()
        assert text.count('"type": "RUN_STARTED"') == 1  # never reopened
        assert "RUN_ERROR" in text and "taking too long" in text
        assert state.error_emitted is True

    def test_unreachable_agent_gives_run_error(self, ctx):
        async def agent(*_a, **_k):
            raise httpx.ConnectError("refused")
            yield  # pragma: no cover

        data, _ = asyncio.run(collect(ctx, agent))
        assert b"RUN_STARTED" in data and b"RUN_ERROR" in data and b"Agent unreachable" in data

    def test_stream_closed_without_terminal_event_gives_run_error(self, ctx):
        async def agent(*_a, **_k):
            yield frame(RUN_STARTED)
            yield frame(TOKEN_1)

        data, _ = asyncio.run(collect(ctx, agent))
        assert b"Stream interrupted" in data

    def test_hitl_pause_is_terminal_and_not_an_error(self, ctx):
        async def agent(*_a, **_k):
            yield frame(RUN_STARTED)
            yield frame({"type": "RUN_FINISHED", "outcome": {"type": "interrupt", "interrupts": [{"id": "i"}]}})

        data, state = asyncio.run(collect(ctx, agent))
        assert b"RUN_ERROR" not in data
        assert state.interrupted is True and state.completed is False

    def test_provider_errors_are_rewritten_not_leaked(self, ctx):
        async def agent(*_a, **_k):
            yield frame(RUN_STARTED)
            yield frame({"type": "RUN_ERROR", "message": "litellm.RateLimitError: 429 key sk-secret"})

        data, _ = asyncio.run(collect(ctx, agent))
        assert b"sk-secret" not in data and b"saturated" in data


def test_friendly_error_default():
    assert "ran into an error" in friendly_error("weird failure")


@pytest.fixture
def user(db):
    return get_user_model().objects.create_user(username="admin", email="admin@example.com", password="x")


@pytest.mark.django_db
class TestView:
    URL = "/api/v1/chat/agui"

    def test_requires_authentication(self):
        assert APIClient().post(self.URL, {}, format="json").status_code in (401, 403)

    def test_missing_thread_id_is_400(self, user):
        client = APIClient()
        client.force_authenticate(user)
        response = client.post(self.URL, {"messages": []}, format="json")
        assert response.status_code == 400
        assert response.json()["code"] == "invalid_payload"

    def test_oversized_body_is_413(self, user, settings):
        settings.CHAT_BODY_MAX_BYTES = 10
        client = APIClient()
        client.force_authenticate(user)
        response = client.post(self.URL, {"messages": [], "threadId": "t" * 50}, format="json")
        assert response.status_code == 413


@pytest.mark.django_db(transaction=True)
def test_view_streams_live_under_asgi(user):
    """End to end on the Django side: AsyncClient -> AgentAguiView -> async relay."""

    async def scenario():
        gate = asyncio.Event()

        async def agent(*_a, **_k):
            yield frame(RUN_STARTED)
            yield frame(TOKEN_1)
            await asyncio.wait_for(gate.wait(), GATE_TIMEOUT)
            yield frame(RUN_FINISHED)

        client = AsyncClient()
        await client.aforce_login(user)
        body = {"messages": [{"id": "1", "role": "user", "content": "Hi"}], "threadId": "t", "runId": "r"}
        with patch("apps.chat.services.agui.async_proxy_stream", agent):
            response = await client.post("/api/v1/chat/agui", body, content_type="application/json")
            received = []
            async for chunk in response.streaming_content:
                received.append(chunk)
                if len(received) == 2:
                    gate.set()
        return response, received

    response, received = asyncio.run(scenario())
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/event-stream")
    assert response["X-Accel-Buffering"] == "no"
    assert types(received)[-1] == "RUN_FINISHED"
