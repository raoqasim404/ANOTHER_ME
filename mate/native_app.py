"""Native Windows chat window for MATE (no embedded browser engine)."""
from __future__ import annotations

import json
import logging
import sys
import threading
from typing import Any
from urllib.parse import quote

from mate.companion import GlobalPushToTalk, MateServerController

log = logging.getLogger(__name__)
SESSION_ID = "windows-companion"


def run_native_app() -> None:
    """Open the local assistant in a Tk desktop window with native controls."""
    if sys.platform != "win32":
        raise RuntimeError("The MATE desktop app currently supports Windows only.")

    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk

    import httpx

    controller = MateServerController()
    controller.start()
    root = tk.Tk()
    root.title("MATE · Another Me")
    root.geometry("1000x720")
    root.minsize(680, 480)
    root.configure(bg="#0a0e14")

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Mate.TFrame", background="#0d1219")
    style.configure("Mate.TLabel", background="#0d1219", foreground="#e7ebf1", font=("Segoe UI", 10))
    style.configure("Mate.Sub.TLabel", background="#0d1219", foreground="#8d98a8", font=("Segoe UI", 9))
    style.configure("Mate.TButton", padding=(14, 8), font=("Segoe UI", 10))

    header = ttk.Frame(root, style="Mate.TFrame", padding=(18, 12))
    header.pack(fill="x")
    ttk.Label(header, text="MATE", font=("Segoe UI", 18, "bold"), style="Mate.TLabel").pack(side="left")
    ttk.Label(header, text="  ANOTHER ME  ·  LOCAL DESKTOP APP", style="Mate.Sub.TLabel").pack(side="left", padx=(10, 0), pady=(6, 0))
    status_var = tk.StringVar(value="Starting local MATE…")
    ttk.Label(header, textvariable=status_var, style="Mate.Sub.TLabel").pack(side="right", padx=8)

    conversation = scrolledtext.ScrolledText(
        root, wrap="word", state="disabled", padx=20, pady=18, borderwidth=0,
        background="#0a0e14", foreground="#e7ebf1", insertbackground="#e7ebf1",
        font=("Segoe UI", 11), spacing1=2, spacing3=10,
    )
    conversation.pack(fill="both", expand=True, padx=8, pady=(6, 8))
    conversation.tag_configure("user", foreground="#8ee0c3", font=("Segoe UI", 10, "bold"))
    conversation.tag_configure("mate", foreground="#e1bd79", font=("Segoe UI", 10, "bold"))
    conversation.tag_configure("body", foreground="#e7ebf1", lmargin1=4, lmargin2=4, spacing3=12)

    composer = ttk.Frame(root, style="Mate.TFrame", padding=12)
    composer.pack(fill="x", padx=12, pady=(0, 10))
    message_input = tk.Text(
        composer, height=3, wrap="word", undo=True, borderwidth=0,
        background="#151d26", foreground="#e7ebf1", insertbackground="#e7ebf1",
        font=("Segoe UI", 11), padx=12, pady=9,
    )
    message_input.pack(side="left", fill="both", expand=True, padx=(0, 10))
    action_buttons = ttk.Frame(composer, style="Mate.TFrame")
    action_buttons.pack(side="right", fill="y")
    busy = {"value": False}
    closing = {"value": False}
    approval_waits: list[tuple[threading.Event, dict[str, bool]]] = []
    voice_holder: dict[str, Any] = {"voice": None}
    send_button = ttk.Button(action_buttons, text="Send", style="Mate.TButton")
    send_button.pack(fill="x", pady=(0, 7))
    voice_button = ttk.Button(action_buttons, text="Start voice", style="Mate.TButton")
    voice_button.pack(fill="x")
    ttk.Label(root, text="English voice · use the tray/app controls to start and stop recording · no wake word is active", style="Mate.Sub.TLabel").pack(anchor="w", padx=22, pady=(0, 12))

    def append_message(role: str, text: str) -> None:
        conversation.configure(state="normal")
        conversation.insert("end", "You\n" if role == "user" else "MATE\n", role)
        conversation.insert("end", text.strip() + "\n\n", "body")
        conversation.configure(state="disabled")
        conversation.see("end")

    def set_status(text: str) -> None:
        if not closing["value"]:
            status_var.set(text[:180])

    def update_voice_button() -> None:
        voice = voice_holder["voice"]
        if voice is not None:
            voice_button.configure(text="Stop & send voice" if voice.recording else "Start voice")

    class TkStatusProxy:
        title = "MATE · Ready"
        icon = None

        def update_menu(self) -> None:
            root.after(0, update_voice_button)

        def notify(self, message: str, _title: str = "MATE") -> None:
            root.after(0, lambda: set_status(message))

    def finish_request(reply: str, error: bool = False) -> None:
        def render() -> None:
            if closing["value"]:
                return
            if reply:
                append_message("assistant", reply)
            set_status("Couldn't reach local MATE: " + reply if error else "Ready")
            busy["value"] = False
            send_button.configure(state="normal")
        root.after(0, render)

    def resolve_approvals(client: httpx.Client, result: dict[str, Any]) -> str:
        for _ in range(4):
            pending = result.get("pending_approval")
            if not pending:
                return str(result.get("reply") or "MATE finished the request.")
            event = threading.Event()
            answer = {"approved": False}
            approval_waits.append((event, answer))

            def ask_user(
                pending: dict[str, Any] = pending,
                answer: dict[str, bool] = answer,
                event: threading.Event = event,
            ) -> None:
                if not closing["value"]:
                    details = json.dumps(pending.get("arguments", {}), ensure_ascii=False, indent=2)
                    answer["approved"] = messagebox.askyesno(
                        "MATE · Review action",
                        f"MATE requests approval for this exact action:\n\n"
                        f"Tool: {pending.get('tool', 'unknown')}\n\n{details}\n\n"
                        "Approve only if you understand this action.",
                        parent=root,
                    )
                event.set()

            root.after(0, ask_user)
            event.wait()
            if not answer["approved"]:
                client.post(f"{controller.base_url}/api/reject", json={"approval_id": pending["id"]})
                return "Action rejected. It was not run."
            response = client.post(f"{controller.base_url}/api/approve", json={"approval_id": pending["id"]})
            payload = response.json()
            if not response.is_success or payload.get("ok") is False:
                raise RuntimeError(payload.get("detail") or payload.get("message") or "Approval failed or expired.")
            result = payload.get("continuation") or {}
        if result.get("pending_approval"):
            client.post(
                f"{controller.base_url}/api/reject",
                json={"approval_id": result["pending_approval"]["id"]},
            )
            return "Stopped after the approval limit; the remaining action was rejected."
        return str(result.get("reply") or "MATE finished the request.")

    def send_message(_event: Any = None) -> str:
        if busy["value"]:
            return "break"
        text = message_input.get("1.0", "end-1c").strip()
        if not text:
            return "break"
        message_input.delete("1.0", "end")
        append_message("user", text)
        busy["value"] = True
        send_button.configure(state="disabled")
        set_status("MATE is thinking…")

        def worker() -> None:
            try:
                with httpx.Client(timeout=300) as client:
                    response = client.post(
                        f"{controller.base_url}/api/chat",
                        json={"message": text, "session_id": SESSION_ID, "fast_mode": True},
                    )
                    payload = response.json()
                    if not response.is_success:
                        raise RuntimeError(payload.get("detail", f"Request failed ({response.status_code})."))
                    reply = resolve_approvals(client, payload)
                finish_request(reply)
            except Exception as exc:
                log.exception("Native MATE chat failed")
                finish_request(str(exc), error=True)

        threading.Thread(target=worker, name="mate-native-chat", daemon=True).start()
        return "break"

    def toggle_voice() -> None:
        voice = voice_holder["voice"]
        if voice is None:
            set_status("Voice unavailable; install the desktop extra and check your microphone.")
            return
        voice.toggle()
        update_voice_button()

    send_button.configure(command=send_message)
    voice_button.configure(command=toggle_voice)
    message_input.bind("<Control-Return>", send_message)

    def load_history() -> None:
        def worker() -> None:
            try:
                with httpx.Client(timeout=5) as client:
                    response = client.get(f"{controller.base_url}/api/history/{quote(SESSION_ID)}")
                    response.raise_for_status()
                    history = response.json().get("messages", [])
                for item in history:
                    if item.get("role") in {"user", "assistant"}:
                        root.after(0, append_message, item["role"], item.get("content", ""))
                root.after(0, set_status, "Ready")
            except Exception as exc:  # noqa: BLE001
                root.after(0, set_status, f"Chat history unavailable: {exc}")
        threading.Thread(target=worker, name="mate-native-history", daemon=True).start()

    try:
        voice_holder["voice"] = GlobalPushToTalk(controller, TkStatusProxy(), {"message": "Ready"})
        voice_button.configure(state="normal")
    except Exception as exc:  # noqa: BLE001 - text chat remains available without audio devices.
        voice_button.configure(state="disabled")
        set_status(f"Voice unavailable: {exc}")

    def close_app() -> None:
        closing["value"] = True
        for event, answer in approval_waits:
            answer["approved"] = False
            event.set()
        voice = voice_holder["voice"]
        if voice is not None:
            voice.close()
        controller.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close_app)
    load_history()
    message_input.focus_set()
    root.mainloop()


if __name__ == "__main__":
    run_native_app()
