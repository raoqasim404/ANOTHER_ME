from __future__ import annotations

import json

from mate import voice_worker


def test_worker_json_protocol_keeps_urdu_unicode_on_windows(monkeypatch, capsys) -> None:
    monkeypatch.setattr(voice_worker.sys, "argv", ["mate.voice_worker", "clip.webm", "ur"])
    monkeypatch.setattr(voice_worker, "transcribe", lambda _path, _language: {"text": "سلام"})

    assert voice_worker.main() == 0
    output = capsys.readouterr().out.strip()
    assert "\\u" in output
    assert json.loads(output)["text"] == "سلام"
