"""Always-on-top chat overlay for BlendVoice.

A compact overlay panel in the top-right of the screen that shows the live
conversation (you on the left, BlendVoice typed out on the right with a
typewriter effect), the current action and cost, push-to-talk, typed input and
Stop. It never appears in screenshots: PrintWindow captures only the Blender
window. All agent callbacks arrive through a queue polled on the Tk thread.
"""

from __future__ import annotations

import ctypes
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox

from .agent import TERMINAL, Agent, Callbacks
from .config import Config
from .monitor import InputWatch
from .voice import LocalWhisper, Recorder, Speaker, audio_is_silent, zero_audio

BG = "#12141a"
PANEL = "#1b1f29"
FG = "#e9ecf3"
GREY = "#8f97a8"
BLUE = "#6aa8ff"
RED = "#ff6b6b"
GREEN = "#57d68d"
AMBER = "#f3b44e"
FONT = "Segoe UI"
TYPE_MS = 12  # typewriter speed per character


def ptt_vk(name: str) -> int:
    n = (name or "F8").strip().upper()
    if n.startswith("F") and n[1:].isdigit() and 1 <= int(n[1:]) <= 12:
        return 0x70 + int(n[1:]) - 1
    return 0x77


class QueueCallbacks(Callbacks):
    def __init__(self, q: "queue.Queue", confirm_fn):
        self.q = q
        self.confirm_fn = confirm_fn

    def on_state(self, state: str, detail: str = "") -> None:
        self.q.put(("state", state, detail))

    def on_transcript(self, role: str, text: str) -> None:
        self.q.put(("transcript", role, text))

    def on_action(self, text: str) -> None:
        self.q.put(("action", text))

    def on_cost(self, info: dict) -> None:
        self.q.put(("cost", info))

    def on_turn(self, turn: int, max_turns: int) -> None:
        self.q.put(("turn", turn, max_turns))

    def on_speak(self, text: str) -> None:
        self.q.put(("speak", text))

    def confirm(self, question: str) -> bool:
        return self.confirm_fn(question)


