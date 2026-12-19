"""Optional Windows tray companion with global push-to-talk voice control."""
from __future__ import annotations

import ctypes
import io
import json
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any

import httpx

from mate.config import settings

log = logging.getLogger(__name__)


def _tray_image(recording: bool = False):
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (64, 64), (10, 14, 20, 255))
    draw = ImageDraw.Draw(image)
    color = (232, 117, 104, 255) if recording else (142, 224, 195, 255)
    draw.rounded_rectangle((7, 7, 57, 57), radius=15, fill=color)
    draw.text((21, 18), "M", fill=(10, 20, 20, 255))
    return image


class MateServerController:
    """Start/stop only a server process owned by this tray companion."""

    def __init__(self) -> None:
        if settings.mate_host not in {"127.0.0.1", "localhost", "::1"}:
            raise RuntimeError("MATE Companion only supports loopback; it will not expose the unauthenticated API.")
        host = "[::1]" if settings.mate_host == "::1" else "127.0.0.1"
        self.base_url = f"http://{host}:{settings.mate_port}"
        self._process: subprocess.Popen[Any] | None = None
        self.log_path = Path(settings.mate_data_dir).expanduser() / "logs" / "companion-server.log"

    def _is_ready(self) -> bool:
        try:
            request = urllib.request.Request(f"{self.base_url}/api/health", method="GET")
            with urllib.request.urlopen(request, timeout=1) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def start(self, *, wait_seconds: float = 30) -> str:
        if self._process is not None and self._process.poll() is None:
            return "MATE server is running under this companion."
        if self._is_ready():
            self._process = None
            return "MATE server is already running; attached without taking ownership."

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "mate.server.app:app",
            "--host",
            settings.mate_host,
            "--port",
            str(settings.mate_port),
            "--log-level",
            "info",
        ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        server_env = os.environ.copy()
        server_env["PYTHONIOENCODING"] = "utf-8"
        with self.log_path.open("ab") as log_file:
            self._process = subprocess.Popen(
                command,
                cwd=Path.cwd(),
                env=server_env,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )

        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                break
            if self._is_ready():
                return "MATE server started."
            time.sleep(0.25)

        exit_code = self._process.poll()
        self.stop()
        if exit_code is None:
            reason = f"did not become ready within {wait_seconds:g} seconds"
        else:
            reason = f"exited with code {exit_code}"
        raise RuntimeError(f"MATE server {reason}. Check {self.log_path} for details.")

    def stop(self) -> str:
        process = self._process
        self._process = None
        if process is None or process.poll() is not None:
            return "No companion-owned MATE server to stop."
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        return "Companion-owned MATE server stopped."

    @property
    def status(self) -> str:
        return "Online" if self._is_ready() else "Offline"


