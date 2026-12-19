from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from mate.brain import Brain, Message
from mate.config import settings


def _ndjson(*chunks: dict[str, Any]) -> bytes:
    return b"".join((json.dumps(chunk) + "\n").encode() for chunk in chunks)


@pytest.mark.asyncio
async def test_brain_stream_emits_tokens_and_final_result(monkeypatch: pytest.MonkeyPatch) -> None:
    body = _ndjson(
        {"message": {"role": "assistant", "content": "MATE "}, "done": False},
        {"message": {"role": "assistant", "content": "is your local assistant."}, "done": True},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["think"] is False
        return httpx.Response(200, content=body)

    monkeypatch.setattr(settings, "mate_think", False)
    brain = Brain()
    brain.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    events = [event async for event in brain.stream_chat([Message("user", "What is MATE?")])]

    assert [event["token"] for event in events if event["type"] == "token"] == ["MATE ", "is your local assistant."]
    result = events[-1]
    assert result["type"] == "result"
    assert result["content"] == "MATE is your local assistant."
    assert result["tool_calls"] == []
    await brain.close()


@pytest.mark.asyncio
async def test_brain_stream_collects_tool_call_arguments() -> None:
    body = _ndjson(
        {
            "message": {
                "role": "assistant",
                "tool_calls": [{
                    "index": 0,
                    "id": "call-1",
                    "function": {"name": "system_info", "arguments": {"detail": "memory"}},
                }],
            },
            "done": True,
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body)

    brain = Brain()
    brain.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    events = [event async for event in brain.stream_chat([Message("user", "How much RAM?")], tools=[{}])]

    call = events[-1]["tool_calls"][0]
    assert call.name == "system_info"
    assert call.arguments == {"detail": "memory"}
    assert call.id == "call-1"
    await brain.close()


@pytest.mark.asyncio
async def test_stream_endpoint_frames_events_as_sse(monkeypatch: pytest.MonkeyPatch) -> None:
    from mate.server import app as server

    class StubAgent:
        async def run_stream(self, user_text: str, session_id: str):
            assert user_text == "hello"
            assert session_id == "test"
            yield {"type": "token", "token": "Hello "}
            yield {"type": "token", "token": "there."}
            yield {"type": "done", "reply": "Hello there."}

    monkeypatch.setattr(server, "agent", StubAgent())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "hello", "session_id": "test"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = [frame for frame in response.text.split("\n\n") if frame]
    events = [json.loads(frame.removeprefix("data: ")) for frame in frames]
    assert [event["token"] for event in events if event["type"] == "token"] == ["Hello ", "there."]
    assert events[-1]["type"] == "done"
