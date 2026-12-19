from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

import pytest

from mate.agent import Agent
from mate.brain import BrainResponse, ToolCall
from mate.memory.store import MemoryStore
from mate.tools.base import Tool
from mate.tools.filesystem import FileReadTool
from mate.tools.network import validate_public_http_url
from mate.tools.registry import Registry


def test_memory_store_roundtrip_and_recall(tmp_path: Path) -> None:
    memory = MemoryStore(tmp_path / "memory.db")
    fact_id = memory.add_fact("Rao is building the MATE personal assistant", "project")
    assert fact_id > 0
    results = memory.recall("personal assistant")
    assert results and results[0]["category"] == "project"
    assert "MATE" in results[0]["fact"]
    memory.add_message("test", "user", "Remember this line")
    assert memory.history("test")[0]["content"] == "Remember this line"


@pytest.mark.asyncio
async def test_filesystem_tool_rejects_paths_outside_workspace() -> None:
    tool = FileReadTool()
    with pytest.raises(ValueError, match="inside the MATE workspace"):
        await tool.run(path="../../outside.txt")


def test_network_tools_block_local_and_non_http_targets() -> None:
    with pytest.raises(ValueError, match="destinations are blocked"):
        validate_public_http_url("http://127.0.0.1:8000/admin")
    with pytest.raises(ValueError, match="public http"):
        validate_public_http_url("file:///etc/passwd")


class FakeApprovalTool(Tool):
    name = "publish_preview"
    description = "Fake publish for testing approval flow."
    needs_approval = True
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}

    def __init__(self) -> None:
        self.calls = 0

    async def run(self, **kwargs):
        self.calls += 1
        return f"Published preview: {kwargs['text']}"


class FakeBrain:
    def __init__(self) -> None:
        self.calls = 0
        self.fast_modes: list[bool] = []

    async def chat(self, messages, tools=None, fast=False, model=None):
        self.calls += 1
        self.fast_modes.append(fast)
        if self.calls == 1:
            return BrainResponse("", [ToolCall("publish_preview", {"text": "hello"})], "fake")
        return BrainResponse("The preview is published.", [], "fake")


@pytest.mark.asyncio
async def test_external_action_waits_for_approval_then_continues() -> None:
    registry = Registry()
    registry.register(FakeApprovalTool())
    brain = FakeBrain()
    agent = Agent(brain=brain, registry=registry)

    response = await agent.run("Publish a preview", session_id="approval-test")
    assert response["pending_approval"]["tool"] == "publish_preview"
    assert brain.calls == 1

    completed = await agent.approve(response["pending_approval"]["id"])
    assert completed["ok"] is True
    assert completed["result"] == "Published preview: hello"
    assert completed["continuation"]["reply"] == "The preview is published."
    assert brain.calls == 2
    assert not agent.pending


@pytest.mark.asyncio
async def test_fast_voice_mode_persists_across_approval_continuation() -> None:
    registry = Registry()
    registry.register(FakeApprovalTool())
    brain = FakeBrain()
    agent = Agent(brain=brain, registry=registry)

    response = await agent.run("Publish a preview", session_id="fast-voice-test", fast_mode=True)

    assert response["pending_approval"] is not None
    pending = agent.pending[response["pending_approval"]["id"]]
    assert pending.fast_mode is True
    await agent.approve(pending.approval_id)
    assert brain.fast_modes == [True, True]


@pytest.mark.asyncio
async def test_approval_expiry_fails_closed_and_is_audited(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = Registry()
    registry.register(FakeApprovalTool())
    agent = Agent(brain=FakeBrain(), registry=registry)
    events: list[tuple[str, str, str, str]] = []
    monkeypatch.setattr(
        "mate.agent.store.add_activity",
        lambda session, event, tool="", correlation="": events.append((session, event, tool, correlation)),
    )

    response = await agent.run("Publish a preview", session_id="expiry-test")
    approval = response["pending_approval"]
    monkeypatch.setattr("mate.agent.time.time", lambda: approval["expires_at"] + 1)

    result = await agent.approve(approval["id"])

    assert result["ok"] is False
    assert "expired" in result["message"]
    assert not agent.pending
    assert [event[1] for event in events] == ["approval_requested", "approval_expired"]
    assert all(event[0] == "expiry-test" for event in events)


@pytest.mark.asyncio
async def test_rejection_is_audited_and_never_runs_the_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = Registry()
    tool = FakeApprovalTool()
    registry.register(tool)
    agent = Agent(brain=FakeBrain(), registry=registry)
    events: list[str] = []
    monkeypatch.setattr(
        "mate.agent.store.add_activity",
        lambda _session, event, _tool="", _correlation="": events.append(event),
    )
    response = await agent.run("Publish a preview", session_id="reject-test")
    approval_id = response["pending_approval"]["id"]

    assert agent.reject(approval_id)
    assert not agent.reject(approval_id)
    assert tool.calls == 0
    assert events == ["approval_requested", "approval_rejected"]


def test_activity_store_persists_only_bounded_metadata(tmp_path: Path) -> None:
    memory = MemoryStore(tmp_path / "activity.db")
    memory.add_activity("session-one", "tool_started", "shell", "approval-1")
    memory.add_activity("session-two", "tool_succeeded", "web_search", "")

    events = memory.recent_activity("session-one")

    assert len(events) == 1
    assert events[0]["event"] == "tool_started"
    assert events[0]["tool_name"] == "shell"
    assert "arguments" not in events[0]
    assert memory.recent_activity("session-two")[0]["tool_name"] == "web_search"
    with pytest.raises(ValueError, match="Unsupported activity"):
        memory.add_activity("session-one", "raw_prompt", "", "")
