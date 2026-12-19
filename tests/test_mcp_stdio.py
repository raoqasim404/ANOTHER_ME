from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from mate.tools.mcp import MCPToolManager


@pytest.mark.asyncio
async def test_mcp_manager_connects_to_stdio_server_and_invokes_allowlisted_tool(
    tmp_path: Path,
) -> None:
    pytest.importorskip("mcp")
    server_script = tmp_path / "fixture_server.py"
    server_script.write_text(
        "from mcp.server.fastmcp import FastMCP\n"
        "server = FastMCP('fixture')\n"
        "@server.tool()\n"
        "def echo(text: str) -> str:\n"
        "    return 'echo:' + text\n"
        "server.run()\n",
        encoding="utf-8",
    )
    config_path = tmp_path / "mcp.json"
    config_path.write_text(
        json.dumps(
            {
                "servers": [
                    {
                        "name": "fixture",
                        "command": sys.executable,
                        "args": [str(server_script)],
                        "allow_tools": ["echo"],
                        "no_approval_tools": ["echo"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    manager = MCPToolManager(config_path)

    tools = await manager.load_tools()
    assert [tool.name for tool in tools] == ["mcp_fixture_echo"]
    assert await tools[0].run(text="hello") == "echo:hello"
    await manager.close()
