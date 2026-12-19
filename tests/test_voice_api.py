from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from mate.config import settings
from mate.server import app as server
from mate.voice import VoiceTranscriptionError, VoiceUnavailable


@pytest.mark.asyncio
async def test_voice_route_uses_local_transcriber_and_deletes_temporary_audio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class StubTranscriber:
        def transcribe(self, audio_path: Path, language: str = "auto") -> dict[str, str | float]:
            assert language == "auto"
            assert audio_path.exists()
            assert audio_path.read_bytes() == b"local-audio-bytes"
            return {"text": "Open my notes", "language": "en", "language_probability": 0.98}

    monkeypatch.setattr(settings, "mate_data_dir", str(tmp_path))
    monkeypatch.setattr(server, "transcriber", StubTranscriber())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe",
            content=b"local-audio-bytes",
            headers={"Content-Type": "audio/webm;codecs=opus"},
        )

    assert response.status_code == 200
    assert response.json()["text"] == "Open my notes"
    assert list((tmp_path / "voice-tmp").iterdir()) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["ur", "hi"])
async def test_voice_route_passes_selected_language_to_local_transcriber(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, language: str
) -> None:
    class LanguageTranscriber:
        def transcribe(self, _audio_path: Path, selected_language: str = "auto") -> dict[str, str]:
            assert selected_language == language
            return {"text": "سلام", "language": language}

    monkeypatch.setattr(settings, "mate_data_dir", str(tmp_path))
    monkeypatch.setattr(server, "transcriber", LanguageTranscriber())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe",
            content=b"audio",
            headers={"Content-Type": "audio/webm", "X-Mate-Language": language},
        )

    assert response.status_code == 200
    assert response.json()["language"] == language


@pytest.mark.asyncio
async def test_voice_route_rejects_unsupported_language_hint() -> None:
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe",
            content=b"audio",
            headers={"Content-Type": "audio/webm", "X-Mate-Language": "xx"},
        )
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_voice_route_rejects_unknown_audio_type() -> None:
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe", content=b"x", headers={"Content-Type": "text/plain"}
        )
    assert response.status_code == 415


@pytest.mark.asyncio
async def test_voice_route_explains_optional_local_dependency_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class MissingTranscriber:
        def transcribe(self, _audio_path: Path, _language: str = "auto") -> None:
            raise VoiceUnavailable("Install local voice support first.")

    monkeypatch.setattr(settings, "mate_data_dir", str(tmp_path))
    monkeypatch.setattr(server, "transcriber", MissingTranscriber())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe", content=b"audio", headers={"Content-Type": "audio/webm"}
        )
    assert response.status_code == 501
    assert "Install local voice support" in response.json()["detail"]


@pytest.mark.asyncio
async def test_voice_route_surfaces_isolated_native_runtime_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    class CrashingTranscriber:
        def transcribe(self, _audio_path: Path, _language: str = "auto") -> None:
            raise VoiceTranscriptionError("Whisper native runtime crashed (0xC0000005).")

    monkeypatch.setattr(settings, "mate_data_dir", str(tmp_path))
    monkeypatch.setattr(server, "transcriber", CrashingTranscriber())
    transport = httpx.ASGITransport(app=server.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/voice/transcribe", content=b"audio", headers={"Content-Type": "audio/webm"}
        )

    assert response.status_code == 422
    assert "0xC0000005" in response.json()["detail"]
