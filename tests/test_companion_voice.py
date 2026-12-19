from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import Any

import pytest

from mate.companion import GlobalPushToTalk


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload
        self.is_success = True
        self.status_code = 200

    def json(self) -> dict[str, Any]:
        return self._payload


class FakeClient:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = iter(responses)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def post(self, url: str, *, json: dict[str, Any]) -> FakeResponse:
        self.calls.append((url, json))
        return FakeResponse(next(self.responses))


def _voice_controller() -> GlobalPushToTalk:
    voice = object.__new__(GlobalPushToTalk)
    voice.server = SimpleNamespace(base_url="http://127.0.0.1:8000")
    voice.session_id = "windows-companion"
    return voice


def test_companion_requires_matching_approval_before_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval = {"id": "approval-1", "tool": "shell", "arguments": {"command": "dir"}}
    client = FakeClient(
        [
            {"reply": "Needs approval", "pending_approval": approval},
            {"continuation": {"reply": "Directory listed", "pending_approval": None}},
        ]
    )
    seen: list[tuple[dict[str, Any], str]] = []

    def approve(pending: dict[str, Any], transcript: str) -> bool:
        seen.append((pending, transcript))
        return True

    monkeypatch.setattr(GlobalPushToTalk, "_confirm_action", staticmethod(approve))
    reply = _voice_controller()._chat_and_approve(client, "List my project files")  # type: ignore[arg-type]

    assert reply == "Directory listed"
    assert client.calls[0][1]["fast_mode"] is True
    assert seen == [(approval, "List my project files")]
    assert client.calls[-1] == (
        "http://127.0.0.1:8000/api/approve",
        {"approval_id": "approval-1"},
    )


def test_voice_completion_shows_transcript_and_reply_in_tray(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeIcon:
        def __init__(self) -> None:
            self.notifications: list[str] = []

        def notify(self, message: str, _title: str) -> None:
            self.notifications.append(message)

        def update_menu(self) -> None:
            pass

    class FakeHttpClient:
        def __enter__(self) -> Any:
            return self

        def __exit__(self, *_args: object) -> None:
            pass

        def post(self, *_args: Any, **_kwargs: Any) -> FakeResponse:
            return FakeResponse({"text": "Open my notes", "language": "en"})

    icon = FakeIcon()
    voice = _voice_controller()
    voice.icon = icon
    voice.state = {}
    voice._lock = threading.Lock()
    voice._busy = True
    monkeypatch.setattr("mate.companion.httpx.Client", lambda **_kwargs: FakeHttpClient())
    monkeypatch.setattr("mate.companion._tray_image", lambda _recording=False: None)
    monkeypatch.setattr(GlobalPushToTalk, "_speak", staticmethod(lambda *_args: None))
    monkeypatch.setattr(voice, "_chat_and_approve", lambda _client, _text: "I opened your notes.")

    voice._process_clip([bytes(32000)], 16000)

    assert any("I heard" in message and "Open my notes" in message for message in icon.notifications)
    assert any("Reply spoken" in message and "I opened your notes" in message for message in icon.notifications)
    assert voice.state["message"].startswith("Reply spoken")
    assert voice._busy is False


def test_companion_does_not_report_expired_approval_as_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval = {"id": "approval-expired", "tool": "shell", "arguments": {"command": "dir"}}
    client = FakeClient([
        {"reply": "Needs approval", "pending_approval": approval},
        {"ok": False, "message": "Approval expired; ask MATE to propose the action again."},
    ])
    monkeypatch.setattr(GlobalPushToTalk, "_confirm_action", staticmethod(lambda *_args: True))

    with pytest.raises(RuntimeError, match="Approval expired"):
        _voice_controller()._chat_and_approve(client, "List files")  # type: ignore[arg-type]


def test_companion_rejects_action_when_confirmation_is_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    approval = {"id": "approval-2", "tool": "shell", "arguments": {"command": "del file"}}
    client = FakeClient([{"reply": "Needs approval", "pending_approval": approval}, {"ok": True}])
    monkeypatch.setattr(GlobalPushToTalk, "_confirm_action", staticmethod(lambda *_args: False))

    reply = _voice_controller()._chat_and_approve(client, "Delete that file")  # type: ignore[arg-type]

    assert "cancelled" in reply
    assert client.calls[-1] == (
        "http://127.0.0.1:8000/api/reject",
        {"approval_id": "approval-2"},
    )
