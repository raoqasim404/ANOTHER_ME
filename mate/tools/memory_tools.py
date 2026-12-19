"""Memory tools — let the agent store/recall long-term facts."""
from __future__ import annotations

from typing import Any, ClassVar

from mate.tools.base import Tool


class MemoryStoreTool(Tool):
    name = "memory_store"
    description = "Store a durable fact about the user (preference, project, person, decision)."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"fact": {"type": "string"}, "category": {"type": "string", "default": "general"}}, "required": ["fact"]}

    async def run(self, **kwargs: Any) -> str:
        from mate.memory.store import store

        store.add_fact(kwargs["fact"], kwargs.get("category", "general"))
        return f"Stored: {kwargs['fact']}"


class MemoryRecallTool(Tool):
    name = "memory_recall"
    description = "Recall stored facts about the user relevant to a query."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    async def run(self, **kwargs: Any) -> str:
        from mate.memory.store import store

        facts = store.recall(kwargs["query"], limit=8)
        if not facts:
            return "(no relevant memories)"
        return "\n".join(f"- [{f['category']}] {f['fact']}" for f in facts)
