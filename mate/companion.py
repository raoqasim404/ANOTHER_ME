"""Optional Windows tray companion for managing the local MATE web service."""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from mate.config import settings


class MateServerController:
    """Start/stop only a server process owned by this tray companion."""

    def __init__(self) -> None:
        if settings.mate_host not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("MATE Companion only supports loopback; it will not expose the unauthenticated API.")
        host = "[::1]" if settings.mate_host == "::1" else "127.0.0.1"
        self.base_url = f"http://{host}:{settings.mate_port}"
        self._process: subprocess.Popen[Any] | None = None
        self.log_path = Path(settings.mate_data_dir).expanduser() / "logs" / "companion-server.log"

    def _is_ready(self) -> bool:
        try:
            request = urllib.request.Request(f"{self.base_url}/api/health", method="GET")
            with urllib.request.urlopen(request, timeout=1) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def start(self, *, wait_seconds: float = 30) -> str:
        if self._process is not None and self._process.poll() is None:
            return "MATE server is running under this companion."
        if self._is_ready():
            self._process = None
            return "MATE server is already running; attached without taking ownership."

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "mate.server.app:app",
            "--host",
            settings.mate_host,
            "--port",
            str(settings.mate_port),
            "--log-level",
            "info",
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with self.log_path.open("ab") as log_file:
            self._process = subprocess.Popen(
                command,
                cwd=Path.cwd(),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                break
            if self._is_ready():
                return "MATE server started."
            time.sleep(0.25)

        exit_code = self._process.poll()
        self.stop()
        if exit_code is None:
            reason = f"did not become ready within {wait_seconds:g} seconds"
        else:
            reason = f"exited with code {exit_code}"
        raise RuntimeError(f"MATE server {reason}. Check {self.log_path} for details.")

    def stop(self) -> str:
        process = self._process
        self._process = None
        if process is None or process.poll() is not None:
            return "No companion-owned MATE server to stop."
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        return "Companion-owned MATE server stopped."

    @property
    def status(self) -> str:
        return "Online" if self._is_ready() else "Offline"


def run_companion() -> None:
    """Run the Windows tray UI; dependencies are optional and loaded on demand."""
    if sys.platform != "win32":
        raise RuntimeError("The MATE tray companion currently supports Windows only.")
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError('Install the tray extras with `python -m pip install -e ".[desktop]"`.') from exc

    controller = MateServerController()
    state = {"message": "Starting MATE…"}
    try:
        state["message"] = controller.start()
    except (RuntimeError, OSError) as exc:  # Keep the tray open so the user can inspect/retry.
        state["message"] = str(exc)

    image = Image.new("RGBA", (64, 64), (10, 14, 20, 255))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((7, 7, 57, 57), radius=15, fill=(142, 224, 195, 255))
    draw.text((21, 18), "M", fill=(10, 20, 20, 255))

    def refresh(icon: Any) -> None:
        icon.title = f"MATE · {controller.status}"
        icon.update_menu()

    def open_mate(icon: Any, _item: Any) -> None:
        try:
            state["message"] = controller.start()
            webbrowser.open(f"{controller.base_url}/")
        except Exception as exc:  # noqa: BLE001
            state["message"] = str(exc)
        refresh(icon)

    def start_mate(icon: Any, _item: Any) -> None:
        try:
            state["message"] = controller.start()
        except Exception as exc:  # noqa: BLE001
            state["message"] = str(exc)
        refresh(icon)

    def stop_mate(icon: Any, _item: Any) -> None:
        state["message"] = controller.stop()
        refresh(icon)

    def restart_mate(icon: Any, _item: Any) -> None:
        controller.stop()
        start_mate(icon, _item)

    def quit_companion(icon: Any, _item: Any) -> None:
        controller.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open MATE", open_mate, default=True),
        pystray.MenuItem("Start MATE server", start_mate),
        pystray.MenuItem("Stop MATE server", stop_mate),
        pystray.MenuItem("Restart MATE server", restart_mate),
        pystray.MenuItem(lambda _item: state["message"], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit companion", quit_companion),
    )
    icon = pystray.Icon("MATE", image, f"MATE · {controller.status}", menu)
    icon.run()
