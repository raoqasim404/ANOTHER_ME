"""Optional, local CPU speech recognition for push-to-talk commands."""
from __future__ import annotations

import os
from pathlib import Path
from threading import Lock

from mate.config import settings


class VoiceUnavailable(RuntimeError):
    """Raised when the optional local speech-recognition extra is missing."""


class LocalTranscriber:
    """Lazily load faster-whisper and keep its model under MATE_DATA_DIR."""

    def __init__(self) -> None:
        self._model = None
        self._load_lock = Lock()
        self._run_lock = Lock()

    def _get_model(self):
        if self._model is not None:
            return self._model
        with self._load_lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise VoiceUnavailable(
                        'Local voice input is not installed. Run `python -m pip install -e \".[voice]\"`.'
                    ) from exc
                model_dir = Path(settings.mate_data_dir).expanduser() / "models" / "whisper"
                model_dir.mkdir(parents=True, exist_ok=True)
                self._model = WhisperModel(
                    settings.mate_stt_model,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=max(1, min(6, os.cpu_count() or 4)),
                    num_workers=1,
                    download_root=str(model_dir),
                )
        return self._model

    def transcribe(self, audio_path: str | Path) -> dict[str, str | float | None]:
        model = self._get_model()
        # A single CPU model instance is shared; serialize calls to avoid resource spikes.
        with self._run_lock:
            segments, info = model.transcribe(
                str(audio_path),
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        return {
            "text": text,
            "language": getattr(info, "language", None),
            "language_probability": getattr(info, "language_probability", None),
        }


transcriber = LocalTranscriber()