class BlendVoiceUI:
    def __init__(self, config: Config):
        self.config = config
        self.q: "queue.Queue" = queue.Queue()
        self.agent = Agent(config, QueueCallbacks(self.q, self._confirm_from_worker))
        self.recorder = Recorder()
        self.whisper = LocalWhisper(config.stt_model, config.stt_compute_type, config.speech_language)
        self.speaker = Speaker(enabled=False)
        self.watch = InputWatch(
            on_takeover=lambda kind: self.agent.user_takeover(kind),
            on_kill=lambda: self.agent.stop("Esc pressed twice"),
            is_active=lambda: self.agent.state in ("running", "awaiting_confirm"),
            ptt_vk=ptt_vk(config.ptt_key),
        )
        self.agent.set_watch(self.watch)
        self.listen_owner: str | None = None  # "f8" | "button"
        self._f8_was_down = False
        self._last_esc = 0.0
        self._closing = False
        self._placeholder = ""
        self._placeholder_on = False
        # typewriter state
        self._typing_running = False
        self._typing_after: str | None = None
        self._typing_text = ""
        self._typing_i = 0
        self._typing_queue: list[tuple[str, str, str]] = []  # (prefix, text, tag)
        self._build()
        self.watch.start()
        self._update_voice_label()
        self._set_state_view("idle", "")
        if not config.api_key():
            self.detail_var.set("No API key found in the environment. Set DEEPSEEK_API_KEY or BLENDVOICE_API_KEY, then restart BlendVoice.")
        self.root.after(40, self._poll_queue)
        self.root.after(40, self._poll_ptt)

    # ------------------------------------------------------------------ chat feed
    def _chat_insert(self, prefix: str, text: str, tag: str) -> None:
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{prefix}: ", (tag, "speaker"))
        self.chat.insert("end", " ".join(str(text).split()) + "\n", (tag,))
        self.chat.see("end")
        self.chat.configure(state="disabled")

    def _chat_animate(self, prefix: str, text: str, tag: str) -> None:
        if self._typing_running:
            self._typing_queue.append((prefix, text, tag))
            return
        self._typing_running = True
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{prefix}: ", ("assistant", "speaker"))
        self._typing_text = " ".join(str(text).split())
        self._typing_i = 0
        self.chat.configure(state="disabled")
        self._tick_typing()

    def _tick_typing(self) -> None:
        if self._closing:
            return
        n = max(1, min(4, TYPE_MS))  # 1..4 chars per tick keeps the effect visible
        chunk = self._typing_text[self._typing_i : self._typing_i + n]
        if chunk:
            self.chat.configure(state="normal")
            self.chat.insert("end", chunk, ("assistant",))
            self.chat.see("end")
            self.chat.configure(state="disabled")
            self._typing_i += n
            self._typing_after = self.root.after(TYPE_MS, self._tick_typing)
            return
        self.chat.configure(state="normal")
        self.chat.insert("end", "\n", ("assistant",))
        self.chat.see("end")
        self.chat.configure(state="disabled")
        self._typing_running = False
        if self._typing_queue:
            pfx, txt, tag = self._typing_queue.pop(0)
            self._chat_animate(pfx, txt, tag)

    # ------------------------------------------------------------------ widgets
    def _build(self) -> None:
        cfg = self.config
        self.root = tk.Tk()
        self.root.title("BlendVoice — Blender voice agent")
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", True)
        w, h = 560, 430
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x = max(0, sw - w - 8)
        y = max(0, sh - h - 70)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Escape>", self._on_escape_key)

        top = tk.Frame(self.root, bg=BG, padx=10, pady=6)
        top.pack(fill="x")
        self.state_var = tk.StringVar(value="● Idle")
        self.state_lbl = tk.Label(top, textvariable=self.state_var, bg=BG, fg=FG, font=(FONT, 10, "bold"))
        self.state_lbl.pack(side="left")
        self.cost_var = tk.StringVar(value="")
        self.cost_lbl = tk.Label(top, textvariable=self.cost_var, bg=BG, fg=GREY, font=(FONT, 8))
        self.cost_lbl.pack(side="right")

        # conversation feed (the overlay's main area)
        feed = tk.Frame(self.root, bg=BG, padx=10)
        feed.pack(fill="both", expand=True)
        self.chat = tk.Text(
            feed, bg=PANEL, fg=FG, wrap="word", relief="flat", state="disabled",
            font=(FONT, 10), padx=10, pady=8, height=13, spacing1=1, spacing3=2,
            highlightthickness=1, highlightbackground="#2b3242", highlightcolor="#2b3242",
        )
        self.chat.tag_configure("user", foreground=BLUE)
        self.chat.tag_configure("assistant", foreground=GREEN)
        self.chat.tag_configure("system", foreground=GREY)
        self.chat.tag_configure("speaker", font=(FONT, 10, "bold"))
        self.chat.pack(fill="both", expand=True)

        self.action_var = tk.StringVar(value="")
        self.action_lbl = tk.Label(
            self.root, textvariable=self.action_var, bg=BG, fg=BLUE, font=(FONT, 8),
            anchor="w", justify="left", wraplength=536,
        )
        self.action_lbl.pack(fill="x", padx=10)
        self.detail_var = tk.StringVar(value="")
        self.detail_lbl = tk.Label(
            self.root, textvariable=self.detail_var, bg=BG, fg=GREY, font=(FONT, 8),
            justify="left", anchor="w", wraplength=536,
        )
        self.detail_lbl.pack(fill="x", padx=10, pady=(0, 2))

        row = tk.Frame(self.root, bg=BG, padx=10, pady=2)
        row.pack(fill="x")
        self.ptt_btn = tk.Button(
            row, text=f"Hold to talk  ({cfg.ptt_key})", bg="#263145", fg=FG, activebackground="#33415c",
            activeforeground=FG, relief="raised", bd=1, font=(FONT, 9), padx=6, pady=3, cursor="hand2",
        )
        self.ptt_btn.pack(side="left")
        self.ptt_btn.bind("<ButtonPress-1>", lambda e: self._start_listening("button"))
        self.ptt_btn.bind("<ButtonRelease-1>", lambda e: self._stop_listening("button"))
        self.entry = tk.Entry(
            row, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 10),
            highlightthickness=1, highlightbackground="#2b3242", highlightcolor=BLUE,
        )
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=4)
        self.entry.bind("<Return>", self._on_entry_return)
        self.entry.bind("<FocusIn>", self._on_entry_focus_in)
        self.entry.bind("<FocusOut>", self._on_entry_focus_out)
        self._set_placeholder("Type a request, correction or answer…")

        row2 = tk.Frame(self.root, bg=BG, padx=10, pady=3)
        row2.pack(fill="x")
        self.pause_btn = tk.Button(
            row2, text="Pause", command=self._toggle_pause, bg=PANEL, fg=FG, relief="flat",
            font=(FONT, 9), width=8, cursor="hand2",
        )
        self.pause_btn.pack(side="left")
        self.stop_btn = tk.Button(
            row2, text="Stop", command=lambda: self.agent.stop("Stop button"), bg="#5a2226", fg="#ffd9d9",
            activebackground="#7a2c32", activeforeground="#ffffff", relief="flat", font=(FONT, 9, "bold"),
            width=7, cursor="hand2",
        )
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.speak_var = tk.BooleanVar(value=False)
        self.speak_chk = tk.Checkbutton(
            row2, text="Speak replies", variable=self.speak_var, command=self._toggle_speak, bg=BG, fg=GREY,
            selectcolor=BG, activebackground=BG, activeforeground=FG, font=(FONT, 8), cursor="hand2",
            highlightthickness=0, bd=0,
        )
        self.speak_chk.pack(side="left", padx=(8, 0))
        self.voice_var = tk.StringVar(value="")
        tk.Label(row2, textvariable=self.voice_var, bg=BG, fg=GREY, font=(FONT, 8)).pack(side="right")

        self.root.bind("<Control-Return>", lambda e: self._on_entry_return(e))

    # ------------------------------------------------------------------ entry
    def _set_placeholder(self, text: str) -> None:
        self._placeholder = text
        if self.entry.get() == "" and self.root.focus_get() is not self.entry:
            self.entry.insert(0, text)
            self.entry.configure(fg=GREY)
            self._placeholder_on = True

    def _clear_placeholder(self) -> None:
        if self._placeholder_on:
            self.entry.delete(0, "end")
            self._placeholder_on = False
        self.entry.configure(fg=FG)

    def _on_entry_focus_in(self, _e=None) -> None:
        self._clear_placeholder()

    def _on_entry_focus_out(self, _e=None) -> None:
        if self.entry.get().strip() == "":
            self.entry.delete(0, "end")
            self.entry.insert(0, self._placeholder)
            self.entry.configure(fg=GREY)
            self._placeholder_on = True

    def _on_entry_return(self, _e=None):
        if self._placeholder_on:
            return "break"
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self._route_text(text)
        return "break"

    def _route_text(self, text: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        if not self.config.api_key() and self.agent.state in TERMINAL:
            self.detail_var.set("No API key found. Set DEEPSEEK_API_KEY or BLENDVOICE_API_KEY in the environment and restart BlendVoice.")
            return
        self.agent.submit_text(text)

    # ------------------------------------------------------------------ buttons
    def _toggle_pause(self) -> None:
        if self.agent.state == "paused":
            self.agent.resume()
        elif self.agent.state == "running":
            self.agent.pause("Paused")
        self._refresh_pause_button()

    def _refresh_pause_button(self) -> None:
        self.pause_btn.configure(text="Resume" if self.agent.state == "paused" else "Pause")

    def _toggle_speak(self) -> None:
        self.speaker.enabled = bool(self.speak_var.get())

    def _on_escape_key(self, _e=None) -> None:
        now = time.monotonic()
        if now - self._last_esc <= 1.0:
            self._last_esc = 0.0
            self.agent.stop("Esc pressed twice")
        else:
            self._last_esc = now

    # ------------------------------------------------------------------ voice
    def _update_voice_label(self) -> None:
        if self.whisper.loaded:
            self.voice_var.set(f"voice: local {self.whisper.model_name} ready")
        elif self.whisper.error:
            self.voice_var.set("voice: unavailable")
        else:
            self.voice_var.set(f"voice: local {self.whisper.model_name} (loads on first use)")

    def _start_listening(self, owner: str) -> None:
        if self.listen_owner is not None:
            return
        self._clear_placeholder()
        if not self.recorder.start():
            self.detail_var.set(self.recorder.error or "Microphone unavailable.")
            self._set_placeholder("Type a request, correction or answer…")
            self.listen_owner = None
            return
        self.listen_owner = owner
        self.watch.ptt_grace(1.0)
        self.state_lbl.configure(fg=RED)
        self.state_var.set("● Listening…")
        self.detail_var.set("Hold the key/button and speak; release to transcribe locally.")
        self.ptt_btn.configure(relief="sunken", bg="#4a2326")

    def _stop_listening(self, owner: str) -> None:
        if self.listen_owner != owner:
            return
        self.listen_owner = None
        self.ptt_btn.configure(relief="raised", bg="#263145")
        self.watch.ptt_grace(1.0)
        audio = self.recorder.stop()
        if audio_is_silent(audio):
            zero_audio(audio)
            self.detail_var.set("Heard nothing (too short or silent). Hold the key while speaking.")
            self._show_idle_again()
            return
        self.state_lbl.configure(fg=AMBER)
        self.state_var.set("● Transcribing…")
        first_load = not self.whisper.loaded
        self.detail_var.set(
            "Loading the local speech model (first use downloads it)…" if first_load else "Transcribing on this PC (audio never leaves it)…"
        )
        threading.Thread(target=self._transcribe_worker, args=(audio,), daemon=True, name="blendvoice-stt").start()

    def _transcribe_worker(self, audio) -> None:
        try:
            text = self.whisper.transcribe(audio)
        finally:
            zero_audio(audio)
        self.q.put(("voice_text", text))
        self.q.put(("voice_ready", None))

    def _show_idle_again(self) -> None:
        self._set_state_view(self.agent.state, self.agent.detail, force=True)
        self._set_placeholder("Type a request, correction or answer…")

    def _poll_ptt(self) -> None:
        if self._closing:
            return
        try:
            down = bool(ctypes.windll.user32.GetAsyncKeyState(ptt_vk(self.config.ptt_key)) & 0x8000)
        except Exception:
            down = False
        if down and not self._f8_was_down:
            self._start_listening("f8")
        elif not down and self._f8_was_down:
            self._stop_listening("f8")
        self._f8_was_down = down
        self.root.after(40, self._poll_ptt)

    # ------------------------------------------------------------------ confirmations
    def _confirm_from_worker(self, question: str) -> bool:
        box: dict = {"event": threading.Event(), "result": False}
        self.q.put(("confirm", question, box))
        while not box["event"].wait(0.15):
            if self.agent._stop_event.is_set():
                return False
        return bool(box["result"])

    def _ask_user(self, question: str, box: dict) -> None:
        try:
            box["result"] = bool(messagebox.askyesno("BlendVoice — confirm", question, parent=self.root, icon="warning"))
        except Exception:
            box["result"] = False
        box["event"].set()

    # ------------------------------------------------------------------ queue pump
    def _poll_queue(self) -> None:
        if self._closing:
            return
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "state":
                    _, state, detail = item
                    self._set_state_view(state, detail)
                elif kind == "transcript":
                    _, role, text = item
                    text = " ".join(str(text).split())
                    if not text:
                        continue
                    if role == "user":
                        self._chat_insert("You", text, "user")
                    elif role == "assistant":
                        self._chat_animate("BlendVoice", text, "assistant")
                    else:
                        self._chat_insert("•", text, "system")
                elif kind == "action":
                    self.action_var.set("▶ " + str(item[1]))
                elif kind == "cost":
                    info = item[1]
                    est = " est." if info.get("estimated") else ""
                    self.cost_var.set(
                        f"${info['usd']:.5f}{est} · today ${info['spent_today']:.4f} / ${info['cap']:.2f}"
                    )
                elif kind == "speak":
                    if self.speak_var.get():
                        self.speaker.enabled = True
                        self.speaker.speak(str(item[1]))
                elif kind == "confirm":
                    self._ask_user(str(item[1]), item[2])
                elif kind == "voice_text":
                    text = str(item[1] or "").strip()
                    if text:
                        self._chat_insert("You (voice)", text, "user")
                        if not self.config.api_key() and self.agent.state in TERMINAL:
                            self.detail_var.set("No API key found. Set DEEPSEEK_API_KEY or BLENDVOICE_API_KEY in the environment and restart BlendVoice.")
                        else:
                            self.agent.submit_text(text)
                    else:
                        self.detail_var.set("Heard nothing intelligible. Try again a little closer to the microphone.")
                        self._show_idle_again()
                elif kind == "voice_ready":
                    self._update_voice_label()
                    if self.agent.state not in ("running",):
                        self._show_idle_again()
                elif kind == "ui":
                    self.detail_var.set(str(item[1]))
        except queue.Empty:
            pass
        self.root.after(40, self._poll_queue)

    def _set_state_view(self, state: str, detail: str, force: bool = False) -> None:
        self._refresh_pause_button()
        colors = {
            "idle": GREY, "running": AMBER, "waiting_input": BLUE, "awaiting_confirm": BLUE,
            "paused": AMBER, "stopped": GREY, "done": GREEN, "error": RED,
        }
        labels = {
            "idle": "● Idle", "running": "● Working", "waiting_input": "● Your answer needed",
            "awaiting_confirm": "● Confirm in the dialog", "paused": "⏸ Paused", "stopped": "■ Stopped",
            "done": "✓ Done", "error": "✕ Error",
        }
        detail = " ".join(str(detail or "").split())
        if state == "running":
            short = detail if detail else "Working…"
        elif state == "idle":
            short = "Hold the push-to-talk key while speaking, or type a request below."
        else:
            short = detail
        self.state_lbl.configure(fg=colors.get(state, FG))
        if self.listen_owner is None:
            self.state_var.set(labels.get(state, state))
            self.detail_var.set(short[:300])
        if state == "waiting_input":
            self._set_placeholder("Type your answer…")
            if self.listen_owner is None:
                self.action_var.set(f"Question: {detail}")
        elif state in TERMINAL and self.agent._stop_event.is_set() or state in ("done", "error"):
            if not self._placeholder_on:
                self._set_placeholder("Type a new request…")
        elif state == "paused":
            self.action_var.set("Paused — press Resume; the screen is re-checked on resume.")
        elif state == "running":
            pass

    # ------------------------------------------------------------------ close
    def _on_close(self) -> None:
        self._closing = True
        try:
            if not self.agent.busy:
                self.watch.stop()
            self.agent.stop("BlendVoice window closed")
            try:
                self.watch.stop()
            except Exception:
                pass
            try:
                if self.recorder.recording:
                    self.recorder.cancel()
            except Exception:
                pass
        finally:
            try:
                self.root.destroy()
            except Exception:
                pass


def run_ui(config: Config | None = None) -> int:
    ui = BlendVoiceUI(config or Config())
    ui.root.mainloop()
    return 0