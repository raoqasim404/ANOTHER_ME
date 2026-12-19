"""Tool base class — every capability MATE has is a Tool."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, ClassVar


class Tool(ABC):
    name: str = "tool"
    description: str = ""
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}
    needs_approval: bool = False

    def requires_approval_for(self, arguments: dict[str, Any]) -> bool:
        """Allow low-risk tools to request approval only for consequential arguments."""
        return self.needs_approval

    @abstractmethod
    async def run(self, **kwargs: Any) -> str:
        """Execute the tool and return a string observation."""

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }
