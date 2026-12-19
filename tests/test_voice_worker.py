from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from mate.voice import LocalTranscriber, VoiceTranscriptionError


def test_transcriber_runs_whisper_in_child_process(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append(command)
        assert kwargs["capture_output"] is True
        assert kwargs["encoding"] == "utf-8"
        assert kwargs["errors"] == "replace"
        assert kwargs["timeout"] == 900
        return SimpleNamespace(
            returncode=0,
            stdout='{"text":"hello mate","language":"en","language_probability":0.9}\n',
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = LocalTranscriber().transcribe(tmp_path / "clip.webm", "ur")

    assert result["text"] == "hello mate"
    assert "mate.voice_worker" in calls[0]
    assert str(tmp_path / "clip.webm") == calls[0][-2]
    assert calls[0][-1] == "ur"


def test_transcriber_surfaces_native_worker_crash_without_crashing_parent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def fake_run(_command: list[str], **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            returncode=-1073741819,
            stdout="",
            stderr="Windows fatal exception: access violation",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(VoiceTranscriptionError, match="0xC0000005"):
        LocalTranscriber().transcribe(tmp_path / "clip.webm")
