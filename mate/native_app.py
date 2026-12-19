"""Windows desktop-window shell for MATE's local web UI."""
from __future__ import annotations

import ctypes
import importlib.util
import logging
import sys
import urllib.error
import urllib.request

from mate.companion import MateServerController

log = logging.getLogger(__name__)
SESSION_ID = "windows-companion"


def run_native_app() -> None:
    """Open MATE in an app window backed by Windows WebView2, not a browser tab."""
    if sys.platform != "win32":
        raise RuntimeError("The MATE desktop window currently supports Windows only.")

    controller = MateServerController()
    try:
        controller.start()
        try:
            import webview
        except ImportError as exc:
            raise RuntimeError(
                'Install the desktop window dependency with `python -m pip install -e ".[desktop]"`.'
            ) from exc
        if importlib.util.find_spec("clr") is None:
            raise RuntimeError(
                'The WebView2 Python binding is missing. Close MATE, then reinstall with '
                '`python -m pip install -e ".[desktop]"`.'
            )
        page_url = f"{controller.base_url}/?session={SESSION_ID}"
        try:
            with urllib.request.urlopen(f"{controller.base_url}/", timeout=5) as response:
                if response.status != 200 or "text/html" not in response.headers.get("Content-Type", ""):
                    raise RuntimeError("MATE's local UI server did not return an HTML page.")
        except (OSError, urllib.error.URLError) as exc:
            raise RuntimeError(f"MATE's local UI server is not responding: {exc}") from exc

        webview.create_window(
            "MATE · Another Me",
            page_url,
            width=1120,
            height=780,
            min_size=(760, 540),
        )
        webview.start(gui="edgechromium")
    except Exception as exc:
        log.exception("Could not open the MATE desktop window")
        if isinstance(exc, RuntimeError) and "Windows only" in str(exc):
            raise
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                f"MATE could not open its desktop window. {exc}\n\nIf the error mentions Edge/WebView2, install or repair the Microsoft Edge WebView2 Runtime.",
                "MATE · Desktop window",
                0x00000010,
            )
        except Exception as dialog_exc:  # noqa: BLE001 - still surface the original startup error.
            log.debug("Could not show the desktop-app error dialog: %s", dialog_exc)
        raise RuntimeError(str(exc)) from exc
    finally:
        controller.stop()


if __name__ == "__main__":
    run_native_app()
