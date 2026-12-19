"""Web tools — search + fetch (works offline gracefully)."""
from __future__ import annotations

from typing import Any, ClassVar

import httpx

from mate.tools.base import Tool
from mate.tools.network import validate_public_http_url


class WebSearchTool(Tool):
    name = "web_search"
    description = "Search the web for current information."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}

    async def run(self, **kwargs: Any) -> str:
        q = kwargs["query"]
        # DuckDuckGo HTML endpoint — no API key needed
        try:
            async with httpx.AsyncClient(timeout=20.0, headers={"User-Agent": "MATE/0.1"}) as c:
                r = await c.get("https://html.duckduckgo.com/html/", params={"q": q})
                r.raise_for_status()
                from bs4 import BeautifulSoup

                soup = BeautifulSoup(r.text, "lxml")
                results = []
                for a in soup.select(".result__a")[:5]:
                    title = a.get_text(strip=True)
                    href = a.get("href", "")
                    snippet_el = a.find_next(class_="result__snippet")
                    snippet = snippet_el.get_text(strip=True) if snippet_el else ""
                    results.append(f"- {title}\n  {href}\n  {snippet}")
                return "\n".join(results) or "No results."
        except Exception as e:  # noqa: BLE001
            return f"Web search unavailable: {e}"


class WebFetchTool(Tool):
    name = "web_fetch"
    description = "Fetch a URL and return readable text."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}

    async def run(self, **kwargs: Any) -> str:
        try:
            url = validate_public_http_url(kwargs["url"])
            import trafilatura

            async with httpx.AsyncClient(timeout=30.0, headers={"User-Agent": "MATE/0.1"}) as c:
                r = await c.get(url)
                r.raise_for_status()
                text = trafilatura.extract(r.text) or r.text[:8000]
                return text[:15000]
        except Exception as e:  # noqa: BLE001
            return f"Fetch failed: {e}"
