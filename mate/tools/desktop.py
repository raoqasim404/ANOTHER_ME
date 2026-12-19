"""Approval-gated Windows desktop actions using named UI Automation controls."""
from __future__ import annotations

import asyncio
import logging
import platform
import subprocess
from typing import Any, ClassVar

from mate.tools.base import Tool

_APP_COMMANDS: dict[str, list[str]] = {
    "calculator": ["calc.exe"],
    "edge": ["msedge.exe"],
    "explorer": ["explorer.exe"],
    "notepad": ["notepad.exe"],
}
_CONTROL_TYPES = {"Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem", "TabItem", "Text"}
log = logging.getLogger(__name__)


def _desktop():
    if platform.system() != "Windows":
        raise RuntimeError("Desktop automation is available only in the Windows companion.")
    try:
        from pywinauto import Desktop
    except ImportError as exc:
        raise RuntimeError('Install Windows desktop support with `python -m pip install -e ".[desktop]"`.') from exc
    return Desktop(backend="uia")


def _visible_windows(desktop: Any) -> list[Any]:
    result = []
    for window in desktop.windows():
        try:
            if window.is_visible() and window.window_text().strip():
                result.append(window)
        except Exception:
            log.debug("Skipping a window that disappeared during enumeration", exc_info=True)
            continue
    return result


def _find_exact_window(desktop: Any, title: str) -> Any:
    if not title or len(title) > 160:
        raise ValueError("Provide the exact visible window title (up to 160 characters).")
    matches = [window for window in _visible_windows(desktop) if window.window_text().strip() == title]
    if len(matches) != 1:
        raise ValueError(f"Expected one visible window titled {title!r}; found {len(matches)}. Inspect windows first.")
    return matches[0]


def _control_name(control: Any) -> str:
    """Use accessible names; never fall back to an Edit field's current value."""
    control_type = str(control.element_info.control_type or "")
    if control_type == "Edit":
        return ""  # Edit names can expose typed contents; use an AutomationId to target safely.
    name = str(control.element_info.name or "").strip()
    return name or control.window_text().strip()


def _find_exact_control(window: Any, name: str, control_type: str, automation_id: str = "") -> Any:
    if control_type not in _CONTROL_TYPES:
        raise ValueError(f"Unsupported control type {control_type!r}.")
    if len(name) > 200 or len(automation_id) > 160 or not (name or automation_id):
        raise ValueError("Provide an exact accessible control name or AutomationId.")
    matches = []
    for control in window.descendants():
        try:
            info = control.element_info
            name_matches = not name or _control_name(control) == name
            id_matches = not automation_id or str(info.automation_id or "") == automation_id
            if (
                name_matches
                and id_matches
                and info.control_type == control_type
                and control.is_visible()
                and control.is_enabled()
            ):
                matches.append(control)
        except Exception:
            log.debug("Skipping a control that disappeared during lookup", exc_info=True)
            continue
    if len(matches) != 1:
        raise ValueError(
            f"Expected one enabled visible {control_type} named {name!r}; found {len(matches)}. "
            "Inspect the window again; ambiguous targets are never guessed."
        )
    return matches[0]


class DesktopInspectTool(Tool):
    name = "desktop_inspect"
    description = (
        "List visible Windows apps or inspect the named window's UI Automation controls when needed for the user's requested desktop task. "
        "This reads control labels; it does not take screenshots. Use an exact visible window title."
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "window_title": {"type": "string", "description": "Exact visible title; omit to list windows."},
            "max_controls": {"type": "integer", "minimum": 1, "maximum": 80, "default": 50},
        },
        "additionalProperties": False,
    }
    needs_approval = False

    async def run(self, **kwargs: Any) -> str:
        try:
            return await asyncio.to_thread(self._inspect, kwargs)
        except Exception as exc:  # noqa: BLE001 - report UIA errors as tool observations, not server failures.
            return f"Desktop inspection failed: {type(exc).__name__}: {exc}"

    @staticmethod
    def _inspect(kwargs: dict[str, Any]) -> str:
        desktop = _desktop()
        windows = _visible_windows(desktop)
        title = kwargs.get("window_title")
        if not title:
            if not windows:
                return "No visible titled windows were found."
            return "Visible windows:\n" + "\n".join(
                f"- {window.window_text().strip()}" for window in windows[:80]
            )

        window = _find_exact_window(desktop, str(title))
        limit = max(1, min(80, int(kwargs.get("max_controls", 50))))
        rows: list[str] = []
        for control in window.descendants():
            try:
                if not control.is_visible():
                    continue
                control_type = str(control.element_info.control_type or "Unknown")
                name = _control_name(control)
                automation_id = str(control.element_info.automation_id or "")
                if not name and not automation_id:
                    continue
                # Never expose the current contents of editable fields during inspection.
                if control_type == "Edit":
                    name = name or "(editable field; value not read)"
                    if getattr(control.element_info, "is_password", False):
                        name = "(password field; value and edits blocked)"
                rows.append(
                    f"- type={control_type}; name={name[:160]!r}; automation_id={automation_id[:100]!r}"
                )
                if len(rows) >= limit:
                    break
            except Exception:
                log.debug("Skipping a control that disappeared during inspection", exc_info=True)
                continue
        return f"Window: {title}\nUI Automation controls:\n" + ("\n".join(rows) or "(no named controls found)")


