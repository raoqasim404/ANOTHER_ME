from __future__ import annotations

from types import SimpleNamespace

import pytest

from mate.tools.desktop import (
    DesktopActionTool,
    DesktopInspectTool,
    _control_name,
    _find_exact_control,
)
from mate.tools.registry import build_default_registry


class FakeControl:
    def __init__(self, name: str, control_type: str, automation_id: str = "") -> None:
        self.element_info = SimpleNamespace(
            name=name,
            control_type=control_type,
            automation_id=automation_id,
            is_password=False,
        )

    def window_text(self) -> str:
        return self.element_info.name

    def is_visible(self) -> bool:
        return True

    def is_enabled(self) -> bool:
        return True


class FakeWindow:
    def __init__(self, controls: list[FakeControl]) -> None:
        self._controls = controls

    def descendants(self) -> list[FakeControl]:
        return self._controls


def test_windows_registry_adds_desktop_tools_only_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mate.tools.registry.platform.system", lambda: "Windows")
    names = build_default_registry().names()
    assert "desktop_inspect" in names
    assert "desktop_action" in names


def test_low_risk_desktop_tasks_skip_redundant_approval() -> None:
    inspect = DesktopInspectTool()
    action = DesktopActionTool()
    assert not inspect.requires_approval_for({})
    assert not action.requires_approval_for({"action": "launch_app", "app": "notepad"})
    assert action.requires_approval_for({"action": "click"})
    assert action.requires_approval_for({"action": "set_text"})
    assert "launch_app" in DesktopActionTool.parameters["properties"]["action"]["enum"]


def test_control_lookup_uses_unique_exact_uia_identity() -> None:
    control = FakeControl("Save", "Button", "SaveButton")
    assert _find_exact_control(FakeWindow([control]), "Save", "Button", "SaveButton") is control


def test_edit_control_values_are_never_used_as_accessible_names() -> None:
    edit = FakeControl("typed secret", "Edit", "PasswordBox")
    assert _control_name(edit) == ""


def test_text_entry_requires_an_exact_automation_id() -> None:
    with pytest.raises(ValueError, match="AutomationId"):
        DesktopActionTool._execute(
            {
                "action": "set_text",
                "window_title": "Sign in",
                "control_name": "Password",
                "control_type": "Edit",
                "value": "secret",
            }
        )


def test_ambiguous_desktop_controls_fail_closed() -> None:
    window = FakeWindow([FakeControl("Send", "Button"), FakeControl("Send", "Button")])
    with pytest.raises(ValueError, match="found 2"):
        _find_exact_control(window, "Send", "Button")


def test_desktop_tool_reports_unsupported_host_without_optional_imports() -> None:
    import asyncio

    result = asyncio.run(DesktopInspectTool().run())
    assert "Windows" in result


def test_desktop_inspect_reports_empty_window_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mate.tools.desktop._desktop", lambda: SimpleNamespace(windows=list))
    assert DesktopInspectTool._inspect({}) == "No visible titled windows were found."


def test_desktop_action_launch_allowlist_is_fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr("mate.tools.desktop.subprocess.Popen", lambda command, **_kwargs: calls.append(command))

    result = DesktopActionTool._execute({"action": "launch_app", "app": "notepad"})

    assert calls == [["notepad.exe"]]
    assert "Notepad" in result or "notepad" in result
    with pytest.raises(ValueError, match="allowlist"):
        DesktopActionTool._execute({"action": "launch_app", "app": "powershell"})
