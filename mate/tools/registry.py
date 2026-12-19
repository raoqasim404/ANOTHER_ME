"""Tool registry — discovers and holds all tools."""
from __future__ import annotations

import platform

from mate.tools.base import Tool


class Registry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self._tools.values()]

    def names(self) -> list[str]:
        return sorted(self._tools.keys())

    def __len__(self) -> int:
        return len(self._tools)


def build_default_registry() -> Registry:
    from mate.tools.browser import BrowserSearchTool
    from mate.tools.filesystem import FileReadTool, FileWriteTool, ListDirTool
    from mate.tools.github_tool import GitHubTool
    from mate.tools.memory_tools import MemoryRecallTool, MemoryStoreTool
    from mate.tools.shell import ShellTool
    from mate.tools.system import SystemInfoTool
    from mate.tools.web import WebFetchTool, WebSearchTool

    reg = Registry()
    for tool in [
        FileReadTool(),
        FileWriteTool(),
        ListDirTool(),
        ShellTool(),
        WebSearchTool(),
        WebFetchTool(),
        BrowserSearchTool(),
        SystemInfoTool(),
        GitHubTool(),
        MemoryStoreTool(),
        MemoryRecallTool(),
    ]:
        reg.register(tool)
    if platform.system() == "Windows":
        from mate.tools.desktop import DesktopActionTool, DesktopInspectTool

        reg.register(DesktopInspectTool())
        reg.register(DesktopActionTool())
    return reg