class GlobalPushToTalk:
    """Capture only while the user explicitly holds the tray voice control; audio stays local."""

    def __init__(self, server: MateServerController, icon: Any, state: dict[str, str]) -> None:
        import sounddevice

        self.server = server
        self.icon = icon
        self.state = state
        self._sd = sounddevice
        self._lock = threading.Lock()
        self._stream: Any = None
        self._frames: list[bytes] = []
        self._sample_rate = 0
        self._busy = False
        self.session_id = "windows-companion"

    @property
    def recording(self) -> bool:
        with self._lock:
            return self._stream is not None

    def _notify(self, message: str) -> None:
        try:
            self.icon.notify(message, "MATE")
        except Exception:  # noqa: BLE001 - notifications are not available on every tray backend.
            log.debug("Tray notification unavailable: %s", message)

    def _show_state(self, title: str, *, recording: bool = False, message: str | None = None) -> None:
        self.state["message"] = message or title
        self.icon.title = title
        self.icon.icon = _tray_image(recording)
        self.icon.update_menu()
        if message:
            self._notify(message)

    def _audio_callback(self, indata: Any, _frames: int, _time_info: Any, status: Any) -> None:
        if status:
            log.warning("Microphone stream status: %s", status)
        with self._lock:
            if self._stream is not None:
                self._frames.append(indata.tobytes())

    def toggle(self, *_args: Any) -> None:
        try:
            self.server.start()
        except (RuntimeError, OSError) as exc:
            self._show_state("MATE · Server unavailable", message=str(exc))
            return

        start_error: Exception | None = None
        started = False
        busy = False
        with self._lock:
            if self._busy:
                busy = True
            elif self._stream is None:
                try:
                    device = self._sd.query_devices(kind="input")
                    rate = int(device.get("default_samplerate", 48000))
                    stream = self._sd.InputStream(
                        samplerate=rate,
                        channels=1,
                        dtype="int16",
                        callback=self._audio_callback,
                        latency="low",
                    )
                    self._frames = []
                    self._sample_rate = rate
                    self._stream = stream
                    stream.start()
                    started = True
                except Exception as exc:  # noqa: BLE001 - device/driver errors are surfaced to the tray.
                    self._stream = None
                    start_error = exc
            else:
                stream = self._stream
                self._stream = None
                frames = list(self._frames)
                self._frames = []
                rate = self._sample_rate
                self._busy = True

        if busy:
            self._notify("MATE is still working on the previous voice command.")
            return
        if start_error is not None:
            self._show_state("MATE · Microphone unavailable", message=f"Microphone could not start: {start_error}")
            return
        if started:
            self._show_state(
                "MATE · Recording · click tray mic control to send",
                recording=True,
                message="Recording started. Click the tray mic control again to stop and send locally.",
            )
            return

        try:
            stream.stop()
            stream.close()
        except Exception as exc:  # noqa: BLE001
            log.warning("Could not close microphone stream cleanly: %s", exc)
        duration = sum(len(frame) for frame in frames) / max(1, rate * 2)
        if duration < 0.4:
            with self._lock:
                self._busy = False
            self._show_state(
                "MATE · Ready",
                message="That recording was too short. Start voice from the tray, speak for a moment, then click Stop & send.",
            )
            return

        self._show_state(
            "MATE · Transcribing locally…",
            message="Clip received. First use may download the speech model; keep MATE open.",
        )
        try:
            threading.Thread(target=self._process_clip, args=(frames, rate), daemon=True).start()
        except Exception as exc:  # noqa: BLE001 - recover the tray if a worker thread cannot start.
            with self._lock:
                self._busy = False
            self._show_state("MATE · Voice request failed", message=f"Could not start voice worker: {exc}")

    @staticmethod
    def _wav_bytes(frames: list[bytes], sample_rate: int) -> bytes:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(sample_rate)
            audio.writeframes(b"".join(frames))
        return buffer.getvalue()

    @staticmethod
    def _confirm_action(pending: dict[str, Any], transcript: str) -> bool:
        arguments = json.dumps(pending.get("arguments", {}), ensure_ascii=False, indent=2)
        if len(arguments) > 1800 or len(transcript) > 500:
            return False
        expires_at = pending.get("expires_at")
        expiry_note = (
            time.strftime("\n\nThis approval expires at %H:%M local time.", time.localtime(expires_at))
            if isinstance(expires_at, (int, float)) else ""
        )
        message = (
            "MATE heard this request:\n"
            f"{transcript}\n\n"
            "It wants permission to run this exact action:\n\n"
            f"Tool: {pending.get('tool', 'unknown')}\n"
            f"Arguments:\n{arguments}{expiry_note}\n\n"
            "Choose Yes only if you understand and approve this exact action."
        )
        response = ctypes.windll.user32.MessageBoxW(
            None, message, "MATE · Action approval", 0x00000004 | 0x00000030 | 0x00010000
        )
        return response == 6  # IDYES

    def _chat_and_approve(self, client: httpx.Client, transcript: str) -> str:
        response = client.post(
            f"{self.server.base_url}/api/chat",
            json={"message": transcript, "session_id": self.session_id, "fast_mode": True},
        )
        result = response.json()
        if not response.is_success:
            raise RuntimeError(result.get("detail", f"Chat failed ({response.status_code})."))
        self._last_chat_model = str(result.get("model") or "")

        for _ in range(4):
            pending = result.get("pending_approval")
            if not pending:
                return str(result.get("reply", "MATE finished the request."))
            if not self._confirm_action(pending, transcript):
                client.post(
                    f"{self.server.base_url}/api/reject",
                    json={"approval_id": pending["id"]},
                )
                return "I cancelled that action. Nothing was approved."
            approved = client.post(
                f"{self.server.base_url}/api/approve",
                json={"approval_id": pending["id"]},
            )
            approval_result = approved.json()
            if not approved.is_success or approval_result.get("ok") is False:
                raise RuntimeError(
                    approval_result.get("detail")
                    or approval_result.get("message")
                    or "Approval expired or could not be completed."
                )
            result = approval_result.get("continuation") or {}
            if result.get("model"):
                self._last_chat_model = str(result["model"])
        pending = result.get("pending_approval")
        if pending:
            client.post(
                f"{self.server.base_url}/api/reject",
                json={"approval_id": pending["id"]},
            )
        raise RuntimeError("This voice request reached the approval-step limit; remaining actions were rejected.")

    def _process_clip(self, frames: list[bytes], sample_rate: int) -> None:
        try:
            audio = self._wav_bytes(frames, sample_rate)
            transcription_started = time.monotonic()
            with httpx.Client(timeout=900) as client:
                response = client.post(
                    f"{self.server.base_url}/api/voice/transcribe",
                    content=audio,
                    headers={
                        "Content-Type": "audio/wav",
                        "X-Mate-Language": "en",
                    },
                )
                transcription = response.json()
                if not response.is_success:
                    raise RuntimeError(transcription.get("detail", "Local transcription failed."))
                transcription_seconds = time.monotonic() - transcription_started
                transcript = str(transcription.get("text", "")).strip()
                if not transcript:
                    raise RuntimeError("No speech was recognized. Check the selected microphone and try a longer, clearer clip.")
                transcript_preview = transcript[:180] + ("…" if len(transcript) > 180 else "")
                self._show_state(
                    "MATE · Thinking…",
                    message=f'I heard: “{transcript_preview}” · sending text to your local MATE.',
                )
                agent_started = time.monotonic()
                reply = self._chat_and_approve(client, transcript)
                agent_seconds = time.monotonic() - agent_started
            speech_error = ""
            try:
                self._speak(reply, str(transcription.get("language") or ""))
            except Exception as exc:
                speech_error = f" Speech output unavailable: {exc}"
                log.exception("Windows speech output failed")
            reply_preview = reply[:140] + ("…" if len(reply) > 140 else "")
            spoken = "Reply spoken" if not speech_error else "Reply ready"
            model = getattr(self, "_last_chat_model", "")
            model_note = ""
            if model and model != settings.mate_fast_model:
                model_note = f" Fast model missing; run: ollama pull {settings.mate_fast_model}."
            timing = f"Speech {transcription_seconds:.1f}s · MATE {agent_seconds:.1f}s."
            self._show_state(
                "MATE · Ready",
                message=f'{spoken}: “{reply_preview}” {timing}{model_note}{speech_error} Open MATE for full reply.',
            )
        except Exception as exc:
            log.exception("Companion voice command failed")
            detail = str(exc).strip() or type(exc).__name__
            self._show_state("MATE · Voice request failed", message=detail[:240])
        finally:
            with self._lock:
                self._busy = False

    @staticmethod
    def _speak(text: str, language: str = "") -> None:
        import pyttsx3

        co_uninitialize = None
        try:
            from comtypes import CoInitialize, CoUninitialize

            CoInitialize()
            co_uninitialize = CoUninitialize
        except ImportError:
            pass
        engine = None
        try:
            engine = pyttsx3.init()
            if language:
                prefix = language.casefold().split("-")[0]
                for voice in engine.getProperty("voices"):
                    metadata = " ".join(
                        [voice.name, voice.id, *(str(item) for item in getattr(voice, "languages", []))]
                    ).casefold()
                    if prefix in metadata:
                        engine.setProperty("voice", voice.id)
                        break
            engine.say(text)
            engine.runAndWait()
        finally:
            if engine is not None:
                engine.stop()
            if co_uninitialize is not None:
                co_uninitialize()

    def close(self) -> None:
        with self._lock:
            stream = self._stream
            self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                log.exception("Error closing microphone stream")


