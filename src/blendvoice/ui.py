"""Compact always-on-top overlay pill for BlendVoice.

Collapsed state: a small rounded rectangle at the top-centre of the screen:
state dot + word (Idle / Listening / Working / Done), today's spend, and a
one-line subtitle where BlendVoice's replies are typed out on screen.

- Soft glow: the pill outline and dot brighten/pulse while listening (red),
  working (blue), paused (amber) or done (green).
- Click the pill to expand the full chat feed, typed input, Pause/Stop/Speak.
- Push-to-talk defaults to holding Alt+Space (or BLENDVOICE_PTT_KEY=F8 etc.).
- Agent cursor: while BlendVoice is driving Blender (or listening) a small
  ring halo follows the real pointer, so its cursor is unmistakable.

The overlay never appears in screenshots (PrintWindow captures only the
Blender window). All agent callbacks arrive through a queue polled on Tk.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import math
import queue
import re
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from .scene_brain import voice_request, command_likely
from .scene_memory import edit_for

from .agent import TERMINAL, Agent, Callbacks, is_stop_command
from .config import Config
from .logs import get_logger, setup_logging
from .monitor import InputWatch, PttGuard
from .bridge import Bridge
from .voice import SpeechBuffer, addressed_command, LocalWhisper, Recorder, Speaker, audio_is_silent, zero_audio
from .windows import set_window_click_through, tk_window_handle

BG = "#12141a"
PANEL = "#1b1f29"
FG = "#e9ecf3"
GREY = "#8f97a8"
BLUE = "#6aa8ff"
RED = "#ff6b6b"
GREEN = "#57d68d"
AMBER = "#f3b44e"
ORANGE = "#ff8a1f"
TEAL = "#35d6c3"
FONT = "Segoe UI"
TRANSPARENT = "#010203"  # chroma key: pixels of this colour are click-through
TYPE_MS = 12
CONFIRM_TIMEOUT_S = 30.0  # no answer / close / Stop all mean NO

_VK = {
    "alt": 0x12, "option": 0x12, "menu": 0x12,
    "ctrl": 0x11, "control": 0x11,
    "shift": 0x10,
    "space": 0x20, "return": 0x0D, "enter": 0x0D, "tab": 0x09,
    "escape": 0x1B,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


def parse_confirm_answer(text: str) -> bool | None:
    """Yes/No from typed or spoken text; None when it is not an answer."""
    s = " ".join(str(text or "").strip().lower().split())
    if not s:
        return None
    s = s.strip(" .,!?;:\"'")
    word = re.split(r"[\s,.;!?]+", s)[0] if s else ""
    if word in ("yes", "y", "yeah", "yep", "ok", "okay", "sure", "confirm", "allow", "haan", "ha", "go", "proceed"):
        return True
    if word in ("no", "n", "nope", "nah", "cancel", "deny", "reject", "stop", "nahi", "nai"):
        return False
    return None


def resolve_confirm(box: dict, allowed: bool) -> bool:
    """Resolve a pending confirmation once; later answers/closes are ignored."""
    if not isinstance(box, dict) or box.get("answered"):
        return False
    box["answered"] = True
    box["result"] = bool(allowed)
    ev = box.get("event")
    if ev is not None:
        try:
            ev.set()
        except Exception:
            pass
    return True


def overlay_rect(screen_w: int, screen_h: int, expanded: bool, scale: float = 1.0) -> tuple[int, int, int, int]:
    """Screen-pixel rectangle (x1, y1, x2, y2) of the overlay pill/panel for a
    given screen size and DPI scale. Mirrors _apply_geometry and is used for
    offline geometry checks at 1366x768 / 1920x1080 and 100/125/150%."""
    w = int(round((600 if expanded else 392) * float(scale)))
    h = int(round((486 if expanded else 68) * float(scale)))
    x = max(0, (int(screen_w) - w) // 2)
    y = int(round(8 * float(scale)))
    return x, y, x + w, y + h


def overlay_state_policy(state: str) -> tuple[bool, bool]:
    """(collapse_panel, click_through) for an agent state. While Blender is
    being driven the panel is collapsed and our windows ignore the mouse /
    never activate; paused/finished/asking states are clickable again."""
    passive = state in ("running", "needs_focus")
    return passive, passive


def apply_overlay_click_through(hwnds: list[int], enabled: bool, setter=set_window_click_through) -> int:
    """Apply/clear WS_EX_TRANSPARENT|WS_EX_NOACTIVATE on every overlay window."""
    done = 0
    for hwnd in hwnds or []:
        try:
            if hwnd and setter(int(hwnd), bool(enabled)):
                done += 1
        except Exception:
            pass
    return done


def ptt_vks(combo: str) -> list[int]:
    """'Alt+Space' -> [VK_MENU, VK_SPACE]. Unknown parts fall back to F8."""
    parts = [p.strip().lower() for p in str(combo or "").replace(" ", "+").split("+") if p.strip()]
    out: list[int] = []
    for p in parts:
        vk = _VK.get(p)
        if vk is not None and vk not in out:
            out.append(vk)
    return out or [0x77]


def ptt_label(combo: str) -> str:
    parts = [p.strip() for p in str(combo or "").replace(" ", "+").split("+") if p.strip()]
    return "+".join({"alt": "Alt", "option": "Alt", "ctrl": "Ctrl", "control": "Ctrl", "space": "Space"}.get(p.lower(), p) for p in parts) or "Alt+Space"


def _mix(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    a = [int(c1[i : i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i : i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _round_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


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
    W_COLLAPSED, H_COLLAPSED = 392, 68
    W_EXPANDED, H_EXPANDED = 600, 486

    def __init__(self, config: Config):
        self.config = config
        setup_logging(config)
        get_logger().info("ui starting: model=%s ptt=%s", config.model, config.ptt_key)
        self.q: "queue.Queue" = queue.Queue()
        self.agent = Agent(config, QueueCallbacks(self.q, self._confirm_from_worker))
        self.recorder = Recorder()
        self._hands_free = False
        self._voice_epoch = 0
        self._ptt_epoch = 0
        self._transcribing = False
        self._buffer = SpeechBuffer()
        self._pending_audio = []
        self.whisper = LocalWhisper(config.stt_model, config.stt_compute_type, config.speech_language)
        self.speaker = Speaker(enabled=False)
        self._ptt_vks = ptt_vks(config.ptt_key)
        self.watch = InputWatch(
            on_takeover=lambda kind: self.agent.user_takeover(kind),
            on_kill=self._kill,
            is_active=lambda: not self.agent.building_scene and self.agent.state in ("running", "awaiting_confirm"),
            ptt_vks=self._ptt_vks,
        )
        self.agent.set_watch(self.watch)
        self._ptt_guard = PttGuard(self._ptt_vks)
        self._bridge: Bridge | None = None
        self.listen_owner: str | None = None  # "ptt" | "button"
        self._ptt_was_down = False
        self._last_esc = 0.0
        self._closing = False
        self._placeholder = ""
        self._placeholder_on = False
        self._expanded = False
        self._agent_state = "idle"
        self._agent_detail = ""
        self._glow_phase = 0.0
        self._sub_text = ""
        self._cost_text = ""
        self._halo_visible = False
        # typewriter state
        self._typing_running = False
        self._typing_after: str | None = None
        self._typing_prefix = ""
        self._typing_text = ""
        self._typing_i = 0
        self._typing_queue: list[tuple[str, str, str]] = []
        self._build()
        self.watch.start()
        if self._ptt_guard.start():
            get_logger().info("ptt guard active for %s (combo swallowed so Windows does not open its menu)", config.ptt_key)
        # localhost bridge for the web input bar (web/) — opt out with BLENDVOICE_BRIDGE=0
        try:
            self._bridge = Bridge(self.agent)
            if self._bridge.start():
                get_logger().info("web bridge listening on http://%s:%s", self._bridge.host, self._bridge.port)
        except Exception as exc:
            get_logger().warning("web bridge not started: %s", exc)
        self._update_voice_label()
        self._set_state_view("idle", "")
        if not config.api_key():
            self._set_sub(f"Local | Hold {ptt_label(config.ptt_key)} or type 'help'", GREY)
        else:
            self._set_sub(f"Hold {ptt_label(config.ptt_key)} to talk · click to open chat", GREY)
        self.root.after(40, self._poll_queue)
        self.root.after(40, self._poll_ptt)
        self.root.after(70, self._tick)

    # ------------------------------------------------------------------ pill drawing
    def _layout_pill(self, width: int) -> None:
        for item in ("pillbg", "cost", "chev"):
            self.shell.delete(item)
        self.shell.configure(width=width, height=64)
        self.pill_bg = self.shell.create_polygon(
            *_round_points(3, 4, width - 3, 60, 19), smooth=True, splinesteps=24,
            fill=PANEL, outline="#2b3242", width=1.5, tags=("pill", "pillbg"),
        )
        self.shell.tag_lower(self.pill_bg)
        self.cost_item = self.shell.create_text(
            width - 34, 22, anchor="e", text=self._cost_text, fill=GREY, font=(FONT, 8), tags=("pill", "cost"),
        )
        self.chev_item = self.shell.create_text(
            width - 18, 22, anchor="e", text="▴" if self._expanded else "▾", fill=GREY,
            font=(FONT, 9), tags=("pill", "chev"),
        )
        self.shell.tag_bind("pill", "<Button-1>", self._on_pill_click)

    def _build_pill(self) -> None:
        self.shell = tk.Canvas(self.root, bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.shell.pack(fill="x")
        self._layout_pill(self.W_COLLAPSED)
        self.dot_item = self.shell.create_oval(20, 17, 30, 27, fill=GREY, outline="", tags=("pill",))
        self.state_item = self.shell.create_text(
            38, 22, anchor="w", text="● Idle", fill=FG, font=(FONT, 10, "bold"), tags=("pill",),
        )
        self.sub_item = self.shell.create_text(
            22, 45, anchor="w", text="", fill=GREY, font=(FONT, 9), tags=("pill",), width=0,
        )

    def _on_pill_click(self, _e=None) -> None:
        if self.agent.state in ("running", "needs_focus") and not getattr(self.agent, "building_scene", False):
            return
        # While paused, clicking the pill resumes (the subtitle says so).
        if self.agent.state == "paused":
            self.agent.resume()
            return
        self._set_expanded(not self._expanded)

    def _set_expanded(self, flag: bool) -> None:
        self._expanded = bool(flag)
        self._apply_geometry()
        if self._expanded:
            self.chat.see("end")
            try:
                self.entry.focus_set()
            except Exception:
                pass

    def _apply_geometry(self) -> None:
        W = self.W_EXPANDED if self._expanded else self.W_COLLAPSED
        H = self.H_EXPANDED if self._expanded else self.H_COLLAPSED
        sw = self.root.winfo_screenwidth()
        x = max(0, (sw - W) // 2)
        y = 8
        self._layout_pill(W)
        if self._expanded:
            if not self.panel.winfo_ismapped():
                self.panel.pack(fill="both", expand=True, padx=0, pady=0)
        else:
            self.panel.pack_forget()
        self.root.geometry(f"{W}x{H}+{x}+{y}")
        try:
            self.root.lift()
        except Exception:
            pass
        if getattr(self, "_pass_through", False):
            self._apply_click_through(True)

    def _overlay_hwnds(self) -> list[int]:
        out: list[int] = []
        for widget in (getattr(self, "root", None), getattr(self, "halo", None)):
            h = tk_window_handle(widget)
            if h:
                out.append(h)
        return out

    def _apply_click_through(self, enabled: bool) -> None:
        apply_overlay_click_through(self._overlay_hwnds(), bool(enabled), set_window_click_through)

    # ------------------------------------------------------------------ halo cursor
    def _build_halo(self) -> None:
        self.halo = tk.Toplevel(self.root)
        self.halo.overrideredirect(True)
        self.halo.attributes("-topmost", True)
        try:
            self.halo.attributes("-transparentcolor", TRANSPARENT)
        except Exception:
            pass
        self.halo.configure(bg=TRANSPARENT)
        self.halo_canvas = tk.Canvas(self.halo, width=48, height=48, bg=TRANSPARENT, highlightthickness=0, bd=0)
        self.halo_canvas.pack()
        self.halo_ring = self.halo_canvas.create_oval(7, 7, 41, 41, outline=ORANGE, width=2.5, fill="")
        self.halo.withdraw()

    def _tick(self) -> None:
        """Soft glow on the pill + the agent cursor halo (runs ~12x per second)."""
        if self._closing:
            return
        self._glow_phase = (self._glow_phase + 0.20) % (2 * math.pi)
        pulse = 0.5 + 0.5 * math.sin(self._glow_phase)
        state = self._agent_state
        if self.listen_owner is not None:
            base, dot, ring = RED, "#ff5a5a", TEAL
        elif state == "running":
            base, dot, ring = BLUE, AMBER, ORANGE
        elif state == "paused":
            base, dot, ring = AMBER, AMBER, AMBER
        elif state == "needs_focus":
            base, dot, ring = AMBER, AMBER, AMBER
        elif state == "awaiting_confirm":
            base, dot, ring = BLUE, BLUE, ORANGE
        elif state == "done":
            base, dot, ring = GREEN, GREEN, None
        elif state == "error":
            base, dot, ring = RED, RED, None
        else:
            base, dot, ring = None, GREY, None
        try:
            if base is not None:
                col = _mix("#2b3242", base, 0.35 + 0.65 * pulse)
                self.shell.itemconfig(self.pill_bg, outline=col, width=2.2)
                self.shell.itemconfig(self.dot_item, fill=_mix(dot, "#ffffff", 0.25 * pulse))
            else:
                self.shell.itemconfig(self.pill_bg, outline="#2b3242", width=1.5)
                self.shell.itemconfig(self.dot_item, fill=GREY)
        except Exception:
            pass
        # agent cursor halo
        if ring is not None:
            try:
                pt = ctypes.wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                self.halo_canvas.itemconfig(self.halo_ring, outline=ring)
                self.halo.geometry(f"48x48+{pt.x - 24}+{pt.y - 24}")
                if not self._halo_visible:
                    self.halo.deiconify()
                    self.halo.lift()
                    self._halo_visible = True
            except Exception:
                pass
        elif self._halo_visible:
            try:
                self.halo.withdraw()
            except Exception:
                pass
            self._halo_visible = False
        self.root.after(70, self._tick)

    # ------------------------------------------------------------------ widgets
    def _build(self) -> None:
        cfg = self.config
        self.root = tk.Tk()
        self.root.title("BlendVoice")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT)
        except Exception:
            pass
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Escape>", self._on_escape_key)
        self._build_pill()

        # expanded panel: chat + input + controls (hidden until the pill is clicked)
        self.panel = tk.Frame(self.root, bg=BG, padx=10, pady=4)
        bar = tk.Frame(self.panel, bg=BG)
        bar.pack(fill="x", pady=(0,4))
        self.ref_btn = tk.Button(bar, text="Reference image", command=self._reference, bg=PANEL,
                                 fg=FG, relief="flat", font=(FONT, 9), cursor="hand2")
        self.ref_btn.pack(side="left")
        self.key_btn = tk.Button(bar, text="Model key", command=self._key, bg=PANEL,
                                 fg=FG, relief="flat", font=(FONT, 9), cursor="hand2")
        self.key_btn.pack(side="right")
        self.free_speech = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text="Allow commands without wake word", variable=self.free_speech,
                       bg=BG, fg=GREY, selectcolor=BG, activebackground=BG,
                       font=(FONT, 8), cursor="hand2").pack(side="left",padx=5)
        modes=tk.Frame(self.panel,bg=BG)
        modes.pack(fill="x",pady=(0,4))
        self.engine_btn=tk.Button(modes,text="",command=self._cycle_engine,bg=PANEL,fg=FG,
                                  relief="flat",font=(FONT,9),cursor="hand2")
        self.engine_btn.pack(side="left")
        self._engine_label()
        tk.Button(modes,text="Use last scene",command=self._last_scene,bg=PANEL,fg=FG,
                  relief="flat",font=(FONT,9),cursor="hand2").pack(side="left",padx=6)
        tk.Button(modes,text="Show output",command=self._open_output,bg=PANEL,fg=FG,
                  relief="flat",font=(FONT,9),cursor="hand2").pack(side="right")
        self.chat = tk.Text(
            self.panel, bg=PANEL, fg=FG, wrap="word", relief="flat", state="disabled",
            font=(FONT, 10), padx=10, pady=8, height=8, spacing1=1, spacing3=2,
            highlightthickness=1, highlightbackground="#2b3242", highlightcolor="#2b3242",
        )
        self.chat.tag_configure("user", foreground=BLUE)
        self.chat.tag_configure("assistant", foreground=GREEN)
        self.chat.tag_configure("system", foreground=GREY)
        self.chat.tag_configure("speaker", font=(FONT, 10, "bold"))
        self.chat.pack(fill="both", expand=True)

        self.action_var = tk.StringVar(value="")
        tk.Label(
            self.panel, textvariable=self.action_var, bg=BG, fg=BLUE, font=(FONT, 8),
            anchor="w", justify="left", wraplength=576,
        ).pack(fill="x")
        self.detail_var = tk.StringVar(value="")
        tk.Label(
            self.panel, textvariable=self.detail_var, bg=BG, fg=GREY, font=(FONT, 8),
            justify="left", anchor="w", wraplength=576,
        ).pack(fill="x", pady=(0, 2))

        row = tk.Frame(self.panel, bg=BG, pady=2)
        row.pack(fill="x")
        self.ptt_btn = tk.Button(
            row, text=f"Hold to talk  ({ptt_label(cfg.ptt_key)})", bg="#263145", fg=FG, activebackground="#33415c",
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

        row2 = tk.Frame(self.panel, bg=BG, pady=3)
        row2.pack(fill="x")
        self.pause_btn = tk.Button(
            row2, text="Pause", command=self._toggle_pause, bg=PANEL, fg=FG, relief="flat",
            font=(FONT, 9), width=7, cursor="hand2",
        )
        self.pause_btn.pack(side="left")
        self.stop_btn = tk.Button(
            row2, text="Stop", command=lambda: self._kill("Stop button"), bg="#5a2226", fg="#ffd9d9",
            activebackground="#7a2c32", activeforeground="#ffffff", relief="flat", font=(FONT, 9, "bold"),
            width=6, cursor="hand2",
        )
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.mic_btn = tk.Button(
            row2, text="Hands-free", command=self._toggle_mic, bg=PANEL, fg=FG,
            relief="flat", font=(FONT, 8), cursor="hand2",
        )
        self.mic_btn.pack(side="left", padx=(6, 0))
        self.speak_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row2, text="Speak replies", variable=self.speak_var, command=self._toggle_speak, bg=BG, fg=GREY,
            selectcolor=BG, activebackground=BG, activeforeground=FG, font=(FONT, 8), cursor="hand2",
            highlightthickness=0, bd=0,
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            row2, text="Close", command=self._on_close, bg=PANEL, fg=GREY, relief="flat",
            font=(FONT, 8), cursor="hand2",
        ).pack(side="right")
        self.voice_var = tk.StringVar(value="")
        tk.Label(row2, textvariable=self.voice_var, bg=BG, fg=GREY, font=(FONT, 8)).pack(side="right", padx=(0, 6))

        self.root.bind("<Control-Return>", lambda e: self._on_entry_return(e))
        self._build_halo()
        self._apply_geometry()

    # ------------------------------------------------------------------ subtitle + chat feed
    def _set_sub(self, text: str, color: str = GREY) -> None:
        self._sub_text = " ".join(str(text).split())
        short = self._sub_text if len(self._sub_text) <= 58 else self._sub_text[:56] + "…"
        try:
            self.shell.itemconfig(self.sub_item, text=short, fill=color)
        except Exception:
            pass

    def _chat_insert(self, prefix: str, text: str, tag: str) -> None:
        text = " ".join(str(text).split())
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{prefix}: ", (tag, "speaker"))
        self.chat.insert("end", text + "\n", (tag,))
        self.chat.see("end")
        self.chat.configure(state="disabled")
        self._set_sub(f"{prefix}: {text}", {"user": BLUE, "assistant": GREEN}.get(tag, GREY))

    def _chat_animate(self, prefix: str, text: str, tag: str) -> None:
        if self._typing_running:
            self._typing_queue.append((prefix, text, tag))
            return
        self._typing_running = True
        self._typing_prefix = prefix
        self._typing_text = " ".join(str(text).split())
        self._typing_i = 0
        self.chat.configure(state="normal")
        self.chat.insert("end", f"{prefix}: ", (tag, "speaker"))
        self.chat.configure(state="disabled")
        self._set_sub(f"{prefix}: ", GREEN)
        self._tick_typing(tag)

    def _tick_typing(self, tag: str = "assistant") -> None:
        if self._closing:
            return
        step = 2
        chunk = self._typing_text[self._typing_i : self._typing_i + step]
        if chunk:
            self.chat.configure(state="normal")
            self.chat.insert("end", chunk, (tag,))
            self.chat.see("end")
            self.chat.configure(state="disabled")
            self._typing_i += step
            self._set_sub(f"{self._typing_prefix}: {self._typing_text[: self._typing_i]}", GREEN)
            self._typing_after = self.root.after(TYPE_MS, lambda: self._tick_typing(tag))
            return
        self.chat.configure(state="normal")
        self.chat.insert("end", "\n", (tag,))
        self.chat.see("end")
        self.chat.configure(state="disabled")
        self._typing_running = False
        if self._typing_queue:
            pfx, txt, t = self._typing_queue.pop(0)
            self._chat_animate(pfx, txt, t)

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
        try:
            self.agent.begin_typing_hold()
        except Exception:
            pass

    def _on_entry_focus_out(self, _e=None) -> None:
        try:
            self.agent.end_typing_hold()
        except Exception:
            pass
        if self.entry.get().strip() == "":
            self.entry.delete(0, "end")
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
        if self._maybe_answer_confirm(text):
            return
        try:
            self.agent.submit_text(text)
        finally:
            self.agent.end_typing_hold()

    # ------------------------------------------------------------------ buttons
    def _engine_label(self):
        names={"auto":"Automatic","modern":"Blender 4.5","legacy":"Blender 2.79"}
        self.engine_btn.configure(text="New builds  |  "+names.get(self.config.engine,"Automatic"))

    def _cycle_engine(self):
        if not self.agent.busy:
            self.config.engine={"auto":"modern","modern":"legacy","legacy":"auto"}[self.config.engine]
            self._engine_label()

    def _last_scene(self):
        from .scene_memory import latest
        if self.agent.busy:
            return
        from_history=latest(self.config.scene_dir)
        if not from_history:
            self._set_sub("No saved BlendVoice scene yet",AMBER)
            return
        folder,engine,plan=from_history
        self.agent.last_scene_path=folder
        self.agent.last_scene_brief=""
        self.config.reference=None
        self.config.share_reference=False
        self.ref_btn.configure(text="Reference image")
        self._chat_insert("Saved scene",folder.name+" | "+engine+" | "+
                          ", ".join(dict.fromkeys(o[0] for o in plan["items"])),"system")
        self._set_sub("Ready for a saved edit. Try 'make the roof blue'.",BLUE)

    def _open_output(self):
        import os
        folder=self.agent.last_scene_path or self.config.scene_dir
        if folder.is_dir():
            os.startfile(str(folder))
        else:
            self._set_sub("Build your first scene to create an output folder.",GREY)

    def _reference(self):
        if self.agent.busy:
            return
        if self.config.reference:
            self.config.reference = None
            self.config.share_reference = False
            self.ref_btn.configure(text="Reference image")
            self._set_sub("Reference removed", GREY)
            return
        name = filedialog.askopenfilename(parent=self.root, title="Choose a reference",
                                           filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")])
        if name:
            self.config.reference = Path(name)
            self.config.share_reference = bool(self.config.api_key() and messagebox.askyesno(
                "Reference mode", "Send a resized copy of this image to the configured model for an editable scene? "
                "Choose No for a local textured relief.", parent=self.root))
            self.ref_btn.configure(text="Clear reference")
            mode = "Cloud layout" if self.config.share_reference else "Say recreate layout or create relief"
            self._set_sub(mode + " | " + Path(name).name, BLUE)

    def _key(self):
        if self.agent.busy:
            return
        if self.config.base_url.rstrip("/") not in ("https://tokenharbor.ai", "https://tokenharbor.ai/v1"):
            self._set_sub("Use your configured provider's environment key.", AMBER)
            return
        if self._hands_free:
            self._toggle_mic()
        value = simpledialog.askstring("Token Harbor", "Session key for tokenharbor.ai. Leave blank to clear.",
                                       show="*", parent=self.root)
        if value is not None:
            self.config.session_key = value.strip()
            self.key_btn.configure(text="Key set" if self.config.session_key else "Model key")
            self._set_sub("Cloud planner enabled" if self.config.api_key() else "Using local scenes", BLUE)

    def _toggle_pause(self) -> None:
        if self.agent.state == "paused":
            self.agent.resume()
        elif self.agent.state == "running":
            self.agent.pause("Paused")
        self._refresh_pause_button()

    def _refresh_pause_button(self) -> None:
        self.pause_btn.configure(text="Resume" if self.agent.state == "paused" else "Pause")

    def _toggle_speak(self) -> None:
        if self.speak_var.get() and self._hands_free:
            self._toggle_mic()
        self.speaker.enabled = bool(self.speak_var.get())

    def _on_escape_key(self, _e=None) -> None:
        now = time.monotonic()
        if now - self._last_esc <= 1.0:
            self._last_esc = 0.0
            self._kill()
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

    def _kill(self, reason="Esc pressed twice"):
        self._voice_epoch += 1
        self.agent.stop(reason)
        self.q.put(("mic_off",))

    def _toggle_mic(self):
        if self._hands_free:
            self._voice_epoch += 1
            self._hands_free = False
            self.recorder.cancel()
            self._buffer.clear()
            self._clear_pending_audio()
            self.mic_btn.configure(text="Hands-free", bg=PANEL)
            self._set_sub("Hands-free off", GREY)
        elif self.listen_owner is None and not self._transcribing:
            self.speak_var.set(False)
            self.speaker.enabled = False
            self.speaker.stop_speaking()
            if not self.recorder.start():
                self._set_sub(self.recorder.error or "Microphone unavailable", RED)
                return
            self._voice_epoch += 1
            self._hands_free = True
            self.mic_btn.configure(text="Mic off", bg="#842930")
            self.root.after(80, self._listen_tick, self._voice_epoch)
        self._set_state_view(self.agent.state, self.agent.detail, force=True)
        if self._hands_free:
            self._set_sub('Say "Blender, add a cube" or "Blender, stop listening"', RED)

    def _clear_pending_audio(self):
        for audio in self._pending_audio:
            zero_audio(audio)
        self._pending_audio.clear()

    def _listen_tick(self, epoch):
        if self._closing or not self._hands_free or epoch != self._voice_epoch:
            return
        samples = self.recorder.drain()
        audio = self._buffer.feed(samples)
        if audio is not None:
            if len(self._pending_audio)>=2:
                zero_audio(self._pending_audio.pop(0))
                self._set_sub("Speech queue full. Dropped the oldest pending phrase.",AMBER)
            self._pending_audio.append(audio)
        if self._pending_audio and not self._transcribing:
            self._transcribing = True
            threading.Thread(target=self._transcribe_worker,
                             args=(self._pending_audio.pop(0),epoch,self.free_speech.get()),daemon=True).start()
        zero_audio(samples)
        self.root.after(80, self._listen_tick, epoch)

    def _start_listening(self, owner: str) -> None:
        if self._hands_free:
            self._toggle_mic()
        if self.listen_owner is not None or self._transcribing:
            return
        try:
            self.speaker.stop_speaking()
        except Exception:
            pass
        self._clear_placeholder()
        if not self.recorder.start():
            self.detail_var.set(self.recorder.error or "Microphone unavailable.")
            self._set_sub(self.recorder.error or "Microphone unavailable.", AMBER)
            self._set_placeholder("Type a request, correction or answer…")
            self.listen_owner = None
            return
        self._ptt_epoch = self._voice_epoch
        self.listen_owner = owner
        try:
            self.agent.begin_ptt_hold()
        except Exception:
            pass
        self.watch.ptt_grace(1.0)
        get_logger().info("ptt listening started (%s)", owner)
        self.shell.itemconfig(self.state_item, text="● Listening…", fill=RED)
        self.detail_var.set("Hold the key/button and speak; release to transcribe locally.")
        self._set_sub("Listening… release to send", RED)
        self.ptt_btn.configure(relief="sunken", bg="#4a2326")

    def _stop_listening(self, owner: str) -> None:
        if self.listen_owner != owner:
            return
        self.listen_owner = None
        self.ptt_btn.configure(relief="raised", bg="#263145")
        self.watch.ptt_grace(1.0)
        get_logger().info("ptt listening stopped")
        audio = self.recorder.stop()
        if self._ptt_epoch != self._voice_epoch:
            zero_audio(audio)
            self.agent.end_ptt_hold()
            self._show_idle_again()
            return
        if audio_is_silent(audio):
            zero_audio(audio)
            self.agent.end_ptt_hold()
            self.detail_var.set("Heard nothing (too short or silent). Hold the key while speaking.")
            self._show_idle_again()
            return
        self.shell.itemconfig(self.state_item, text="● Transcribing…", fill=AMBER)
        self._set_sub("Transcribing on this PC…", AMBER)
        self._transcribing = True
        first_load = not self.whisper.loaded
        self.detail_var.set(
            "Loading the local speech model (first use downloads it)…" if first_load else "Transcribing on this PC (audio never leaves it)…"
        )
        threading.Thread(target=self._transcribe_worker, args=(audio,), daemon=True, name="blendvoice-stt").start()

    def _transcribe_worker(self, audio, epoch=None, free=False) -> None:
        try:
            text = self.whisper.transcribe(audio)
            if epoch is not None:
                addressed = addressed_command(text)
                text = voice_request(addressed or (text if free else ""), self.agent.busy)
                if (text and not addressed and free and not self.agent.busy
                        and not (self.agent.last_scene_path and edit_for(text))
                        and not re.fullmatch("help|stop.*|mic off|microphone off|cancel|slow down|go slower|speed up|go faster|normal speed",text,re.I)
                        and not command_likely(text)):
                    text = ""
        except Exception as exc:
            text = ""
            self.whisper.error = f"Transcription failed: {exc}"
        finally:
            zero_audio(audio)
        self.q.put(("voice_text", text, epoch))

    def _show_idle_again(self) -> None:
        self._set_state_view(self.agent.state, self.agent.detail, force=True)
        self._set_placeholder("Type a request, correction or answer…")

    def _poll_ptt(self) -> None:
        if self._closing:
            return
        try:
            if self._ptt_guard is not None and self._ptt_guard.active:
                down = bool(self._ptt_guard.pressed)
            else:
                down = all(bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000) for vk in self._ptt_vks)
        except Exception:
            down = False
        if down and not self._ptt_was_down:
            self._start_listening("ptt")
        elif not down and self._ptt_was_down:
            self._stop_listening("ptt")
        self._ptt_was_down = down
        self.root.after(30, self._poll_ptt)

    # ------------------------------------------------------------------ confirmations
    def _confirm_from_worker(self, question: str) -> bool:
        box: dict = {"event": threading.Event(), "result": False, "answered": False}
        self.q.put(("confirm", question, box))
        while not box["event"].wait(0.15):
            if self.agent._stop_event.is_set():
                resolve_confirm(box, False)  # Stop closes the dialog and means NO
                return False
        return bool(box["result"])

    def _maybe_answer_confirm(self, text: str) -> bool:
        box = getattr(self, "_confirm_box", None)
        if not isinstance(box, dict) or box.get("answered"):
            return False
        ans = parse_confirm_answer(text)
        if ans is None:
            return False
        resolve_confirm(box, ans)
        self._event_confirm_answered(box)
        return True

    def _event_confirm_answered(self, box: dict) -> None:
        try:
            get_logger().info("confirm dialog answered=%s question=%s", box.get("result"), " ".join(str(box.get("question", "")).split())[:160])
        except Exception:
            pass

    def _close_confirm_dialog(self, box: dict) -> None:
        dlg = box.get("dialog") if isinstance(box, dict) else None
        if dlg is not None:
            try:
                dlg.destroy()
            except Exception:
                pass
        if isinstance(box, dict):
            box["dialog"] = None
            if getattr(self, "_confirm_box", None) is box:
                self._confirm_box = None

    def _ask_user(self, question: str, box: dict) -> None:
        """Non-blocking Tk dialog answered by Yes/No button, typed or spoken
        yes/no. Closing, Stop or timeout all mean NO."""
        prev = getattr(self, "_confirm_box", None)
        if isinstance(prev, dict) and not prev.get("answered"):
            resolve_confirm(prev, False)  # a new question cancels the old one
        box.setdefault("event", threading.Event())
        box.setdefault("result", False)
        box["answered"] = False
        box["question"] = str(question)
        box["dialog"] = None
        self._confirm_box = box
        try:
            dlg = tk.Toplevel(self.root)
            dlg.title("BlendVoice — confirm")
            try:
                dlg.attributes("-topmost", True)
            except Exception:
                pass
            dlg.configure(bg=BG, padx=14, pady=12)
            box["dialog"] = dlg
            tk.Label(
                dlg, text=str(question), bg=BG, fg=FG, justify="left", anchor="w", wraplength=420, font=(FONT, 10),
            ).pack(fill="x")
            row = tk.Frame(dlg, bg=BG, pady=8)
            row.pack(fill="x")
            yes_btn = tk.Button(row, text="Yes", width=8, command=lambda: self._answer_confirm(box, True), bg="#245a3a", fg="#eafff0", relief="flat", cursor="hand2")
            yes_btn.pack(side="left")
            no_btn = tk.Button(row, text="No", width=8, command=lambda: self._answer_confirm(box, False), bg="#5a2226", fg="#ffd9d9", relief="flat", cursor="hand2")
            no_btn.pack(side="left", padx=(8, 0))
            ans_var = tk.StringVar()

            def _on_dialog_return(_e=None):
                a = parse_confirm_answer(ans_var.get())
                if a is not None:
                    self._answer_confirm(box, a)
                return "break"

            ent = tk.Entry(dlg, textvariable=ans_var, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", font=(FONT, 10))
            ent.pack(fill="x", ipady=4)
            ent.bind("<Return>", _on_dialog_return)
            tk.Label(dlg, text="Click Yes/No, type yes/no here or in the chat box, or just say yes/no.", bg=BG, fg=GREY, font=(FONT, 8), wraplength=420, justify="left").pack(fill="x", pady=(6, 0))
            dlg.protocol("WM_DELETE_WINDOW", lambda: self._answer_confirm(box, False))
            dlg.after(int(CONFIRM_TIMEOUT_S * 1000), lambda: self._timeout_confirm(box))
            dlg.after(100, lambda: self._watch_confirm(box))
            try:
                dlg.update_idletasks()
                sw = dlg.winfo_screenwidth()
                x = max(0, (sw - dlg.winfo_width()) // 2)
                dlg.geometry(f"+{x}+120")
                ent.focus_set()
            except Exception:
                pass
        except Exception as exc:
            resolve_confirm(box, False)
            self._close_confirm_dialog(box)
            try:
                get_logger().warning("confirm dialog failed: %s", exc)
            except Exception:
                pass

    def _answer_confirm(self, box: dict, allowed: bool) -> None:
        if resolve_confirm(box, allowed):
            self._event_confirm_answered(box)
        self._close_confirm_dialog(box)

    def _timeout_confirm(self, box: dict) -> None:
        if resolve_confirm(box, False):
            try:
                get_logger().info("confirm dialog timed out after %ss -> NO", CONFIRM_TIMEOUT_S)
            except Exception:
                pass
        self._close_confirm_dialog(box)

    def _watch_confirm(self, box: dict) -> None:
        if box.get("event") is not None and box["event"].is_set():
            self._close_confirm_dialog(box)
            return
        if self.agent._stop_event.is_set():
            resolve_confirm(box, False)
            self._close_confirm_dialog(box)
            return
        dlg = box.get("dialog")
        if dlg is not None:
            try:
                dlg.after(100, lambda: self._watch_confirm(box))
            except Exception:
                pass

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
                    self._cost_text = f"${info['spent_today']:.4f} / ${info['cap']:.2f}"
                    self.shell.itemconfig(self.cost_item, text=self._cost_text)
                elif kind == "speak":
                    if self.speak_var.get():
                        self.speaker.enabled = True
                        self.speaker.speak(str(item[1]))
                elif kind == "confirm":
                    self._ask_user(str(item[1]), item[2])
                elif kind == "mic_off":
                    if self._hands_free:
                        self._toggle_mic()
                elif kind == "voice_text":
                    text = str(item[1] or "").strip()
                    epoch = item[2]
                    if epoch is not None:
                        self._transcribing = False
                        if epoch != self._voice_epoch or not self._hands_free:
                            continue
                        if self.whisper.error:
                            self._toggle_mic()
                            self._set_sub(self.whisper.error, RED)
                        elif text.lower() in {"stop listening", "mic off", "microphone off"}:
                            self._toggle_mic()
                        elif is_stop_command(text):
                            self._kill("Voice stop")
                        elif text and self.agent.state != "awaiting_confirm":
                            self.agent.submit_text(text)
                        continue
                    try:
                        if self._ptt_epoch != self._voice_epoch:
                            continue
                        if text and not self._maybe_answer_confirm(text):
                            self.agent.submit_text(text)
                    finally:
                        self._transcribing = False
                        self.agent.end_ptt_hold()
                    self._update_voice_label()
                    if self.agent.state != "running":
                        self._show_idle_again()
                    if not text:
                        message = self.whisper.error or "No speech detected. Hold the key while speaking."
                        self.detail_var.set(message)
                        self._set_sub(message, AMBER)
                elif kind == "ui":
                    self.detail_var.set(str(item[1]))
        except queue.Empty:
            pass
        self.root.after(40, self._poll_queue)

    def _set_state_view(self, state: str, detail: str, force: bool = False) -> None:
        self._agent_state = state
        self._agent_detail = detail
        # Collapse the panel when a run starts; while the agent is driving
        # Blender our windows are click-through/non-activating so they can never
        # sit over the viewport and steal a click. Paused/finished = clickable.
        collapse, passive = overlay_state_policy(state)
        if self.agent.building_scene:
            collapse, passive = state == "running" and detail == "Opening live Blender viewport", False
        if collapse and getattr(self, "_expanded", False):
            self._set_expanded(False)
        self._pass_through = passive
        try:
            self._apply_click_through(passive)
        except Exception:
            pass
        self._refresh_pause_button()
        colors = {
            "idle": GREY, "running": AMBER, "waiting_input": BLUE, "awaiting_confirm": BLUE,
            "paused": AMBER, "needs_focus": AMBER, "stopped": GREY, "done": GREEN, "error": RED,
        }
        labels = {
            "idle": "● Idle", "running": "● Working…", "waiting_input": "● Your answer needed",
            "awaiting_confirm": "● Confirm in the dialog", "paused": "⏸ Paused", "needs_focus": "⏸ Click Blender",
            "stopped": "■ Stopped", "done": "✓ Done", "error": "✕ Error",
        }
        detail = " ".join(str(detail or "").split())
        if state == "running":
            short = detail if detail else "Working…"
        elif state == "idle":
            short = f"Hold {ptt_label(self.config.ptt_key)} to talk, or click the pill to type."
        else:
            short = detail
        if self.listen_owner is None:
            label = labels.get(state, state)
            if self._hands_free:
                label = "MIC ON | " + label
            self.shell.itemconfig(self.state_item, text=label, fill=RED if self._hands_free else colors.get(state, FG))
            self.detail_var.set(short[:300])
            if state in ("stopped", "done", "error", "idle"):
                # Do not leave a stale "Paused — click here to Resume" hint behind
                # after the run has stopped/done (seen in a live screenshot).
                self.action_var.set("")
        if state == "waiting_input":
            self._set_placeholder("Type your answer…")
            if self.listen_owner is None:
                self.action_var.set(f"Question: {detail}")
                self._set_sub(f"Question: {detail}", BLUE)
        elif state in ("done", "stopped", "error"):
            if state != "done":
                self._set_sub(detail, colors[state])
            if not self._placeholder_on:
                self._set_placeholder("Type a new request…")
        elif state == "paused":
            self.action_var.set("Paused — click the pill (or the Resume button) to continue; the screen is re-checked on resume.")
            self._set_sub("Paused — click here to Resume", AMBER)
        elif state == "needs_focus":
            self.action_var.set(detail or "Blender is not focused — click the Blender window to continue.")
            self._set_sub("Click the Blender window to continue", AMBER)
        elif state == "running":
            if not self._typing_running and detail and not self._sub_text.startswith("BlendVoice"):
                self._set_sub(detail, BLUE)

    # ------------------------------------------------------------------ close
    def _on_close(self) -> None:
        self._closing = True
        self._clear_pending_audio()
        self._buffer.clear()
        try:
            if self._ptt_guard is not None:
                self._ptt_guard.stop()
            if self._bridge is not None:
                self._bridge.stop()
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
    cfg = config or Config()
    setup_logging(cfg)
    ui = BlendVoiceUI(cfg)
    ui.root.mainloop()
    return 0