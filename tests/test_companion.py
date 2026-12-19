from __future__ import annotations

import io
import threading
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mate.companion import GlobalPushToTalk, MateServerController


class FakeTrayIcon:
    def __init__(self) -> None:
        self.notifications: list[str] = []
        self.title = ""
        self.icon = None

    def notify(self, message: str, _title: str) -> None:
        self.notifications.append(message)

    def update_menu(self) -> None:
        pass


def test_companion_attaches_to_existing_server_without_owning_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = MateServerController()
    monkeypatch.setattr(controller, "_is_ready", lambda: True)

    message = controller.start()

    assert "already running" in message
    assert "without taking ownership" in message
    assert controller.stop() == "No companion-owned MATE server to stop."


def test_companion_starts_and_stops_only_its_managed_server(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    controller = MateServerController()
    controller.log_path = tmp_path / "logs" / "server.log"
    ready = iter((False, True))
    monkeypatch.setattr(controller, "_is_ready", lambda: next(ready))

    class FakeProcess:
        terminated = False

        def poll(self) -> int | None:
            return 0 if self.terminated else None

        def terminate(self) -> None:
            self.terminated = True

        def wait(self, timeout: float) -> int:
            assert timeout == 8
            return 0

    process = FakeProcess()
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def fake_popen(command: list[str], **kwargs: Any) -> FakeProcess:
        calls.append((command, kwargs))
        return process

    monkeypatch.setattr("mate.companion.subprocess.Popen", fake_popen)

    assert controller.start() == "MATE server started."
    assert len(calls) == 1
    assert "mate.server.app:app" in calls[0][0]
    assert calls[0][1]["stdin"] == -3  # subprocess.DEVNULL
    assert calls[0][1]["stdout"].closed is True
    assert controller.stop() == "Companion-owned MATE server stopped."
    assert process.terminated


def test_global_push_to_talk_encodes_in_memory_wav() -> None:
    payload = GlobalPushToTalk._wav_bytes([b"\x01\x00\x02\x00"], 16000)

    with wave.open(io.BytesIO(payload), "rb") as audio:
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2
        assert audio.getframerate() == 16000
        assert audio.readframes(2) == b"\x01\x00\x02\x00"


def test_short_push_to_talk_clip_gets_clear_feedback(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeStream:
        def stop(self) -> None:
            pass

        def close(self) -> None:
            pass

    icon = FakeTrayIcon()
    voice = object.__new__(GlobalPushToTalk)
    voice.server = SimpleNamespace(start=lambda: "Ready")
    voice.icon = icon
    voice.state = {}
    voice._lock = threading.Lock()
    voice._stream = FakeStream()
    voice._frames = [bytes(2)]
    voice._sample_rate = 16000
    voice._busy = False
    monkeypatch.setattr("mate.companion._tray_image", lambda _recording=False: None)

    voice.toggle()

    assert voice._busy is False
    assert any("too short" in message.lower() for message in icon.notifications)


def test_companion_refuses_network_exposure(monkeypatch: pytest.MonkeyPatch) -> None:
    from mate.config import settings

    monkeypatch.setattr(settings, "mate_host", "0.0.0.0")
    with pytest.raises(RuntimeError, match="loopback"):
        MateServerController()
