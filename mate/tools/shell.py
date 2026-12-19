"""Shell tool — run commands (approval-gated)."""
from __future__ import annotations

import asyncio
from typing import Any, ClassVar

from mate.tools.base import Tool


class ShellTool(Tool):
    name = "shell"
    description = "Run a shell command and return stdout+stderr. Use for git, python, npm, etc."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"command": {"type": "string"}, "timeout": {"type": "integer", "default": 60}}, "required": ["command"]}
    needs_approval = True

    async def run(self, **kwargs: Any) -> str:
        cmd = kwargs["command"]
        timeout = int(kwargs.get("timeout", 60))
        try:
            proc = await asyncio.create_subprocess_shell(
                cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            result = (out.decode(errors="replace") + err.decode(errors="replace")).strip()
            return result[:15000] or "(no output)"
        except asyncio.TimeoutError:
            return f"ERROR: command timed out after {timeout}s: {cmd}"
        except Exception as e:  # noqa: BLE001
            return f"ERROR: {e}"