class DesktopActionTool(Tool):
    name = "desktop_action"
    description = (
        "Perform one bounded Windows desktop action: launch one built-in app from the fixed allowlist without an extra confirmation, "
        "or click one uniquely matched named UI Automation control or set text in one non-password Edit control by exact AutomationId, which requires approval. "
        "Never guess window/control names; inspect first."
    )
    parameters: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["launch_app", "click", "set_text"]},
            "app": {"type": "string", "enum": sorted(_APP_COMMANDS)},
            "window_title": {"type": "string", "maxLength": 160},
            "control_name": {"type": "string", "maxLength": 200},
            "automation_id": {"type": "string", "maxLength": 160},
            "control_type": {"type": "string", "enum": sorted(_CONTROL_TYPES)},
            "value": {"type": "string", "maxLength": 4000, "description": "Text to set in a named Edit control."},
        },
        "required": ["action"],
        "additionalProperties": False,
    }
    needs_approval = False

    def requires_approval_for(self, arguments: dict[str, Any]) -> bool:
        return arguments.get("action") in {"click", "set_text"}

    async def run(self, **kwargs: Any) -> str:
        try:
            return await asyncio.to_thread(self._execute, kwargs)
        except Exception as exc:  # noqa: BLE001 - return recoverable desktop errors to the agent.
            return f"Desktop action failed: {type(exc).__name__}: {exc}"

    @staticmethod
    def _execute(kwargs: dict[str, Any]) -> str:
        action = str(kwargs.get("action", ""))
        if action == "launch_app":
            app = str(kwargs.get("app", ""))
            command = _APP_COMMANDS.get(app)
            if command is None:
                raise ValueError(f"App {app!r} is not in the launch allowlist: {', '.join(sorted(_APP_COMMANDS))}.")
            subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return f"Launched allowlisted Windows app: {app}."

        if action not in {"click", "set_text"}:
            raise ValueError("Choose launch_app, click, or set_text.")
        window_title = str(kwargs.get("window_title", ""))
        control_name = str(kwargs.get("control_name", ""))
        automation_id = str(kwargs.get("automation_id", ""))
        control_type = str(kwargs.get("control_type", ""))
        if action == "set_text" and control_type != "Edit":
            raise ValueError("set_text is restricted to an Edit control.")
        if action == "set_text" and not automation_id:
            raise ValueError("set_text requires the exact UI AutomationId; editable field names/values are not used.")

        desktop = _desktop()
        window = _find_exact_window(desktop, window_title)
        control = _find_exact_control(window, control_name, control_type, automation_id)
        if action == "click":
            invoke = getattr(control, "invoke", None) or getattr(control, "click", None)
            if not callable(invoke):
                raise ValueError("This UIA control has no safe invoke pattern; no coordinate click was attempted.")
            invoke()  # Prefer a named UIA control pattern; never click guessed screen coordinates.
            return f"Invoked the uniquely matched {control_type} {control_name!r} in {window_title!r}."
        if getattr(control.element_info, "is_password", False):
            raise ValueError("Password fields are intentionally blocked; use a secure, dedicated integration instead.")
        value = kwargs.get("value")
        if not isinstance(value, str) or len(value) > 4000:
            raise ValueError("Provide text of at most 4,000 characters.")
        control.set_edit_text(value)
        return f"Set text in the uniquely matched Edit control {control_name!r} in {window_title!r}."
