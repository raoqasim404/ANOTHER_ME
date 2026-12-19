from __future__ import annotations

import json as jsonlib
from typing import Any

import pytest

from mate.brain import Brain, Message
from mate.config import settings


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return self.payload


class FakeOpenJarvisClient:
    def __init__(self, response: dict[str, Any]) -> None:
        self.response = response
        self.request: tuple[str, dict[str, Any], dict[str, str]] | None = None

    async def post(
        self, url: str, *, json: dict[str, Any], headers: dict[str, str]
    ) -> FakeResponse:
        self.request = (url, json, headers)
        return FakeResponse(self.response)

    async def aclose(self) -> None:
        return None


@pytest.mark.asyncio
async def test_openjarvis_chat_sends_tools_and_parses_tool_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "mate_brain_backend", "openjarvis")
    monkeypatch.setattr(settings, "openjarvis_base_url", "http://127.0.0.1:8010/v1/")
    monkeypatch.setattr(settings, "openjarvis_api_key", "local-test-key")
    client = FakeOpenJarvisClient(
        {
            "model": "qwen3:8b",
            "choices": [
                {
                    "message": {
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "function": {
                                    "name": "machine_info",
                                    "arguments": '{"detail": "basic"}',
                                },
                            }
                        ],
                    }
                }
            ],
        }
    )
    brain = Brain()
    brain.client = client  # type: ignore[assignment]

    result = await brain.chat(
        [Message("user", "Check my computer")],
        tools=[{"type": "function", "function": {"name": "machine_info"}}],
    )

    assert result.tool_calls[0].name == "machine_info"
    assert result.tool_calls[0].arguments == {"detail": "basic"}
    assert client.request is not None
    url, payload, headers = client.request
    assert url == "http://127.0.0.1:8010/v1/chat/completions"
    assert payload["tools"][0]["function"]["name"] == "machine_info"
    assert payload["tool_choice"] == "auto"
    assert headers["Authorization"] == "Bearer local-test-key"
    await brain.close()


@pytest.mark.asyncio
async def test_openjarvis_chat_uses_chat_completion_response(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mate_brain_backend", "openjarvis")
    monkeypatch.setattr(settings, "openjarvis_api_key", "")
    client = FakeOpenJarvisClient(
        {"model": "qwen3:8b", "choices": [{"message": {"content": "Hello from local Jarvis."}}]}
    )
    brain = Brain()
    brain.client = client  # type: ignore[assignment]

    result = await brain.chat([Message("user", "Hello")])

    assert result.content == "Hello from local Jarvis."
    assert client.request is not None
    assert client.request[2] == {"Content-Type": "application/json"}
    await brain.close()


class FakeStreamResponse:
    def __init__(self, lines: list[str]) -> None:
        self.lines = lines

    async def __aenter__(self) -> Any:
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    async def aiter_lines(self):
        for line in self.lines:
            yield line


class FakeStreamingOpenJarvisClient(FakeOpenJarvisClient):
    def stream(self, _method: str, url: str, *, json: dict[str, Any], headers: dict[str, str]):
        self.request = (url, json, headers)
        return FakeStreamResponse(
            [
                'data: ' + jsonlib.dumps({"choices": [{"delta": {"content": "Checking"}}]}),
                "data: "
                + jsonlib.dumps(
                    {
                        "choices": [
                            {
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "id": "call-2",
                                            "function": {
                                                "name": "machine_info",
                                                "arguments": '{"detail":',
                                            },
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ),
                "data: "
                + jsonlib.dumps(
                    {
                        "choices": [
                            {
                                "delta": {
                                    "tool_calls": [
                                        {"index": 0, "function": {"arguments": '"basic"}'}}
                                    ]
                                }
                            }
                        ]
                    }
                ),
                "data: [DONE]",
            ]
        )


@pytest.mark.asyncio
async def test_openjarvis_stream_accumulates_text_and_tool_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "mate_brain_backend", "openjarvis")
    client = FakeStreamingOpenJarvisClient({})
    brain = Brain()
    brain.client = client  # type: ignore[assignment]

    events = [event async for event in brain.stream_chat([Message("user", "Check my computer")])]

    assert events[0] == {"type": "token", "token": "Checking"}
    result = events[-1]
    assert result["type"] == "result"
    assert result["content"] == "Checking"
    assert result["tool_calls"][0].name == "machine_info"
    assert result["tool_calls"][0].arguments == {"detail": "basic"}
    await brain.close()
