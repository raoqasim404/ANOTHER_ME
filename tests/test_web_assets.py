from __future__ import annotations

import httpx
import pytest

from mate.server.app import app


@pytest.mark.asyncio
async def test_memory_navigation_is_clickable_and_scripts_load_current_ui() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        page = await client.get("/")
        script = await client.get("/assets/app.js")
        activity = await client.get("/api/activity/web-ui-test")
        invalid_activity = await client.get("/api/activity/not%20a%20session")

    assert activity.status_code == 200
    assert activity.json() == {"events": []}
    assert invalid_activity.status_code == 400
    assert page.status_code == 200
    assert '<button class="nav muted" id="memory-btn">' in page.text
    assert 'id="memory-btn-top"' in page.text
    assert 'src="/assets/app.js?v=0.8.0"' in page.text
    assert 'id="activity-tab"' in page.text
    assert "loadActivity" in script.text
    assert "PERSONAL AGENT · LOCAL PROTOTYPE" in page.text
    assert "YOUR DIGITAL TWIN, ONLINE" not in page.text
    assert script.status_code == 200
    assert "function cleanAssistantText" in script.text
    assert "memory-btn-top" in script.text
    assert "addResponseTiming" in script.text
    assert "performance.now()" in script.text
    assert "serverReachable" in script.text
    assert "MATE is offline" in script.text
    assert 'id="stt-language"' in page.text
    assert '<option value="en">English</option>' in page.text
    assert 'value="ur"' not in page.text
    assert 'id="tts-voice"' in page.text
    assert "X-Mate-Language" in script.text
    assert "autoGainControl: true" in script.text
    assert "requestedSession" in script.text