def run_companion() -> None:
    """Run the Windows tray UI; dependencies are optional and loaded on demand."""
    if sys.platform != "win32":
        raise RuntimeError("The MATE tray companion currently supports Windows only.")
    try:
        import pystray
        import pyttsx3  # noqa: F401 - fail early with the desktop-extra install hint.
        import sounddevice  # noqa: F401 - fail early with the desktop-extra install hint.
    except ImportError as exc:
        raise RuntimeError('Install the desktop extras with `python -m pip install -e ".[desktop]"`.') from exc

    controller = MateServerController()
    state = {"message": "MATE is starting…"}
    try:
        state["message"] = controller.start()
    except (RuntimeError, OSError) as exc:
        state["message"] = str(exc)

    icon = pystray.Icon("MATE", _tray_image(), f"MATE · {controller.status}")
    voice: GlobalPushToTalk | None = None

    def refresh() -> None:
        icon.title = f"MATE · {controller.status}"
        icon.update_menu()

    def open_mate(_icon: Any = None, _item: Any = None) -> None:
        try:
            controller.start()
            subprocess.Popen(
                [sys.executable, "-m", "mate.native_app"],
                cwd=Path.cwd(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            state["message"] = "MATE desktop app launched."
        except (RuntimeError, OSError) as exc:
            state["message"] = str(exc)
            try:
                icon.notify(state["message"], "MATE")
            except Exception:
                log.debug("Could not notify about desktop-app startup failure", exc_info=True)
        refresh()

    def start_mate(_icon: Any = None, _item: Any = None) -> None:
        try:
            state["message"] = controller.start()
        except (RuntimeError, OSError) as exc:
            state["message"] = str(exc)
        refresh()

    def stop_mate(_icon: Any = None, _item: Any = None) -> None:
        state["message"] = controller.stop()
        refresh()

    def restart_mate(_icon: Any = None, _item: Any = None) -> None:
        controller.stop()
        start_mate()

    def toggle_voice(_icon: Any = None, _item: Any = None) -> None:
        if voice is None:
            state["message"] = "Global voice unavailable. Check microphone and desktop extras."
            icon.notify(state["message"], "MATE")
            return
        voice.toggle()

    def quit_companion(_icon: Any = None, _item: Any = None) -> None:
        controller.stop()
        icon.stop()

    def voice_menu_label(_item: Any = None) -> str:
        return "Stop & send voice" if voice is not None and voice.recording else "Start voice command"

    menu = pystray.Menu(
        pystray.MenuItem("Open MATE app", open_mate, default=True),
        pystray.MenuItem("Start MATE server", start_mate),
        pystray.MenuItem("Stop MATE server", stop_mate),
        pystray.MenuItem("Restart MATE server", restart_mate),
        pystray.MenuItem(voice_menu_label, toggle_voice),
        pystray.MenuItem(lambda _item: state["message"], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit companion", quit_companion),
    )
    icon.menu = menu
    try:
        voice = GlobalPushToTalk(controller, icon, state)
        state["message"] = "Ready · microphone is closed. Start voice from the MATE tray menu."
    except Exception as exc:  # noqa: BLE001 - tray remains usable without microphone support.
        state["message"] = f"Tray ready; voice unavailable: {exc}"
        voice = None
    refresh()

    try:
        icon.run()
    finally:
        if voice is not None:
            voice.close()
        controller.stop()
