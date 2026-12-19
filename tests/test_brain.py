from __future__ import annotations

from typing import Any

import pytest

from mate.brain import Brain, Message
from mate.config import settings


class FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return {"model": settings.mate_primary_model, "message": {"content": "MATE is your local AI assistant."}}


class FakeHttpClient:
    def __init__(self, models: list[str] | None = None) -> None:
        self.payload: dict[str, Any] | None = None
        self.models = models or [settings.mate_primary_model]

    async def get(self, _url: str, timeout: float = 0) -> FakeResponse:
        response = FakeResponse()
        response.json = lambda: {"models": [{"name": name} for name in self.models]}  # type: ignore[method-assign]
        return response

    async def post(self, url: str, json: dict[str, Any]) -> FakeResponse:
        self.payload = json
        return FakeResponse()

    async def aclose(self) -> None:
        return None


@pytest.mark.asyncio
async def test_fast_chat_selects_installed_small_model_and_tighter_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "mate_num_ctx", 8192)
    monkeypatch.setattr(settings, "mate_think", True)
    brain = Brain()
    client = FakeHttpClient([settings.mate_primary_model, settings.mate_fast_model])
    brain.client = client  # type: ignore[assignment]

    await brain.chat([Message("user", "Hi")], fast=True)

    assert client.payload is not None
    assert client.payload["model"] == settings.mate_fast_model
    assert client.payload["options"]["num_ctx"] == 4096
    assert client.payload["think"] is False
    await brain.close()


@pytest.mark.asyncio
async def test_fast_chat_falls_back_if_small_model_is_not_installed() -> None:
    brain = Brain()
    client = FakeHttpClient([settings.mate_primary_model])
    brain.client = client  # type: ignore[assignment]

    result = await brain.chat([Message("user", "Hi")], fast=True)

    assert result.model == settings.mate_primary_model
    assert client.payload is not None
    assert client.payload["model"] == settings.mate_primary_model
    await brain.close()


@pytest.mark.asyncio
async def test_local_chat_disables_thinking_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "mate_think", False)
    brain = Brain()
    client = FakeHttpClient()
    brain.client = client  # type: ignore[assignment]

    response = await brain.chat([Message("user", "What is MATE?")])

    assert response.content == "MATE is your local AI assistant."
    assert client.payload is not None
    assert client.payload["think"] is False
    await brain.close()
