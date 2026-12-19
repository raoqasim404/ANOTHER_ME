from __future__ import annotations

import subprocess
import sys

import pytest

from mate.native_app import run_native_app


def test_native_app_refuses_non_windows_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mate.native_app.sys.platform", "linux")

    with pytest.raises(RuntimeError, match="supports Windows"):
        run_native_app()


def test_native_app_module_entrypoint_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "mate.native_app"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "supports Windows" in result.stderr
