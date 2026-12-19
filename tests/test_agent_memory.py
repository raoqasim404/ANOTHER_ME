from __future__ import annotations

from typing import Any

import pytest

from mate.agent import Agent, _add_memory_context, _context_memories
from mate.memory.store import store


class NeverCalledBrain:
    async def stream_chat(self, *_args: Any, **_kwargs: Any):
        raise AssertionError("deterministic memory requests should not call the model")
        yield  # pragma: no cover


@pytest.mark.asyncio
async def test_explicit_remember_request_is_saved_without_model(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[tuple[str, str]] = []
    monkeypatch.setattr(store, "add_message", lambda *_args: None)
    monkeypatch.setattr(store, "add_fact", lambda fact, category="general": saved.append((fact, category)))

    agent = Agent(brain=NeverCalledBrain())  # type: ignore[arg-type]
    events = [
        event
        async for event in agent.run_stream(
            "Remember that I prefer short, direct answers.", session_id="memory-test"
        )
    ]

    assert saved == [("I prefer short, direct answers", "preference")]
    assert events[0]["type"] == "token"
    assert "Saved to local memory" in events[0]["token"]
    assert events[-1]["type"] == "done"


@pytest.mark.asyncio
async def test_memory_question_reports_only_verified_saved_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store, "add_message", lambda *_args: None)
    monkeypatch.setattr(
        store,
        "recent_facts",
        lambda limit=20: [{"category": "preference", "fact": "I prefer short, direct answers"}],
    )

    agent = Agent(brain=NeverCalledBrain())  # type: ignore[arg-type]
    events = [
        event
        async for event in agent.run_stream("What do you know about me?", session_id="memory-test")
    ]

    assert events[0]["type"] == "token"
    assert "I prefer short, direct answers" in events[0]["token"]
    assert events[-1]["type"] == "done"


def test_saved_preferences_are_included_even_when_unrelated_to_the_current_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        store,
        "recent_facts",
        lambda limit=100: [{"category": "preference", "fact": "I prefer short, direct answers"}],
    )
    monkeypatch.setattr(store, "recall", lambda _query, limit=8: [])

    memories = _context_memories("Explain probability and statistics")

    assert memories == [{"category": "preference", "fact": "I prefer short, direct answers"}]
    prompt = _add_memory_context("base prompt", memories)
    assert "STYLE REQUIREMENT" in prompt
    assert "under about 90 words" in prompt


@pytest.mark.parametrize(
    ("question", "expected_heading"),
    [
        ("आप मेरे बारे में क्या जानते हैं?", "आपने बताया है कि आपका लक्ष्य MATE को"),
        ("آپ میرے بارے میں کیا جانتے ہیں؟", "آپ نے بتایا ہے کہ آپ کا مقصد MATE کو"),
    ],
)
@pytest.mark.asyncio
async def test_memory_question_in_hindi_or_urdu_uses_saved_profile(
    monkeypatch: pytest.MonkeyPatch, question: str, expected_heading: str
) -> None:
    monkeypatch.setattr(store, "add_message", lambda *_args: None)
    monkeypatch.setattr(
        store,
        "recent_facts",
        lambda limit=20: [{"category": "project", "fact": "I want MATE to become my local personal agent"}],
    )

    agent = Agent(brain=NeverCalledBrain())  # type: ignore[arg-type]
    events = [event async for event in agent.run_stream(question, session_id="profile-test")]

    assert expected_heading in events[0]["token"]
    assert "MATE" in events[0]["token"]
    assert events[-1]["type"] == "done"


@pytest.mark.asyncio
async def test_empty_memory_answer_does_not_claim_no_personal_information(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(store, "add_message", lambda *_args: None)
    monkeypatch.setattr(store, "recent_facts", lambda limit=20: [])

    agent = Agent(brain=NeverCalledBrain())  # type: ignore[arg-type]
    events = [
        event
        async for event in agent.run_stream("What do you remember about me?", session_id="memory-test")
    ]

    assert "saved memories yet" in events[0]["token"].lower()
    assert "no personal information" not in events[0]["token"].lower()
