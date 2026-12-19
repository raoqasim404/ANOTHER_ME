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
    def __init__(self) -> None:
        self.payload: dict[str, Any] | None = None

    async def post(self, url: str, json: dict[str, Any]) -> FakeResponse:
        self.payload = json
        return FakeResponse()

    async def aclose(self) -> None:
        return None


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
