"""Browser tools — Playwright automation (headless)."""
from __future__ import annotations

from typing import Any, ClassVar

from mate.tools.base import Tool
from mate.tools.network import validate_public_http_url


class BrowserSearchTool(Tool):
    name = "browser_search"
    description = "Open a page in a real browser and extract text (for JS-heavy sites)."
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}

    async def run(self, **kwargs: Any) -> str:
        try:
            url = validate_public_http_url(kwargs["url"])
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context()

                async def guard_route(route):
                    try:
                        validate_public_http_url(route.request.url)
                        await route.continue_()
                    except ValueError:
                        await route.abort()

                await context.route("**/*", guard_route)
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                text = await page.inner_text("body")
                title = await page.title()
                await browser.close()
                return f"[{title}]\n{text[:15000]}"
        except Exception as e:  # noqa: BLE001
            return f"Browser failed (is Playwright installed? run: playwright install chromium): {e}"
