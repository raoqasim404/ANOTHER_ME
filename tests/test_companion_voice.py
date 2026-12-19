from __future__ import annotations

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
    assert seen == [(approval, "List my project files")]
    assert client.calls[-1] == (
        "http://127.0.0.1:8000/api/approve",
        {"approval_id": "approval-1"},
    )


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
