"""System info tool — knows your machine."""
from __future__ import annotations

import platform
import shutil
from typing import Any, ClassVar

from mate.tools.base import Tool


class SystemInfoTool(Tool):
    name = "system_info"
    description = "Get CPU, RAM, disk, OS info for this machine."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}

    async def run(self, **kwargs: Any) -> str:
        try:
            import psutil  # type: ignore
        except ImportError:
            psutil = None  # type: ignore
        lines = [
            f"OS: {platform.system()} {platform.release()} ({platform.version()})",
            f"Machine: {platform.machine()}",
            f"Processor: {platform.processor() or 'unknown'}",
            f"Python: {platform.python_version()}",
            f"Disk free: {shutil.disk_usage('.').free // (1024**3)} GB",
        ]
        if psutil:
            vm = psutil.virtual_memory()
            lines.append(f"RAM: {vm.total // (1024**3)} GB total, {vm.percent}% used")
            lines.append(f"CPU: {psutil.cpu_count()} cores")
        return "\n".join(lines)
