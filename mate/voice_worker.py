"""Isolated faster-whisper worker, invoked as ``python -m mate.voice_worker``."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from mate.config import settings
from mate.voice import VoiceUnavailable

log = logging.getLogger("faster_whisper")


def transcribe(audio_path: Path, language: str = "auto") -> dict[str, str | float | None]:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoiceUnavailable(
            'Local voice input is not installed. Run `python -m pip install -e ".[voice]"`.'
        ) from exc

    model_dir = Path(settings.mate_data_dir).expanduser() / "models" / "whisper"
    model_dir.mkdir(parents=True, exist_ok=True)
    model = WhisperModel(
        settings.mate_stt_model,
        device="cpu",
        compute_type="int8",
        cpu_threads=max(1, min(6, os.cpu_count() or 4)),
        num_workers=1,
        download_root=str(model_dir),
    )
    segments, info = model.transcribe(
        str(audio_path),
        beam_size=3,
        vad_filter=False,
        condition_on_previous_text=False,
        language=None if language == "auto" else language,
    )
    text = " ".join(segment.text.strip() for segment in segments).strip()
    return {
        "text": text,
        "language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
    }


def main() -> int:
    # Windows PowerShell's legacy code pages cannot encode Urdu/Punjabi text.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if len(sys.argv) not in {2, 3}:
        print("Usage: python -m mate.voice_worker AUDIO_PATH [auto|en|hi|ur|pa]", file=sys.stderr)
        return 2
    language = sys.argv[2] if len(sys.argv) == 3 else "auto"
    try:
        result = transcribe(Path(sys.argv[1]), language)
    except VoiceUnavailable as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except Exception as exc:  # Report ordinary errors through the parent process.
        log.exception("Local speech-recognition worker failed")
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    # ASCII escapes make the worker protocol safe even if an embedding shell
    # overrides Python's stream encoding on Windows.
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
