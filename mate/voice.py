"""Optional, local speech recognition for push-to-talk commands.

The native CTranslate2 runtime used by faster-whisper can terminate the Python
process on some Windows machines. Run transcription in a short-lived child
process so a native crash cannot take down MATE's web server.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Lock


class VoiceUnavailable(RuntimeError):
    """Raised when the optional local speech-recognition extra is missing."""


class LocalTranscriber:
    """Run local Whisper in an isolated process and persist its model in MATE data."""

    def __init__(self) -> None:
        self._run_lock = Lock()

    def transcribe(self, audio_path: str | Path) -> dict[str, str | float | None]:
        """Transcribe in a child process so native runtime faults don't kill the API."""
        worker = [sys.executable, "-X", "faulthandler", "-m", "mate.voice_worker", str(audio_path)]
        with self._run_lock:
            try:
                completed = subprocess.run(
                    worker,
                    capture_output=True,
                    check=False,
                    text=True,
                    timeout=900,
                    env=os.environ.copy(),
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Local transcription exceeded the 15-minute safety limit.") from exc

        if completed.returncode != 0:
            detail = completed.stderr.strip().splitlines()
            reason = detail[-1] if detail else f"worker exited with code {completed.returncode}"
            if completed.returncode == 3:
                raise VoiceUnavailable(reason)
            raise RuntimeError(f"Isolated local speech recognition failed: {reason}")

        output_lines = [line for line in completed.stdout.splitlines() if line.strip()]
        try:
            result = json.loads(output_lines[-1])
        except (IndexError, json.JSONDecodeError) as exc:
            raise RuntimeError("Isolated speech recognizer returned invalid output.") from exc
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise TypeError("Isolated speech recognizer returned an invalid transcript.")
        return result


transcriber = LocalTranscriber()
