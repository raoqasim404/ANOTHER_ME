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


class VoiceTranscriptionError(RuntimeError):
    """Raised when the isolated local speech-recognition worker fails."""


class LocalTranscriber:
    """Run local Whisper in an isolated process and persist its model in MATE data."""

    def __init__(self) -> None:
        self._run_lock = Lock()

    def transcribe(
        self, audio_path: str | Path, language: str = "auto"
    ) -> dict[str, str | float | None]:
        """Transcribe in a child process so native runtime faults don't kill the API."""
        worker = [
            sys.executable, "-X", "faulthandler", "-m", "mate.voice_worker",
            str(audio_path), language,
        ]
        with self._run_lock:
            try:
                completed = subprocess.run(
                    worker,
                    capture_output=True,
                    check=False,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=900,
                    env=os.environ.copy(),
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Local transcription exceeded the 15-minute safety limit.") from exc

        if completed.returncode != 0:
            if completed.returncode == 3:
                detail = completed.stderr.strip().splitlines()
                reason = detail[-1] if detail else "Install the optional local voice dependency."
                raise VoiceUnavailable(reason)
            if completed.returncode in {-1073741819, 3221225477}:
                raise VoiceTranscriptionError(
                    "Whisper's Windows native runtime crashed with access violation 0xC0000005. "
                    "Install or repair the latest Microsoft Visual C++ Redistributable (x64), "
                    "restart Windows, then try voice input again."
                )
            detail = [line.strip() for line in completed.stderr.splitlines() if line.strip()]
            excerpt = " | ".join(detail[-3:])[-500:]
            reason = excerpt or f"worker exited with code {completed.returncode}"
            raise VoiceTranscriptionError(f"Isolated local speech recognition failed: {reason}")

        output_lines = [line for line in completed.stdout.splitlines() if line.strip()]
        try:
            result = json.loads(output_lines[-1])
        except (IndexError, json.JSONDecodeError) as exc:
            raise RuntimeError("Isolated speech recognizer returned invalid output.") from exc
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise TypeError("Isolated speech recognizer returned an invalid transcript.")
        return result


transcriber = LocalTranscriber()
