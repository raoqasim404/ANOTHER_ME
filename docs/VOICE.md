# MATE voice interaction (first milestone)

MATE now has **push-to-talk voice input**, not an always-listening assistant. The browser captures a short audio clip only after you press the Voice button; a second click stops and submits it. The app posts the clip to its local FastAPI server, transcribes it with `faster-whisper` on CPU in an isolated worker process, sends the recognized text through the existing bounded agent, and deletes the temporary audio file. Isolating the native CTranslate2 runtime prevents a Windows native crash from taking down the MATE web server; if the runtime crashes, that voice request fails while text chat remains available. The initial Whisper model is downloaded on first use and stored under `MATE_DATA_DIR/models/whisper` (set this to `F:\MATE\data` on Rao's machine).

## Install optional local speech recognition

From the activated MATE environment:

```powershell
python -m pip install -e ".[voice]"
```

The `base` Whisper model is the starting point for the 16 GB CPU-first laptop. First use needs internet to fetch model files; later transcription is local. On Windows, `faster-whisper` depends on the native CTranslate2 runtime and the Microsoft Visual C++ x64 runtime. If the isolated worker reports access violation `0xC0000005`, install or repair the latest supported Microsoft Visual C++ Redistributable (x64) from Microsoft's official download page, restart Windows, then retry. CPU latency and recognition quality vary with clip length, language, microphone, background noise, and laptop load. MATE does not send recorded audio to a hosted speech-recognition API. It deletes the temporary clip after transcription; it does not retain recordings.

Supported browser formats are WebM, Ogg, WAV, MP4, and MP3. Audio is capped at 20 MB. Use the browser on `http://127.0.0.1:8000` and grant microphone permission. Transcribed speech is submitted as a chat command. Shell/file actions remain subject to their existing approval gates.

## Spoken replies

The **Speak replies** checkbox uses the browser's `speechSynthesis` voice. Available voices depend on the browser and operating system; this is not a voice clone and MATE does not promise the voice is Rao's. If a system voice provider uses a network service, the browser/OS may send text to it; choose an installed offline voice if privacy is important.

## Not implemented yet

There is no wake word, background microphone, full-duplex interruption, phone gateway, cloned voice, or meeting mode. Do not leave a microphone open or use this prototype to impersonate Rao. A future wake-word milestone should use a local detector, visible listening status, a hardware mute/kill control, and explicit user opt-in before any continuous capture.
