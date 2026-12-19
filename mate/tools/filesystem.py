"""Filesystem tools — read/write/list within the workspace."""
from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

from mate.tools.base import Tool

WORKSPACE = Path.cwd()


def _safe(path: str) -> Path:
    p = (WORKSPACE / path).resolve()
    try:
        p.relative_to(WORKSPACE.resolve())
    except ValueError as exc:
        raise ValueError("Path must stay inside the MATE workspace") from exc
    return p


class FileReadTool(Tool):
    name = "file_read"
    description = "Read a text file from the workspace."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    async def run(self, **kwargs: Any) -> str:
        p = _safe(kwargs["path"])
        if not p.exists():
            return f"ERROR: file not found: {p}"
        text = p.read_text(encoding="utf-8", errors="replace")
        return text[:20000] + ("\n…[truncated]" if len(text) > 20000 else "")


class FileWriteTool(Tool):
    name = "file_write"
    description = "Write text to a file in the workspace (creates parent dirs)."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}

    needs_approval = True

    async def run(self, **kwargs: Any) -> str:
        p = _safe(kwargs["path"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(kwargs["content"], encoding="utf-8")
        return f"Wrote {len(kwargs['content'])} chars to {p}"


class ListDirTool(Tool):
    name = "list_dir"
    description = "List files in a directory."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"path": {"type": "string", "default": "."}}}

    async def run(self, **kwargs: Any) -> str:
        p = _safe(kwargs.get("path", "."))
        if not p.exists():
            return f"ERROR: not found: {p}"
        items = sorted(x.name + ("/" if x.is_dir() else "") for x in p.iterdir())
        return "\n".join(items[:200]) or "(empty)"
