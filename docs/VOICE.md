# MATE voice interaction (first milestone)

MATE now has **push-to-talk voice input**, not an always-listening assistant. The browser captures a short audio clip only after you press the Voice button; a second click stops and submits it. The app posts the clip to its local FastAPI server, transcribes it with `faster-whisper` on CPU in an isolated worker process, sends the recognized text through the existing bounded agent, and deletes the temporary audio file. Isolating the native CTranslate2 runtime prevents a Windows native crash from taking down the MATE web server; if the runtime crashes, that voice request fails while text chat remains available. The initial Whisper model is downloaded on first use and stored under `MATE_DATA_DIR/models/whisper` (set this to `F:\MATE\data` on Rao's machine).

## Install optional local speech recognition

From the activated MATE environment:

```powershell
python -m pip install -e ".[voice]"
```

For the Windows tray companion, install `python -m pip install -e ".[desktop]"`; this extra includes `faster-whisper` so Ctrl+Alt+M has a local transcription backend. After pulling an update, rerun the install command in the activated MATE environment. The tray uses the configured fast Ollama model (`MATE_FAST_MODEL`, default `qwen3:4b`) when installed, limits voice context to 4K, and requests concise replies; pull the fast model with `ollama pull qwen3:4b`. It falls back to the primary model if the fast one is absent. For faster transcription, set `MATE_STT_MODEL=base` instead of `small`—this trades some recognition quality, especially on noisy or less clear speech. On the first voice clip, Whisper may need to download its model and can take noticeably longer; the tray now reports transcription, the recognized text, timing, and a reply preview. The multilingual `small` Whisper model is the default accuracy-oriented choice; it uses more CPU time and disk than `base`. The model is downloaded on first use and stored under `MATE_DATA_DIR/models/whisper`; set `MATE_STT_MODEL=base` if speed matters more than recognition quality. The input-language selector offers automatic detection, English, Hindi, Urdu, and Punjabi. The tray hotkey uses `MATE_COMPANION_LANGUAGE` (default `auto`; choose `en`, `hi`, `ur`, or `pa` in `.env`). A language hint can help short or code-switched clips; the model still may mishear low-volume, distant, or heavily accented speech. The Windows tray companion records only between explicit Ctrl+Alt+M presses and uses Windows SAPI for replies; it does not run an always-on microphone. On Windows, `faster-whisper` depends on the native CTranslate2 runtime and the Microsoft Visual C++ x64 runtime. If the isolated worker reports access violation `0xC0000005`, install or repair the latest supported Microsoft Visual C++ Redistributable (x64) from Microsoft's official download page, restart Windows, then retry. CPU latency and recognition quality vary with clip length, language, microphone, background noise, and laptop load. MATE does not send recorded audio to a hosted speech-recognition API. It deletes the temporary clip after transcription; it does not retain recordings.

Supported browser formats are WebM, Ogg, WAV, MP4, and MP3. Audio is capped at 20 MB. Use the browser on `http://127.0.0.1:8000` and grant microphone permission. Transcribed speech is submitted as a chat command. Shell/file actions remain subject to their existing approval gates.

## Spoken replies

The **Speak replies** checkbox uses the browser's `speechSynthesis` engine. The new reply-voice selector lists voices installed or exposed by the browser/OS, and the speed control offers slow, normal, and fast rates. Available voices depend on Windows and the browser; MATE cannot create a better voice by itself, this is not a voice clone, and MATE does not promise the voice is Rao's. If a system voice provider uses a network service, the browser/OS may send text to it; choose an installed offline voice if privacy is important.

## Not implemented yet

There is no wake word, background microphone, full-duplex interruption, phone gateway, cloned voice, or meeting mode. Do not leave a microphone open or use this prototype to impersonate Rao. A future wake-word milestone should use a local detector, visible listening status, a hardware mute/kill control, and explicit user opt-in before any continuous capture.
