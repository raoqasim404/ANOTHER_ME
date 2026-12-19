from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mate.tools.mcp import MCPToolManager, _ConnectedServer, _server_environment


class FakeSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> SimpleNamespace:
        self.calls.append((name, arguments))
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="preview ready")],
            structuredContent=None,
            isError=False,
        )


@pytest.mark.asyncio
async def test_mcp_manager_only_registers_allowlisted_tools_and_forces_freefall_dry_run(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "mcp.json"
    config_path.write_text(
        json.dumps(
            {
                "servers": [
                    {
                        "name": "freefall",
                        "command": "freefall-test",
                        "allow_tools": ["freefall_run_task", "freefall_tasks", "freefall_act"],
                        "no_approval_tools": ["freefall_tasks"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    manager = MCPToolManager(config_path)
    session = FakeSession()
    server_config = SimpleNamespace(
        name="freefall",
        allow_tools=frozenset({"freefall_run_task", "freefall_tasks", "freefall_act"}),
        no_approval_tools=frozenset({"freefall_tasks"}),
    )
    available = {
        name: SimpleNamespace(
            name=name,
            description=f"{name} description",
            inputSchema={"type": "object", "properties": {"text": {"type": "string"}}},
        )
        for name in server_config.allow_tools
    }
    worker = SimpleNamespace(call=session.call_tool)
    connected = _ConnectedServer(server_config, worker, available)

    async def fake_connect(_config: Any) -> _ConnectedServer:
        manager._servers["freefall"] = connected
        return connected

    manager._connect = fake_connect  # type: ignore[method-assign]
    tools = await manager.load_tools()

    assert {tool.name for tool in tools} == {
        "mcp_freefall_freefall_run_task",
        "mcp_freefall_freefall_tasks",
        "mcp_freefall_freefall_act",
    }
    by_name = {tool.name: tool for tool in tools}
    assert by_name["mcp_freefall_freefall_run_task"].requires_approval_for({"text": "test"})
    assert not by_name["mcp_freefall_freefall_tasks"].requires_approval_for({})
    assert by_name["mcp_freefall_freefall_act"].requires_approval_for({})

    result = await by_name["mcp_freefall_freefall_run_task"].run(text="Inspect the window")

    assert result == "preview ready"
    called_name, arguments = session.calls[0]
    assert called_name == "freefall_run_task"
    assert arguments == {
        "text": "Inspect the window",
        "mode": "dry-run",
        "provider": "ollama:qwen3:8b",
        "decider": "local",
    }


def test_mcp_environment_does_not_inherit_unrelated_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "/safe/bin")
    monkeypatch.setenv("OPENAI_API_KEY", "do-not-forward")
    monkeypatch.setenv("USERPROFILE", "C:/Users/owner")

    env = _server_environment({"CUSTOM_TOKEN": "explicitly-configured"})

    assert env["PATH"] == "/safe/bin"
    assert env["USERPROFILE"] == "C:/Users/owner"
    assert "OPENAI_API_KEY" not in env
    assert env["CUSTOM_TOKEN"] == "explicitly-configured"


@pytest.mark.asyncio
async def test_mcp_manager_rejects_unbounded_or_invalid_server_configs(tmp_path: Path) -> None:
    config_path = tmp_path / "mcp.json"
    config_path.write_text(
        json.dumps([{"name": "unrestricted", "command": "server", "args": []}]),
        encoding="utf-8",
    )
    manager = MCPToolManager(config_path)

    tools = await manager.load_tools()

    assert tools == []
    assert manager.errors
    assert "allow at least one tool" in manager.errors[0]
