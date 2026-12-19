# MATE voice and desktop interaction

## English voice requests

Voice recognition is English-only for now. The Windows tray voice action captures only after you select **Start voice command**; select **Stop & send voice** to finish. The microphone is otherwise closed. Transcription runs locally through `faster-whisper`; the companion shows a transcript preview, response preview, and separate transcription/MATE timings. `MATE_STT_MODEL=base` is the speed-oriented option; `small` can recognize speech more accurately but takes more CPU time. Neither model can guarantee accurate results for distant, very quiet, or noise-covered speech.

The companion sends voice turns through `MATE_FAST_MODEL` (default `qwen3:4b`) when that model is installed, uses a 4K context ceiling and asks for concise spoken replies. Install the faster local reasoning model with:

```powershell
ollama pull qwen3:4b
```

If it is missing, MATE falls back to the configured primary model and tells you in the tray status. The first speech request may take longer while Whisper downloads/loads its model. The current isolated worker starts for each transcription, so CPU transcription may still be a noticeable part of each turn; the timing display helps separate speech recognition from model response.

## Standalone Windows app

Install the desktop extra with `python -m pip install -e ".[desktop]"`. The tray's **Open MATE app** launches a standalone app window using WebView2; it does not open a browser tab. Windows needs the Microsoft Edge WebView2 Runtime. The app uses the same loopback-only MATE server and the companion conversation.

## Wake phrase

The requested phrase is **“DADDY'S HOME.”** It is not active yet. MATE currently has no licensed, tested custom wake detector for this phrase. Until a local detector is selected and false activations are measured, the microphone remains closed when idle and voice starts only from the explicit tray control. A future wake-word mode must visibly indicate listening, have an easy mute/stop control and quiet hours, and keep audio local.

## Action confirmations

MATE does not ask again before low-risk, directly requested desktop steps such as listing visible window/control labels or opening an allowlisted app. It still requires approval for named UI clicks and text entry, shell commands, file writes, and other consequential actions such as sending, submitting, deleting, buying, or changing account access. A spoken instruction is not treated as blanket permission for unrelated or high-impact actions.

## Data and limits

Recorded speech is sent only to the local MATE server, transcribed on-device, and temporary audio is deleted after transcription. Windows speech output uses installed SAPI voices; it is not a voice clone. Performance depends on the local model, laptop load, microphone, model warmup, and language clarity. This has not been benchmarked on Rao's laptop.
