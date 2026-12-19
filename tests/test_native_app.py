from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any

import pytest

from mate.native_app import run_native_app


def test_native_app_uses_a_standalone_webview_window(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, Any] = {}

    class FakeController:
        base_url = "http://127.0.0.1:8000"

        def __init__(self) -> None:
            calls["controller"] = self

        def start(self) -> str:
            return "ready"

        def stop(self) -> str:
            calls["stopped"] = True
            return "stopped"

    class FakePage:
        def __init__(self) -> None:
            self.status = 200
            self.headers = {"Content-Type": "text/html"}

        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_args: object) -> None:
            pass

    fake_webview = SimpleNamespace(
        create_window=lambda *args, **kwargs: calls.update(window=(args, kwargs)),
        start=lambda **kwargs: calls.update(gui=kwargs.get("gui")),
    )
    monkeypatch.setattr("mate.native_app.sys.platform", "win32")
    monkeypatch.setattr("mate.native_app.MateServerController", FakeController)
    monkeypatch.setattr("mate.native_app.importlib.util.find_spec", lambda _name: object())
    monkeypatch.setattr("mate.native_app.urllib.request.urlopen", lambda *_args, **_kwargs: FakePage())
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    run_native_app()

    assert calls["window"][0][0] == "MATE · Another Me"
    assert calls["window"][0][1] == "http://127.0.0.1:8000/?session=windows-companion"
    assert calls["gui"] == "edgechromium"
    assert calls["stopped"] is True
