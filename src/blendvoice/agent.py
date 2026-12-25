"""The BlendVoice agent loop.

One worker thread runs an asyncio loop that alternately
  1. captures the Blender window and reads the optional helper status,
  2. asks the vision model for a short JSONL action batch (streaming),
  3. parses, cost-accounts and safety-checks the batch,
  4. executes it with real mouse/keyboard input (foreground-locked),
and repeats until done/ask/stop, a limit is hit, or the user takes over.

Limits: optional explicit turn cap, progress watchdog, at most 3 screenshots in context, text
history trimmed by budget. The same failing attempt twice -> a "change your
method" warning; three times -> the run stops and reports.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from PIL import ImageChops

from .actions import Action, ActionParseError, ParsedBatch, flatten_sequence, parse_actions, sanitize_model_text
from .config import HELPER_SCRIPT, Config
from .done_check import snapshot_objects, verify_done_goal
from .coords import FrameGeometry, norm_to_screen
from .helper_status import areas_normalized, diff_status, read_status, summarize
from .input_ctl import FocusLost, InputBlocked, InputController, StopRequested
from .logs import get_logger
from . import local_commands
from .monitor import any_input_held
from .model_adapter import Cost, ModelError, VisionAdapter, create_adapter, user_content
from .pricing import DailyBudget, estimate_upper_bound, TOKENHARBOR_FLASH, TOKENHARBOR_FREE
from .prompt import build_system_prompt, observation_text
from .safety import Decision, GateContext, check_action
from .skills import Skill, load_skills, select_skills
from .windows import (
    BlenderWindow,
    blender_window_warning,
    capture_blender_window,
    discover_blender,
    find_blender_window,
    focus_window,
    foreground_info,
    image_to_jpeg,
    is_blender_foreground,
    launch_blender,
)

STATES = ("idle", "running", "waiting_input", "awaiting_confirm", "paused", "needs_focus", "stopped", "done", "error")
TERMINAL = {"idle", "stopped", "done", "error"}
MAX_RECOVERIES = 4  # automatic "send the screenshot back to the model to diagnose" turns per run
RUN_JOIN_TIMEOUT = 5.0  # max wait for a stopped old worker before refusing to start a new run

_GREETING_WORDS = {"hi", "hello", "hey", "hiya", "howdy", "yo", "there", "greetings"}
_SMALLTALK_WORDS = _GREETING_WORDS | {
    "how", "are", "you", "doing", "today", "going", "it", "its", "it's", "whats", "what's",
    "up", "hows", "how's", "howre", "how're", "thanks", "thank", "so", "much", "very",
    "good", "morning", "afternoon", "evening", "nice", "to", "see", "meet", "well", "fine", "great",
}
# Questions that are just polite offers - any reply to them is a fresh command.
_OFFER_QUESTIONS = (
    "what would you like me to do", "what would you like me to build", "what would you like to do",
    "what should i build", "what should we build", "what should i do", "how can i help", "how may i help",
    "anything else", "what next", "what should i do next", "what would you like to build",
)
_TASK_VERBS = {
    "make", "build", "create", "add", "delete", "remove", "open", "render", "move", "scale", "rotate",
    "colour", "color", "paint", "save", "export", "import", "model", "draw", "extrude", "bevel", "inset",
    "join", "apply", "set", "change", "turn", "fix", "undo", "clear", "start", "launch", "show", "switch",
    "rename", "duplicate", "hide", "select", "deselect", "place", "put", "sculpt", "shade", "smooth",
}


_ADDITIVE_TEXT_PREFIXES = ("add ", "duplicate", "extrude", "copy ", "paste", "instance")

_VIEW_KEYS = {
    "numpad0", "numpad1", "numpad2", "numpad3", "numpad4", "numpad5", "numpad6", "numpad7",
    "numpad8", "numpad9", "numpadperiod", "numpadadd", "numpadsubtract", "numpadmultiply",
    "z", "home", "end", "pageup", "pagedown",
}


def is_stop_command(text: str) -> bool:
    """Local stop phrases: stop / stop it / stop please / stop, stop / ruk jao
    (NOT sentences like "stop the bevel at 3")."""
    tokens = re.findall(r"[a-z]+", str(text or "").lower())
    if not tokens:
        return False
    joined = " ".join(tokens)
    if joined in {"stop", "stop it", "stop please", "stop stop", "please stop", "stop it please",
                  "stop now", "stop everything", "cancel", "cancel that", "abort", "ruk jao", "ruko", "ruko jao"}:
        return True
    if tokens[0] == "stop" and all(t in {"stop", "it", "please", "now", "everything", "right", "cancel"} for t in tokens):
        return True
    return False


def _is_view_only_action(action: Action) -> bool:
    """View/navigation actions whose result is only visible in pixels (scene
    facts stay unchanged); helper-diff no-change checks must not flag them."""
    name = action.name
    if name == "look":
        return True
    if name in ("scroll", "move", "click", "double_click", "right_click", "drag", "type"):
        return True
    if name == "key":
        k = str(action.args.get("key", "")).lower()
        return k in _VIEW_KEYS or k in ("space", "escape")
    if name == "hotkey":
        keys = [str(k).lower() for k in (action.args.get("keys") or [])]
        return keys in (["shift", "z"], ["control", "space"], ["shift", "space"])
    if name == "sequence":
        subs = flatten_sequence(action)
        return bool(subs) and all(_is_view_only_action(s) for s in subs)
    return False


def _is_additive_batch(text: str) -> bool:
    """True when replaying this batch would stack duplicate geometry.

    Detects operator-search creations ("Add Cube", "Add Cylinder", "Duplicate",
    "Extrude", ...) and the Shift+A / Shift+D hotkeys. Used by the repeat-loop
    breaker: an identical CREATING batch is blocked instead of executed, because
    a second copy on the same spot makes overlapping faces z-fight/flicker in
    Rendered view (measured live: 3x the same "Add Cube" pane made a good house
    look glitched, and the model looped toggling views until the cycle stop).
    """
    try:
        parsed = parse_actions(text)
    except Exception:
        parsed = None
    if parsed is None or not parsed.actions:
        return False
    steps: list[Action] = []
    for a in parsed.actions:
        if a.name == "sequence":
            steps.extend(flatten_sequence(a))
        else:
            steps.append(a)
    for a in steps:
        if a.name == "type":
            t = str(a.args.get("text", "")).strip().lower()
            if t == "add" or t.startswith(_ADDITIVE_TEXT_PREFIXES):
                return True
        if a.name == "hotkey":
            keys = [str(k).lower() for k in a.args.get("keys", [])]
            if "shift" in keys and any(k in ("d", "a") for k in keys):
                return True
    return False


def batch_failure_key(actions: list[Action]) -> str:
    """Failure-tracker key built from the WHOLE action batch including typed text."""
    try:
        return "|".join(a.to_json() for a in actions)[:300]
    except Exception:
        return "|".join(str(a.brief()) for a in actions)[:300]


def _looks_like_new_task(text: str, question: str = "") -> bool:
    """While the agent is in waiting_input (it asked a question), decide whether
    the next user message is an ANSWER to that question or a NEW command/task.
    Without this, a model that asks 'What would you like me to do?' traps every
    later command inside the old session (the 'I'm doing well, thanks!' loop)."""
    low = " ".join((text or "").lower().split()).strip(" .!?")
    if not low:
        return False
    q = " ".join((question or "").lower().split())
    if any(p in q for p in _OFFER_QUESTIONS):
        return True
    words = [w.strip(".,!?;:'\"") for w in low.replace(",", " ").split()]
    words = [w for w in words if w]
    if len(words) >= 2 and any(w in _TASK_VERBS for w in words):
        return True
    if len(words) >= 7:
        return True
    return False
_LOCAL_PHRASE_REPLIES = {
    "how are you": "I'm ready to help — what should we build in Blender?",
    "how are you doing": "I'm ready to help — what should we build in Blender?",
    "how's it going": "All set — what should we build in Blender?",
    "thanks": "You're welcome!",
    "thank you": "You're welcome!",
    "thank you so much": "You're welcome!",
    "thx": "You're welcome!",
    "good morning": "Good morning! What should I build in Blender?",
    "good afternoon": "Good afternoon! What should I build in Blender?",
    "good evening": "Good evening! What should I build in Blender?",
    "bye": "Goodbye!",
    "goodbye": "Goodbye!",
}


def local_reply_for(text: str) -> str | None:
    """Instant local replies for greetings / thanks: no model call, no Blender
    launch, no screenshot. Keeps 'hi' a one-word, zero-latency answer."""
    low = " ".join((text or "").lower().split()).strip(" .!?")
    if not low:
        return None
    if low in _LOCAL_PHRASE_REPLIES:
        return _LOCAL_PHRASE_REPLIES[low]
    words = [w.strip(".,!?;:'\"") for w in low.replace(",", " ").split()]
    words = [w for w in words if w]
    if words and all(w in _GREETING_WORDS for w in words):
        return "Hello! What should I build in Blender?"
    # Greeting and/or small talk mixed together, e.g. "Hi, how are you?"
    if words and all(w in _SMALLTALK_WORDS for w in words):
        if "thank" in words or "thanks" in words:
            return "You're welcome!"
        asks_how = any(w in {"how", "how's", "hows", "how're", "howre", "what's", "whats"} for w in words)
        if asks_how:
            return "Hello! I'm doing well and ready to help — what should we build in Blender?"
        if any(w in _GREETING_WORDS for w in words):
            return "Hello! What should I build in Blender?"
        return "Hello! What should I build in Blender?"
    return None


def _short_fields(data: dict[str, Any], limit: int = 420) -> str:
    """Compact one-line rendering of event fields for the log file."""
    out: dict[str, Any] = {}
    for k, v in data.items():
        if isinstance(v, str) and len(v) > 260:
            v = v[:260] + "…"
        out[k] = v
    try:
        s = json.dumps(out, ensure_ascii=False, default=str)
    except Exception:
        s = str(out)
    return s if len(s) <= limit else s[:limit] + "…"

# A frame counts as changed when more than this fraction of pixels differ by
# more than the brightness level below.
_FRAME_DIFF_FRACTION = 0.0004
_FRAME_DIFF_LEVEL = 10


class CorrectionRequested(Exception):
    """A user correction arrived; stop at a safe point and re-plan."""


class RunContext:
    """Per-run identity and independent stop/abort events (3.6)."""

    def __init__(self, run_id: str):
        self.id = run_id
        self.stop_event = threading.Event()
        self.abort_event = threading.Event()


class SafetyAbort(Exception):
    """Mid-sequence safety gate refused/denied an action; remaining keys stop."""


class RunStopped(Exception):
    def __init__(self, state: str, detail: str):
        super().__init__(detail)
        self.state = state
        self.detail = detail


def frame_changed(a, b, fraction: float = _FRAME_DIFF_FRACTION, level: int = _FRAME_DIFF_LEVEL) -> bool:
    """True when two PIL frames differ visibly (fraction of pixels)."""
    if a is None or b is None:
        return True
    if a.size != b.size:
        return True
    ga = a.convert("L")
    gb = b.convert("L")
    diff = ImageChops.difference(ga, gb)
    hist = diff.histogram()
    total = float(ga.size[0] * ga.size[1]) or 1.0
    changed = sum(hist[level + 1 :]) / total
    return changed > fraction


def frame_diff_fraction(a, b, level: int = _FRAME_DIFF_LEVEL) -> float:
    if a is None or b is None or a.size != b.size:
        return 1.0
    ga, gb = a.convert("L"), b.convert("L")
    hist = ImageChops.difference(ga, gb).histogram()
    return sum(hist[level + 1 :]) / float(ga.size[0] * ga.size[1] or 1)


@dataclass
class FailureNote:
    level: int
    message: str
    key: str


class FailureTracker:
    """Counts consecutive identical failures: 2 -> change method, 3 -> stop."""

    def __init__(self) -> None:
        self.last_key: str | None = None
        self.count = 0

    def record(self, key: str, message: str) -> FailureNote:
        if key == self.last_key:
            self.count += 1
        else:
            self.last_key = key
            self.count = 1
        text = message
        if self.count == 2:
            text += (
                " This is the SECOND time the same attempt failed. Do not repeat it:"
                " change your method (different menu or operator search, different coordinates,"
                " zoom/frame the view, or undo and rebuild)."
            )
        elif self.count >= 3:
            text += f" The same attempt failed {self.count} times; stopping and reporting."
        return FailureNote(level=self.count, message=text, key=key)

    def reset(self) -> None:
        self.last_key = None
        self.count = 0


@dataclass
class Frame:
    img: Any  # PIL image of the Blender client area
    jpeg: bytes
    image_size: tuple[int, int]  # size the model sees (JPEG)
    geo: FrameGeometry
    win: BlenderWindow
    method: str
    at: float = field(default_factory=time.time)


class Callbacks:
    """UI hooks. Every method is optional; the worker thread calls them."""

    def on_state(self, state: str, detail: str = "") -> None: ...
    def on_transcript(self, role: str, text: str) -> None: ...
    def on_action(self, text: str) -> None: ...
    def on_cost(self, info: dict) -> None: ...
    def on_turn(self, turn: int, max_turns: int) -> None: ...
    def on_speak(self, text: str) -> None: ...
    def confirm(self, question: str) -> bool: return False


class Agent:
    def __init__(
        self,
        config: Config | None = None,
        callbacks: Callbacks | None = None,
        adapter: VisionAdapter | None = None,
        controller: InputController | None = None,
        budget: DailyBudget | None = None,
        skills: list[Skill] | None = None,
    ):
        self.config = config or Config()
        self.search_subject = None
        self.last_scene_brief = ""
        self.last_scene_path = None
        self.scene_status_file = None
        self.slow_build = False
        self.building_scene = False
        self.cb: Callbacks = callbacks or Callbacks()
        self._injected_adapter = adapter
        self.adapter: VisionAdapter | None = adapter
        self._tls = threading.local()
        self._run_counter = 0
        self._run = RunContext(time.strftime("%Y%m%d-%H%M%S") + "-00")
        self.abort_event = self._run.abort_event
        self.controller = controller or InputController(self.abort_event)
        self.budget = budget or DailyBudget(self.config.daily_cap_usd, path=self.config.budget_file)
        self.skills = skills if skills is not None else load_skills()

        self.state = "idle"
        self.detail = ""
        self.task = ""
        self.turn = 0
        self.max_turns = self.config.max_turns
        self.history: list[dict] = []
        self.total_usd = 0.0
        self.last_cost: Cost | None = None
        self.hwnd: int | None = None
        self.final_summary: str | None = None
        self.question: str | None = None
        self.run_id = self._run.id

        self._lock = threading.RLock()
        self._stop_event = self._run.stop_event
        self._pause_flag = threading.Event()
        self._resume = threading.Event()
        self._wake = threading.Event()
        self._correction_event = threading.Event()
        self._pending_user: deque[str] = deque()
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stream_task: asyncio.Task | None = None
        self._streaming = False
        self._stop_reason = ""
        self._current_action_changes = False
        self._looked_after = False
        self._record_dir: Path | None = None
        self._record_count = 0
        self._recent_notes = ""
        self._last_say = ""
        self._user_took_over_since_edit = False
        self._assistant_edit_count = 0
        self._frame: Frame | None = None
        self._prev_frame: Frame | None = None
        self._prev_change_sig = ""
        self._prev_change_desc = ""
        self._batch_feedback: list[str] = []
        self._batch_had_change = False
        self._batch_sig = ""
        self._batch_desc = ""
        self._failure = FailureTracker()
        self._verify_summary: str | None = None
        self._done_once = False
        self._last_reply_sig = ""
        self._reply_repeat = 0
        self._reply_hist: list[str] = []
        self._issue: str | None = None
        self._recoveries = 0
        self._fallback_used = False
        self._last_props_click: tuple[float, float, str] | None = None
        self._pause_gen = 0
        self._manual_pause = False
        self._takeover_pause = False
        self._resume_by_user = False
        self._resume_note = ""
        self._baseline_objects: dict | None = None
        self._baseline_names: set[str] | None = None
        self._session_created: set[str] = set()
        self._axis_pending = False
        self._baseline_names = None
        self._scene_fp = None
        self._agent_change_depth = 0
        self._pending_agent_change = False
        self._last_input_at = 0.0
        self._input_was_undo = False
        self._backups: dict[str, str] = {}
        self._last_helper_stale = False
        self._batch_fact_changed = False
        self._batch_fact_nothing = False
        self._batch_view_only = True
        self._batch_input_sent = False
        self._batch_created_object = False
        self._last_batch_sent_sig = ""
        self._last_batch_created_sig = ""
        self._session_record = self._new_session_record()
        self._active_corrections: list[str] = []
        self._session_file: str | None = None
        self._typing_hold = False
        self._ptt_hold = False
        self._version_warned = False
        self._asked_confirmations = set()
        self._typing_event = threading.Event()
        try:
            self.controller.user_hold = self._typing_event
        except Exception:
            pass
        self._watch = None

    def set_watch(self, watch: Any) -> None:
        """Attach the input monitor so BlendVoice's own focus calls can be
        excluded from user-takeover detection."""
        self._watch = watch

    def _current_run(self) -> "RunContext":
        r = getattr(self._tls, "run", None)
        return r if r is not None else self._run

    def _stop_ev(self) -> threading.Event:
        return self._current_run().stop_event

    def _suppress_takeover(self, seconds: float = 0.6) -> None:
        if self._watch is not None:
            try:
                self._watch.suppress(seconds)
            except Exception:
                pass

    # ------------------------------------------------------------------ state
    def _set_state(self, state: str, detail: str = "") -> None:
        self.state = state
        self.detail = detail
        try:
            get_logger().info("state=%s %s", state, " ".join(str(detail or "").split())[:240])
        except Exception:
            pass
        try:
            self.cb.on_state(state, detail)
        except Exception:
            pass

    def _transcript(self, role: str, text: str) -> None:
        try:
            get_logger().info("transcript[%s] %s", role, " ".join(str(text or "").split())[:300])
        except Exception:
            pass
        try:
            self.cb.on_transcript(role, text)
        except Exception:
            pass

    def _event(self, kind: str, **data: Any) -> None:
        try:
            data.setdefault("run_id", self._current_run().id)
        except Exception:
            pass
        # 1) always log locally (rotating file in the data dir)
        try:
            lg = get_logger()
            line = "%s %s" % (kind, _short_fields(data))
            if kind in ("failure", "model_error", "stop", "finish"):
                lg.warning(line)
            elif kind in ("action", "action_result"):
                lg.debug(line)
            else:
                lg.info(line)
        except Exception:
            pass
        # 2) also keep the per-run recording events.jsonl when recording
        if self._record_dir is None:
            return
        try:
            self._record_dir.mkdir(parents=True, exist_ok=True)
            with (self._record_dir / "events.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"t": round(time.time(), 3), "kind": kind, **data}, ensure_ascii=False) + "\n")
        except Exception:
            pass

    # ------------------------------------------------------------------ public control
    def start_task(self, task: str, record: bool = True) -> None:
        task = " ".join((task or "").split())
        if not task:
            return
        with self._lock:
            if self.state not in TERMINAL:
                # A new instruction while busy is a correction.
                self._queue_user(task)
                return
            old_thread = self._thread
            old_run = self._run
            if old_thread is not None and old_thread.is_alive() and old_thread is not threading.current_thread():
                # Never let an old worker overlap a new run: signal its own
                # events and wait until it has really exited.
                old_run.stop_event.set()
                old_run.abort_event.set()
                old_thread.join(timeout=RUN_JOIN_TIMEOUT)
                if old_thread.is_alive():
                    self._event("start_blocked", reason="old run is still alive", old_run_id=old_run.id, task=task)
                    self._transcript("system", "Previous run is still stopping; the new task was NOT started. Try again in a moment.")
                    return
            self._run_counter += 1
            run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{self._run_counter:02d}"
            run = RunContext(run_id)
            self._run = run
            self.run_id = run_id
            self._stop_event = run.stop_event
            self.abort_event = run.abort_event
            self.controller.abort_event = run.abort_event
            self._reset_session(task)
            self._prepare_task_record(task)
            base = Path(self.config.record_dir) if self.config.record_dir else self.config.runs_dir
            if record:
                self._record_dir = base / self.run_id
            else:
                self._record_dir = None
            self._event("task", task=task, run_id=run_id)
            self._event("run_start", run_id=run_id, task=task[:160])
            self._set_state("running", "Starting…")
            self._thread = threading.Thread(target=self._thread_main, args=(run,), name=f"blendvoice-agent-{run_id}", daemon=True)
            self._thread.start()

    def _reset_session(self, task: str) -> None:
        self.task = task
        self.turn = 0
        self.history = []
        self.total_usd = 0.0
        self.last_cost = None
        self.final_summary = None
        self.question = None
        self._pause_flag.clear()
        self._resume.clear()
        self._wake.clear()
        self._correction_event.clear()
        self._pending_user.clear()
        self._streaming = False
        self._stop_reason = ""
        self._recent_notes = ""
        self._last_say = ""
        self._user_took_over_since_edit = False
        self._assistant_edit_count = 0
        self._frame = None
        self._prev_frame = None
        self._prev_change_sig = ""
        self._prev_change_desc = ""
        self._verify_summary = None
        self._done_once = False
        self._last_reply_sig = ""
        self._reply_repeat = 0
        self._reply_hist = []
        self._issue = None
        self._recoveries = 0
        self._fallback_used = False
        self._asked_confirmations = set()
        self._failure.reset()
        self._record_count = 0
        self._last_props_click = None
        self._pause_gen += 1
        self._manual_pause = False
        self._takeover_pause = False
        self._resume_by_user = False
        self._resume_note = ""
        self._baseline_objects = None
        self._baseline_names = None
        self._session_created = set()
        self._axis_pending = False
        self._scene_fp = None
        self._agent_change_depth = 0
        self._pending_agent_change = False
        self._last_input_at = 0.0
        self._input_was_undo = False
        self._backups = {}
        self._last_helper_stale = False
        self._batch_fact_changed = False
        self._batch_fact_nothing = False
        self._batch_view_only = True
        self._batch_input_sent = False
        self._batch_created_object = False
        self._last_batch_sent_sig = ""
        self._last_batch_created_sig = ""
        self._typing_hold = False
        self._ptt_hold = False
        self._typing_event.clear()

    def begin_typing_hold(self) -> None:
        """The user focused/types in BlendVoice's own input box: immediately
        hold the agent so no letter can reach Blender and no synthetic input
        can be injected into our own UI (4.1)."""
        with self._lock:
            if self.state != "running":
                return
            self._typing_hold = True
            self._typing_event.set()
            self._pause_gen += 1
            self._manual_pause = False
            self._takeover_pause = False
            self._resume_by_user = False
            self._pause_flag.set()
        self._set_state("paused", "Paused: you are typing in BlendVoice. Send your message or click Resume.")
        self._event("typing_hold")

    def end_typing_hold(self) -> None:
        if not self._typing_hold:
            return
        self._typing_hold = False
        if not self._ptt_hold:
            self._typing_event.clear()
        self._event("typing_hold_end")
        if self.state == "paused" and self._pause_flag.is_set() and not self._manual_pause and not self._takeover_pause and not self._ptt_hold:
            self._resume.set()
            self._wake.set()

    def begin_ptt_hold(self) -> None:
        """Push-to-talk started: hold the agent and release any keys/buttons it
        still holds, so a physically held Alt cannot turn its next G/R/S into
        an Alt shortcut (4.2)."""
        with self._lock:
            self._ptt_hold = True
            self._typing_event.set()
            if self.state == "running":
                self._pause_gen += 1
                self._manual_pause = False
                self._takeover_pause = False
                self._resume_by_user = False
                self._pause_flag.set()
                was_running = True
            else:
                was_running = False
        try:
            self.controller.release_all(cancel_operation=True)
        except Exception:
            pass
        if was_running:
            self._set_state("paused", "Paused: push-to-talk is active. Release the talk key to continue.")
            self._event("ptt_hold")

    def end_ptt_hold(self) -> None:
        if not self._ptt_hold:
            return
        self._ptt_hold = False
        if not self._typing_hold:
            self._typing_event.clear()
        self._event("ptt_hold_end")
        if self.state == "paused" and self._pause_flag.is_set() and not self._manual_pause and not self._takeover_pause and not self._typing_hold:
            self._resume.set()
            self._wake.set()

    def _queue_user(self, text: str) -> None:
        self._record_request(text)
        self._add_active_correction(text)
        with self._lock:
            self._pending_user.append(text)
            self._correction_event.set()
            self.end_typing_hold()
            self.end_ptt_hold()
            self._wake.set()
            if self.state == "paused":
                # A correction while paused resumes into a fresh plan.
                self._pause_flag.clear()
                self._resume.set()
            if self.state in ("running", "awaiting_confirm", "paused"):
                # Cancel an in-flight model stream; actions stop at the next safe point.
                if self._streaming and self._loop is not None:
                    try:
                        self._loop.call_soon_threadsafe(self._cancel_stream_task)
                    except Exception:
                        pass

    def _cancel_stream_task(self) -> None:
        task = self._stream_task
        if task is not None and not task.done():
            task.cancel()

    def submit_text(self, text: str) -> None:
        """Typed or transcribed user text: task, answer, correction or command."""
        text = " ".join((text or "").split())
        if not text:
            return
        self._transcript("user", text)
        low = text.lower().strip(" .!?")
        from .scene_brain import strip_intro
        pace = strip_intro(low)
        if pace in ("slow down", "go slower", "speed up", "go faster", "normal speed"):
            self.slow_build = pace in ("slow down", "go slower")
            self._transcript("system", "Live builds at slow speed." if self.slow_build else "Live builds at full speed.")
            return
        # Local control words are handled WITHOUT a model call.
        if is_stop_command(text):
            self.stop("user said stop")
            return
        if low in ("pause", "hold", "hold on", "wait a moment", "pause please"):
            if self.state == "paused":
                self._pause_gen += 1
                self._manual_pause = True
                self._takeover_pause = False
                self._resume.clear()
            elif self.state == "running":
                self.pause("user said pause")
            elif self.state in ("idle", "done", "stopped", "error"):
                self._transcript("system", "Nothing is running.")
            return
        if low in ("resume", "continue", "go on", "keep going", "resume please"):
            if self.state == "paused":
                self.resume()
            return
        if self.state in TERMINAL:
            quick = local_reply_for(text)
            if quick:
                self._transcript("assistant", quick)
                self._set_state("done", quick)
                try:
                    self.cb.on_speak(quick)
                except Exception:
                    pass
                return
        from . import references
        browser_command = references.selection(pace) is not None or references.query(pace)
        if self.state == "waiting_input" and (browser_command or _looks_like_new_task(text, self.question or "")):
            # A model question (e.g. "What would you like me to do?") must not trap
            # later commands in the old session: end it and start the new task.
            old = self._thread
            self._transcript("system", "New request — starting a fresh task instead of answering the old question.")
            self.stop("replaced by a new request")
            if old is not None and old is not threading.current_thread():
                old.join(3.0)
            self.start_task(text)
            return
        with self._lock:
            if self.state in ("running", "awaiting_confirm", "paused", "waiting_input"):
                self._event("user", text=text, during=self.state)
                self._queue_user(text)
                return
        self.start_task(text)

    def pause(self, reason: str = "Paused", auto_resume: bool = False) -> None:
        if self.state != "running":
            return
        with self._lock:
            self._pause_gen += 1
            gen = self._pause_gen
            self._manual_pause = not auto_resume
            self._takeover_pause = bool(auto_resume)
            self._resume_by_user = False
            self._pause_flag.set()
        if auto_resume:
            self._set_state("paused", reason + " — will resume automatically after 2 s idle with nothing held.")
            self._schedule_auto_resume(gen)
        else:
            self._set_state("paused", reason + " — Resume re-checks the screen before continuing.")
        self._event("pause", reason=reason, auto_resume=bool(auto_resume))

    def _schedule_auto_resume(self, gen: int) -> None:
        """After a takeover pause, wait for 2 s with no user input and nothing
        physically held, then continue automatically. A pause the user asked
        for never calls this."""
        watch = self._watch

        def _idle() -> float:
            mon = getattr(watch, "monitor", None)
            try:
                if mon is not None and hasattr(mon, "idle_for"):
                    return float(mon.idle_for())
            except Exception:
                pass
            last = getattr(mon, "last_user_input", None) if mon is not None else getattr(watch, "last_user_input", None)
            if last is None:
                return 999.0
            return max(0.0, time.monotonic() - float(last))

        def run() -> None:
            run_stop = self._stop_ev()
            while True:
                if (
                    run_stop.is_set()
                    or self._pause_gen != gen
                    or self.state != "paused"
                    or not self._pause_flag.is_set()
                ):
                    return
                if _idle() >= 2.0 and not any_input_held():
                    with self._lock:
                        if (
                            run_stop.is_set()
                            or self._pause_gen != gen
                            or self.state != "paused"
                            or not self._pause_flag.is_set()
                        ):
                            return
                        self._resume.set()
                        self._wake.set()
                    self._event("auto_resume", idle_s=round(_idle(), 2))
                    self._transcript("system", "Input idle for 2 s with nothing held — resuming automatically with a fresh look.")
                    return
                time.sleep(0.1)

        threading.Thread(target=run, name="blendvoice-auto-resume", daemon=True).start()

    def resume(self) -> None:
        if self.state != "paused":
            return
        self.end_typing_hold()
        self.end_ptt_hold()
        with self._lock:
            self._pause_gen += 1  # invalidate any pending automatic resume
            self._resume_by_user = True
            self._manual_pause = False
            self._resume.set()
            self._wake.set()
        self._event("resume", by_user=True)

    def stop(self, reason: str = "Stopped by user") -> None:
        with self._lock:
            was_active = self.state not in TERMINAL
            self._stop_reason = reason
            run = self._current_run()
            run_id = run.id
            run.stop_event.set()
            run.abort_event.set()
            if self._run is run:
                self._stop_event = run.stop_event
                self.abort_event = run.abort_event
            self._resume.set()
            self._wake.set()
            if self._streaming and self._loop is not None:
                try:
                    self._loop.call_soon_threadsafe(self._cancel_stream_task)
                except Exception:
                    pass
            self._event("stop", reason=reason, run_id=run_id)
            if was_active:
                # Reflect the stop immediately; release held input in the background.
                self._set_state("stopped", reason)
                threading.Thread(target=self._release_inputs, args=(True,), daemon=True).start()
            else:
                self._set_state("stopped", "Nothing is running.")

    def _release_inputs(self, cancel_operation: bool) -> None:
        try:
            self.controller.release_all(cancel_operation=cancel_operation)
        except Exception:
            pass

    def user_takeover(self, kind: str = "") -> None:
        """Called by the input monitor when the real user touches Blender."""
        if self.state not in ("running", "awaiting_confirm"):
            if self.state == "paused":
                self._user_took_over_since_edit = True
                self._agent_change_depth = 0
                self._assistant_edit_count = 0
            return
        self._user_took_over_since_edit = True
        self._agent_change_depth = 0
        self._assistant_edit_count = 0
        info = dict(getattr(self._watch, "last_takeover_info", {}) or {})
        detail = f"{info.get('device', 'input')} {info.get('event', kind)}"
        if info.get("distance"):
            detail += f", distance {info.get('distance')} px"
        if info.get("injected"):
            detail += ", injected by other software"
        self._transcript("system", f"Paused: you used the mouse/keyboard in Blender ({detail}).")
        self.pause("Paused: you took over the mouse/keyboard", auto_resume=True)
        self._event("takeover", input_kind=kind, **info)

    def note_undo_possible(self) -> bool:
        """Ctrl+Z is only pressed when the latest real scene change was the
        assistant's (view/selection/mode changes do not count as edits)."""
        return self._agent_change_depth > 0 and not self._user_took_over_since_edit

    @property
    def busy(self) -> bool:
        return self.state not in TERMINAL

    def wait(self, timeout: float | None = None) -> str:
        """Block until the worker thread ends (or timeout). Returns state."""
        t = self._thread
        if t is not None:
            t.join(timeout)
        return self.state

    # ------------------------------------------------------------------ worker thread
    def _thread_main(self, run: "RunContext | None" = None) -> None:
        run = run or self._current_run()
        self._tls.run = run
        try:
            asyncio.run(self._run_session())
        except asyncio.CancelledError:
            if run.stop_event.is_set():
                self._finish("stopped", f"Stopped: {self._stop_reason or 'cancelled'}.", speak=False)
            elif not self.state in TERMINAL:
                self._finish("error", "Stopped: the model request was cancelled.")
        except BaseException as exc:  # never let the worker die silently
            if not isinstance(exc, (SystemExit, KeyboardInterrupt)):
                self._finish("error", f"Internal error: {type(exc).__name__}: {exc}")
        finally:
            if self._tls.run is run:
                self._tls.run = None
            if self._run is run:
                self._streaming = False
                self._loop = None
            try:
                self.controller.release_all(cancel_operation=False)
            except Exception:
                pass
            if self.adapter is not None and self._injected_adapter is None:
                try:
                    asyncio.run(self.adapter.aclose())
                except Exception:
                    pass
            self._event("run_exit", run_id=run.id, state=self.state)

    def _finish(self, state: str, detail: str, speak: bool = True) -> None:
        if state in ("done", "error") or (state == "stopped" and self._stop_ev().is_set()):
            self._set_state(state, detail)
        else:
            self._set_state(state, detail)
        if detail:
            self._transcript("assistant" if state == "done" else "system", detail)
            self._event("finish", state=state, detail=detail)
            if speak:
                try:
                    self.cb.on_speak(detail)
                except Exception:
                    pass

    # ------------------------------------------------------------------ control checks
    def _raise_if_stop(self) -> None:
        if self._stop_ev().is_set():
            raise StopRequested(self._stop_reason or "stop requested")

    def _raise_if_control(self) -> None:
        self._raise_if_stop()
        if self._correction_event.is_set() and self._pending_user:
            raise CorrectionRequested()

    def _sleep(self, seconds: float) -> None:
        if self._stop_ev().wait(seconds):
            raise StopRequested(self._stop_reason or "stop requested")
        if self._correction_event.is_set() and self._pending_user:
            raise CorrectionRequested()

    def _pause_gate(self) -> bool:
        """Block while Paused. Returns True when the screen changed during the pause."""
        if not self._pause_flag.is_set():
            return False
        if self.state != "paused":
            self._set_state("paused", "Paused. Press Resume or say resume to continue.")
        auto = self._takeover_pause and not self._resume_by_user
        before_status = None
        if auto:
            try:
                before_status = self._fresh_status(0.25)
            except Exception:
                before_status = None
        try:
            sig = self._capture(tag="paused")
        except Exception:
            sig = None
        while self._pause_flag.is_set():
            self._raise_if_stop()
            if self._resume.wait(0.05):
                break
            if self._correction_event.is_set() and self._pending_user:
                # A correction resumes the session.
                self._pause_flag.clear()
                break
        self._resume.clear()
        self._pause_flag.clear()
        with self._lock:
            self._pause_gen += 1  # keep any auto-resume watcher from firing again
            auto = self._takeover_pause and not self._resume_by_user
        if self._stop_ev().is_set():
            raise StopRequested(self._stop_reason or "stop requested")
        self._set_state("running", "Resumed — re-checking the screen.")
        self._event("resumed", auto=bool(auto))
        changed = False
        if sig is not None:
            try:
                now = self._capture(tag="resumed")
                changed = frame_changed(sig.img, now.img)
            except Exception:
                changed = True
        if auto:
            after_status = None
            try:
                after_status = self._fresh_status(0.35)
            except Exception:
                after_status = None
            diff = diff_status(before_status, after_status)
            self._resume_note = (
                "AUTO-RESUMED after your takeover pause (2 s idle, nothing held). A fresh screenshot was taken. "
                f"Blender window during pause: {'changed' if changed else 'unchanged'}; helper: {diff}."
            )
            self._event("auto_resumed", changed=bool(changed), diff=diff)
        with self._lock:
            self._takeover_pause = False
            self._manual_pause = False
            self._resume_by_user = False
        return changed

    # ------------------------------------------------------------------ capture / helper
    def _window(self) -> BlenderWindow | None:
        return find_blender_window(self.hwnd)

    def _capture(self, tag: str = "frame") -> Frame:
        win = self._window()
        if win is None:
            raise RuntimeError("no visible Blender window")
        img, win, method = capture_blender_window(win.hwnd)
        self.hwnd = win.hwnd
        jpeg, image_size, _source = image_to_jpeg(img, self.config.image_max_edge, self.config.jpeg_quality)
        self._record_count += 1
        if self._record_dir is not None:
            try:
                self._record_dir.mkdir(parents=True, exist_ok=True)
                name = f"{self._record_count:03d}-{tag}.jpg"
                (self._record_dir / name).write_bytes(jpeg)
            except Exception:
                pass
        geo = FrameGeometry(image_size=image_size, client_origin=win.client_origin, client_size=win.client_size)
        frame = Frame(img=img, jpeg=jpeg, image_size=image_size, geo=geo, win=win, method=method)
        self._frame = frame
        return frame

    def _fresh_status(self, max_wait: float = 0.5, after_ts: float | None = None) -> dict | None:
        """Helper payload for the current Blender pid, waiting briefly for a
        write that reflects the latest action. With after_ts, only a payload
        written at/after that time is accepted (otherwise None = stale)."""
        win = self._window()
        if win is None:
            return None
        deadline = time.monotonic() + max_wait
        while True:
            self._raise_if_stop()
            s = read_status(pid=win.pid, max_age_s=1.5, path=self.scene_status_file) if self.scene_status_file else None
            if s is None:
                s = read_status(pid=win.pid, max_age_s=1.5)
            if s is None:
                return None
            ts = float(s.get("timestamp", 0))
            age = time.time() - ts
            fresh = age <= 0.45 and (after_ts is None or ts >= after_ts - 0.03)
            if fresh:
                return s
            if time.monotonic() >= deadline:
                return None if after_ts is not None else s
            time.sleep(0.04)

    def _fresh_for_turn(self, max_wait: float = 0.6) -> dict | None:
        """Helper payload only if written after the last input (with a short
        timeout); otherwise None = stale/unavailable."""
        after = self._last_input_at if self._last_input_at else None
        if after is None:
            st = self._fresh_status(max_wait)
        else:
            try:
                st = self._fresh_status(max_wait, after_ts=after)
            except TypeError:
                st = self._fresh_status(max_wait)
        if st is not None and after is not None:
            try:
                if float(st.get("timestamp", 0)) < after - 0.03:
                    st = None
            except Exception:
                st = None
        self._last_helper_stale = bool(st is None and after is not None)
        return st

    # ------------------------------------------------------------------ Blender launch
    def _wait_for_window(self, timeout: float) -> BlenderWindow | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self._raise_if_stop()
            win = self._window()
            if win is not None and not win.minimized and win.client_size[0] > 200:
                return win
            time.sleep(0.2)
        return None

    def _warn_window_version(self, win) -> str:
        if self._version_warned or win is None:
            return ""
        try:
            warning = blender_window_warning(win)
        except Exception:
            warning = ""
        if warning:
            self._version_warned = True
            self._transcript("system", warning)
            self._event("blender_version_warning", message=warning, pid=win.pid)
            return " " + warning
        return ""

    def _launch_or_focus(self) -> str:
        win = self._window()
        if win is not None:
            self._suppress_takeover(0.8)
            ok = focus_window(win.hwnd)
            self._event("focus", ok=ok, pid=win.pid)
            return f"Blender 2.79 is already running (pid {win.pid}); " + ("focused it." if ok else "could not bring it to the foreground.") + self._warn_window_version(win)
        exe = discover_blender()
        if not exe:
            return "LAUNCH FAILED: blender.exe not found. Set BLENDVOICE_BLENDER_EXE to the Blender 2.79 executable."
        import os

        extra = ["--python", str(HELPER_SCRIPT)] if self.config.helper_enabled and HELPER_SCRIPT.is_file() else []
        env = {k:v for k,v in os.environ.items() if not k.upper().endswith("API_KEY")}
        env["BLENDVOICE_STATUS_FILE"] = str(self.config.status_file)
        try:
            pid = launch_blender(exe, extra_args=extra, env=env)
        except Exception as exc:
            return f"LAUNCH FAILED: {exc}"
        self._event("launch", exe=exe, pid=pid, helper=bool(extra))
        win = self._wait_for_window(35.0)
        if win is None:
            return f"LAUNCH: started pid {pid} but no Blender window appeared within 35 s."
        self._suppress_takeover(0.8)
        focus_window(win.hwnd)
        # Let Blender finish starting before the first screenshot/keys: keys sent
        # in the first second can be swallowed by the splash screen. The helper
        # writes its status once Blender's event loop is running, which is the
        # readiness signal; without the helper, wait a fixed moment.
        ready = False
        if extra:
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline:
                self._raise_if_stop()
                if read_status(pid=win.pid, max_age_s=10.0) is not None:
                    ready = True
                    break
                time.sleep(0.15)
        if not ready:
            time.sleep(2.5)
        # Blender ignores injected keys for roughly the first second after its
        # window appears (startup/splash). Real-Blender probes showed the first
        # keys being swallowed without this settle time.
        time.sleep(2.0)
        self._suppress_takeover(1.8)  # the freshly focused window must not be paused by a stray hand movement
        focus_window(win.hwnd)
        time.sleep(0.5)
        self._suppress_takeover(1.2)
        return (
            f"Launched Blender 2.79 from {exe} (pid {win.pid}); window {win.client_size[0]}x{win.client_size[1]}. "
            "Startup finished; dismiss the splash screen with key escape if it is still visible."
        )

    # ------------------------------------------------------------------ model call
    async def _call_model(self, messages: list[dict], max_tokens: int) -> str:
        self._streaming = True
        self._stream_task = asyncio.current_task()
        parts: list[str] = []
        try:
            async for chunk in self.adapter.stream(messages, max_tokens):
                if self._stop_ev().is_set():
                    raise StopRequested(self._stop_reason or "stop requested")
                if self._correction_event.is_set() and self._pending_user:
                    raise CorrectionRequested()
                parts.append(chunk)
            return sanitize_model_text("".join(parts))
        except asyncio.CancelledError:
            if self._stop_ev().is_set():
                raise StopRequested(self._stop_reason or "stop requested") from None
            if self._correction_event.is_set() and self._pending_user:
                raise CorrectionRequested() from None
            raise
        finally:
            self._streaming = False
            self._stream_task = None

    def _estimate_request(self, messages: list[dict]) -> tuple[int, int]:
        chars = 0
        images = 0
        for m in messages:
            c = m.get("content")
            if isinstance(c, list):
                for p in c:
                    if p.get("type") == "text":
                        chars += len(p.get("text", ""))
                    elif p.get("type") == "image_url":
                        images += 1
            elif isinstance(c, str):
                chars += len(c)
        return chars, images

    def _build_messages(self, system: str) -> list[dict]:
        """system + trimmed history. Only the newest 3 screenshots are kept."""
        entries = self.history
        # Keep the first task entry plus the newest entries that fit the text budget.
        budget = int(getattr(self.config, "history_budget_chars", 6000) or 6000)
        kept_rev: list[int] = []
        used = 0
        for i in range(len(entries) - 1, 0, -1):
            size = len(entries[i].get("text", ""))
            if kept_rev and used + size > budget:
                break
            used += size
            kept_rev.append(i)
        idxs = [0] + sorted(kept_rev)
        # Screenshot budget: newest N images across the kept entries.
        img_budget = int(self.config.max_images_in_context)
        img_ids: set[int] = set()
        for i in reversed(idxs):
            if entries[i].get("jpeg") is not None and img_budget > 0:
                img_ids.add(i)
                img_budget -= 1
        messages: list[dict] = [{"role": "system", "content": system}]
        for i in idxs:
            e = entries[i]
            if e["role"] == "assistant":
                messages.append({"role": "assistant", "content": e["text"]})
            else:
                if i in img_ids:
                    content = user_content(e["text"], [e["jpeg"]])
                else:
                    content = e["text"]
                messages.append({"role": "user", "content": content})
        return messages

    # ------------------------------------------------------------------ session
    def _finish_from_exception(self, exc: BaseException) -> None:
        if isinstance(exc, StopRequested):
            reason = self._stop_reason or str(exc) or "Stopped"
            self._finish("stopped", f"Stopped: {reason}.", speak=False)
        elif isinstance(exc, RunStopped):
            self._finish(exc.state, exc.detail)
        else:
            self._finish("error", f"Stopped after an error: {type(exc).__name__}: {exc}")

    async def _build_scene(self, offline):
        from .scenes import build
        self.building_scene = True
        brief = self.task
        if self.last_scene_brief and re.match(r"^(?:add|change|remove|replace|more|less|put|make it|use)\b", brief, re.I):
            brief = self.last_scene_brief + "\nRevision: " + brief
        try:
            while True:
                try:
                    self._raise_if_control()
                    self.final_summary = await build(self, brief, offline)
                    self._finish("done", self.final_summary)
                    return
                except CorrectionRequested:
                    additions = self._drain_user()
                    brief += "\nRevision: " + " ".join(additions)
                    self._resume.clear()
                    self._set_state("running", "Replanning with your correction")
                except ValueError as exc:
                    self._finish("error", str(exc))
                    return
        finally:
            self.building_scene = False

    async def _run_session(self) -> None:
        self._loop = asyncio.get_running_loop()
        self.max_turns = self.config.max_turns
        self._stream_task = None
        inject = self._injected_adapter is not None
        if inject:
            self.adapter = self._injected_adapter
        else:
            self.adapter = create_adapter(self.config)
        try:
            offline = self.adapter is None or not getattr(self.adapter, "_key", "x")
            command = local_commands.parse(self.task)
            if not inject and self.config.scene_mode:
                from . import references, scene_brain
                from .scenes import wanted
                request = scene_brain.strip_intro(self.task)
                if references.selection(request) is not None:
                    await self._build_scene(offline)
                    return
                subject = references.query(request)
                if subject:
                    try:
                        self._raise_if_stop()
                        references.search(subject)
                    except (ValueError, OSError) as exc:
                        self._finish("error", str(exc))
                        return
                    self.search_subject = subject
                    self._finish("done", "Google Images opened. Say open the first image or choose another visible number.")
                    return
                from .scene_memory import edit_for
                revise = self.last_scene_brief and re.match(
                    r"^(?:add|change|remove|replace|more|less|put|make it|use)\b", self.task, re.I)
                if (self.config.resume_scene or (self.last_scene_path and edit_for(self.task))
                        or (self.config.reference and not (command and command.kind == "help"))
                        or (wanted(self.task) and (not command or command.kind in ("house","simple house")))
                        or (revise and not command)):
                    await self._build_scene(offline)
                    return
            if command and not inject and (offline or command.kind in {"help", "simple house"} or
                    (command.kind != "house" and self.config.helper_enabled and
                     (self._window() is None or self._fresh_status(0.2)))):
                try:
                    self.final_summary = local_commands.run_local(self, command)
                    self._raise_if_control()
                    self._finish("done", self.final_summary)
                except CorrectionRequested:
                    self._finish("stopped", "Local command interrupted. Check the selection and repeat your new request.")
                except ValueError as exc:
                    self._finish("error", str(exc))
                return
            if offline:
                self._finish("error", "Open-ended tasks need BLENDVOICE_API_KEY. " + local_commands.HELP)
                return
            self.history = [{"role": "user", "text": f"USER TASK: {self.task}\n{self._pinned_goal_text()}", "jpeg": None}]
            last_progress = 0
            seen_scenes = set()
            feedback: list[str] = []
            user_lines: list[str] = []
            while True:
                try:
                    self._raise_if_stop()
                    # ---- consume user corrections / answers queued while working
                    lines = self._drain_user()
                    if lines:
                        user_lines.extend("USER CORRECTION: " + ln for ln in lines)
                        feedback.append("The user sent a correction; any remaining planned actions were cancelled at a safe point.")
                        self._verify_summary = None
                    if self._verify_summary is None:
                        if self.max_turns and self.turn >= self.max_turns:
                            raise RunStopped("stopped", f"Reached your configured {self.max_turns}-turn limit.")
                        if self.turn - last_progress >= 10:
                            raise RunStopped("stopped", "No new scene changes verified in 10 steps. Stopped to avoid repeating actions.")
                    # ---- Blender must exist
                    win = self._window()
                    if win is None or win.minimized or win.client_size[0] < 200:
                        if win is not None and win.minimized:
                            focus_window(win.hwnd)
                        else:
                            self._set_state("running", "Launching Blender 2.79…")
                            msg = self._launch_or_focus()
                            self._event("auto_launch", msg=msg)
                            win = self._window()
                            if win is None or win.minimized:
                                raise RunStopped("error", f"Blender is not available: {msg}")
                    if not inject and self._warn_window_version(win):
                        raise RunStopped("stopped","Manual commands require Blender 2.79. Choose a saved scene edit for 4.5.")
                    # ---- pause before planning
                    if self._pause_flag.is_set():
                        changed = self._pause_gate()
                        self._raise_if_control()
                        note = self._resume_note
                        self._resume_note = ""
                        if note:
                            feedback.append(note)
                        elif changed:
                            feedback.append("Resumed after Pause: the Blender window changed while paused; a fresh screenshot follows.")
                    verifying = self._verify_summary is not None
                    if verifying:
                        claim = self._verify_summary or ""
                        self._verify_summary = None
                        self._last_reply_sig = ""  # the same done reply is expected here
                        self._reply_repeat = 0
                        self._reply_hist = []
                        frame = self._capture(tag="verification")
                        self._prev_frame = frame
                        self._prev_change_sig = ""
                        self._prev_change_desc = ""
                        status = self._fresh_for_turn(0.6)
                        if self._baseline_objects is None and status:
                            self._baseline_objects = snapshot_objects(status)
                            self._baseline_names = set(self._baseline_objects)
                            self._session_created = set()
                        if status is None and self._last_input_at:
                            self._observe_scene_status(None)
                        self._observe_scene_status(status)
                        helper_txt = summarize(
                            status,
                            note=(
                                "STALE: helper wrote nothing after the last input within the timeout; "
                                "treat helper facts as stale — use the fresh screenshot and verify."
                                if status is None and self._last_input_at else ""
                            ),
                        )
                        obs = observation_text(
                            task=self.task,
                            turn=self.turn + 1,
                            max_turns=self.max_turns,
                            helper_summary=helper_txt,
                            feedback=feedback,
                            user_lines=user_lines,
                            window_line=f"{frame.win.client_size[0]}x{frame.win.client_size[1]} client px",
                            history_note=(
                                f"VERIFICATION TURN. You emitted done with summary: {claim!r}. This screenshot was taken FRESH after that claim. "
                                "Check it against the task. If the requested result is truly visible, reply ONLY with "
                                '{"action":"done","summary":"<what you verified>"}. If anything is missing or wrong, reply with corrective actions.'
                            ),
                            session_context=self._session_record_text(),
                            pinned_goal=self._pinned_goal_text(),
                        )
                        feedback = []
                        user_lines = []
                    else:
                        issue = self._issue
                        self._issue = None
                        recovery_note = ""
                        if issue and self._recoveries < MAX_RECOVERIES:
                            # Self-repair turn: send the FRESH screenshot + what went
                            # wrong back to the model and let it diagnose and fix it.
                            self._recoveries += 1
                            tag = f"issue-{self._recoveries:02d}-turn-{self.turn + 1:03d}"
                            self._event("recovery_turn", n=self._recoveries, issue=str(issue)[:500])
                            recovery_note = (
                                f"ISSUE RECOVERY TURN {self._recoveries}: {issue} "
                                "A FRESH screenshot of the Blender window taken AFTER the problem is attached, together with the helper facts above. "
                                "Look carefully at the screenshot to diagnose what actually happened, then reply with a JSON Lines batch that fixes it. "
                                "Do NOT repeat the action that just failed - choose a different method (different coordinates, another menu or operator search, "
                                "escape to cancel, or undo the bad step). Only emit done when the result is visibly correct."
                            )
                        elif issue:
                            feedback.append("ISSUE (recovery limit reached, be careful): " + str(issue))
                            tag = f"turn-{self.turn + 1:03d}-before"
                        else:
                            tag = f"turn-{self.turn + 1:03d}-before"
                        frame = self._capture(tag=tag)
                        # ---- "no visible change" failure detection for the previous batch
                        if self._prev_frame is not None and self._prev_change_sig:
                            if not frame_changed(self._prev_frame.img, frame.img):
                                note = self._failure.record(
                                    "nochange:" + self._prev_change_sig,
                                    f"No visible change after {self._prev_change_desc}.",
                                )
                                feedback.append(note.message)
                                self._event("failure", key=note.key, level=note.level)
                                if note.level >= 3:
                                    raise RunStopped("stopped", note.message)
                                if note.level >= 2:
                                    self._issue = (
                                        f"No visible change after {self._prev_change_desc} (attempt {note.level} in a row)."
                                    )
                        self._prev_frame = frame
                        self._prev_change_sig = ""
                        self._prev_change_desc = ""
                        status = self._fresh_for_turn(0.6)
                        if self._baseline_objects is None and status:
                            self._baseline_objects = snapshot_objects(status)
                            self._baseline_names = set(self._baseline_objects)
                            self._session_created = set()
                        if status is None and self._last_input_at:
                            self._observe_scene_status(None)
                        self._observe_scene_status(status)
                        helper_txt = summarize(
                            status,
                            note=(
                                "STALE: helper wrote nothing after the last input within the timeout; "
                                "treat helper facts as stale — use the fresh screenshot and verify."
                                if status is None and self._last_input_at else ""
                            ),
                        )
                        obs = observation_text(
                            task=self.task,
                            turn=self.turn + 1,
                            max_turns=self.max_turns,
                            helper_summary=helper_txt,
                            feedback=feedback,
                            user_lines=user_lines,
                            window_line=f"{frame.win.client_size[0]}x{frame.win.client_size[1]} client px, image {frame.image_size[0]}x{frame.image_size[1]}, capture={frame.method}",
                            history_note=recovery_note,
                            session_context=self._session_record_text(),
                            pinned_goal=self._pinned_goal_text(),
                        )
                        feedback = []
                        user_lines = []
                    self.history.append({"role": "user", "text": obs, "jpeg": frame.jpeg})
                    skills = self._select_skills_for_turn()
                    system = build_system_prompt(skills, self.skills)
                    messages = self._build_messages(system)
                    chars, images = self._estimate_request(messages)
                    preflight = estimate_upper_bound(chars, images, self.config.max_output_tokens)
                    ok, why = self.budget.can_spend(preflight)
                    if not ok:
                        raise RunStopped("stopped", why)
                    self.turn += 1
                    suffix = f" of {self.max_turns}" if self.max_turns else ""
                    self._set_state("running", f"Checking Blender · step {self.turn}{suffix}")
                    try:
                        self.cb.on_turn(self.turn, self.max_turns)
                    except Exception:
                        pass
                    self._event("request", turn=self.turn, chars=chars, images=images, skills=[s.name for s in skills], verifying=verifying)
                    text = ""
                    attempts = 0
                    empty_retry = False
                    while True:
                        attempts += 1
                        try:
                            text = await self._call_model(
                                messages, self.config.max_output_tokens * (2 if empty_retry else 1)
                            )
                            if not text.strip() and not empty_retry:
                                # Empty content usually means the reply budget was eaten
                                # by hidden reasoning (finish_reason=length): retry once
                                # with double the budget instead of counting a format strike.
                                empty_retry = True
                                self._event("empty_reply_retry", turn=self.turn)
                                feedback.append(
                                    "Your previous reply was EMPTY (it spent the whole reply budget before writing JSON). "
                                    "Reply now with ONLY the JSON Lines batch, nothing else."
                                )
                                continue
                            break
                        except ModelError as exc:
                            self._event("model_error", message=str(exc), status=exc.status, attempt=attempts)
                            fb = (self.config.fallback_model or "").strip()
                            if (
                                exc.status in (402, 429)
                                and fb
                                and not self._fallback_used
                                and fb != getattr(self.adapter, "model", "")
                            ):
                                # Opt-in fallback (BLENDVOICE_FALLBACK_MODEL): e.g. the free
                                # allowance is used up -> continue on the paid model id.
                                old = getattr(self.adapter, "model", "")
                                self.adapter.model = fb
                                if "tokenharbor.ai" in str(getattr(self.adapter, "base_url", "") or ""):
                                    self.adapter.price = TOKENHARBOR_FREE if fb.endswith(":free") else TOKENHARBOR_FLASH
                                self._fallback_used = True
                                self._event("model_fallback", old=old, new=fb, status=exc.status)
                                self._transcript("system", f"Model {old} unavailable ({exc.status}) — switched to fallback model {fb}.")
                                attempts = max(0, attempts - 1)
                                continue
                            if exc.retryable and attempts < 2:
                                await asyncio.sleep(1.2)
                                self._raise_if_control()
                                continue
                            raise RunStopped("error", f"Model request failed: {exc}") from None
                    # ---- cost
                    cost = self.adapter.cost(estimated_input_chars=chars, estimated_output_chars=len(text))
                    self.last_cost = cost
                    self.total_usd += cost.usd
                    try:
                        self.budget.record(cost, purpose=f"turn-{self.turn}")
                    except Exception:
                        pass
                    self._emit_cost(cost)
                    self._event("reply", turn=self.turn, text=text, cost=cost.as_dict())
                    # ---- repeat-loop breaker. An identical reply usually means the
                    # model is stuck, but BLOCKING it deadlocks weak models: with the
                    # screenshot unchanged they deterministically emit the same batch
                    # again, so the same state must be re-planned by the same model
                    # (observed live: "Maximize Area"/"View Top" blocked 4x and the run
                    # stopped without ever trying it). Instead: EXECUTE the repeated
                    # batch, tell the model to change method if the screen did not
                    # improve, and stop only after 3 identical executions. Batches that
                    # truly do nothing are caught by the visible-change check below.
                    sig = " ".join((text or "").split())
                    if sig and sig == self._last_reply_sig:
                        self._reply_repeat += 1
                    else:
                        self._last_reply_sig = sig
                        self._reply_repeat = 0
                    # ---- cycle detector: A,B,A,B ... the same two batches alternating
                    self._reply_hist.append(sig)
                    if len(self._reply_hist) > 6:
                        self._reply_hist.pop(0)
                    if (
                        not verifying
                        and len(self._reply_hist) >= 4
                        and sig
                        and self._reply_hist[-1] == self._reply_hist[-3]
                        and self._reply_hist[-2] == self._reply_hist[-4]
                    ):
                        pair_key = "cycle:" + "|".join(sorted([self._reply_hist[-2][:56], sig[:56]]))
                        cnote = self._failure.record(
                            pair_key,
                            "You are repeating the same cycle of two batches and nothing is improving.",
                        )
                        self._event("failure", key=pair_key, level=cnote.level)
                        if cnote.level >= 3:
                            raise RunStopped("stopped", cnote.message)
                        feedback.append(cnote.message + " Do not send either of those two batches again; try a differently named menu/operator or a different coordinate.")
                        if cnote.level >= 2:
                            self._issue = (
                                cnote.message
                                + " Diagnose from the next fresh screenshot why these two batches make no progress and choose a COMPLETELY different approach."
                            )
                    # ---- repeat-loop breaker. An identical reply usually means the
                    # model is stuck. Non-creating batches are executed again (blocking
                    # them deadlocked weak models that deterministically re-emit the
                    # same batch with an unchanged screenshot) and stop after 3 repeats.
                    # CREATING batches ("Add Cube", Shift+D ...) are BLOCKED from the
                    # first repeat: running them again only stacks duplicate copies on
                    # the same spot (overlapping faces flicker in Rendered view).
                    if not verifying and self._reply_repeat >= 1:
                        additive = _is_additive_batch(text)
                        self._event("failure", key="repeat:" + sig[:60], level=self._reply_repeat)
                        if self._reply_repeat >= 3:
                            raise RunStopped(
                                "stopped",
                                "Your last 4 replies were IDENTICAL and produced no progress. The same attempt failed"
                                " 3 times; stopping and reporting.",
                            )
                        already_created = self._repeated_add_should_block(text, sig)
                        if additive and already_created:
                            feedback.append(
                                f"BLOCKED: your last {self._reply_repeat + 1} replies were IDENTICAL and that batch CREATES OBJECTS "
                                "(it already ran - its result is in the screenshot). Sending it again would stack a DUPLICATE copy "
                                "on the same spot, and overlapping faces flicker in Rendered view. Nothing was sent this time. "
                                "Do NOT send that batch again: reply with the NEXT step (build the next missing item, or add colour/materials), "
                                'or {"action":"done","summary":"..."} if everything the user asked for is already in the scene.'
                            )
                            if self._reply_repeat >= 2:
                                self._issue = (
                                    f"Your replies keep being IDENTICAL ({self._reply_repeat + 1} in a row); the repeated object-creating batch was blocked "
                                    "because it would create duplicate geometry."
                                )
                            continue
                        if additive:
                            feedback.append(
                                "Note: your reply repeated the creating batch, but the previous attempt was NOT sent or created no object, so it is allowed to run this time."
                            )
                        feedback.append(
                            f"Your last {self._reply_repeat + 1} replies were IDENTICAL, so the identical batch is"
                            " executed once more. If the next screenshot shows no result, CHANGE METHOD: different"
                            " coordinates, another menu/operator search, or undo the last step."
                        )
                        if self._reply_repeat >= 2:
                            self._issue = f"Your replies keep being IDENTICAL ({self._reply_repeat + 1} in a row)."
                    # ---- parse
                    parsed = parse_actions(text)
                    if not parsed.actions:
                        self._append_assistant(text or "(empty reply)")
                        err = " | ".join(parsed.errors[:3]) or "empty reply"
                        key = "format:" + err[:50]
                        note = self._failure.record(key, f"Your reply could not be used: {err}.")
                        msg = (
                            "FORMAT ERROR: reply ONLY with JSON Lines, one object per line, using the allowed actions. "
                            "Example: {\"action\": \"look\"}"
                        )
                        if note.level >= 2:
                            msg += " " + note.message
                        if note.level >= 3:
                            raise RunStopped("stopped", note.message)
                        if note.level >= 2:
                            self._issue = f"Your previous reply could not be used: {err}."
                        feedback.append(msg)
                        self._event("failure", key=note.key, level=note.level)
                        continue
                    self._append_assistant(text)
                    if parsed.errors:
                        feedback.append("Some actions were invalid and skipped: " + " | ".join(parsed.errors[:3]))
                    if parsed.warnings:
                        feedback.extend("Note: " + w for w in parsed.warnings[:2])
                    # ---- execute
                    self._batch_feedback = []
                    terminal: Action | None = None
                    try:
                        terminal = self._execute_batch(parsed.actions, frame, verifying)
                    except CorrectionRequested:
                        feedback.extend(self._batch_feedback)
                        feedback.append("Correction received mid-batch: remaining actions were not executed.")
                        self._prev_change_sig = ""
                        self._prev_frame = None
                        continue
                    except RunStopped:
                        raise
                    feedback.extend(self._batch_feedback)
                    self._last_batch_sent_sig = sig if self._batch_input_sent else ""
                    self._last_batch_created_sig = sig if (sig and self._batch_input_sent and self._batch_created_object) else ""
                    # ---- did the batch visibly change anything? Compare the frame
                    # captured BEFORE the batch with the fresh look frame AFTER it.
                    # Small hover highlights (<0.12% of pixels) are ignored.
                    helper_fresh_facts = (not self._last_helper_stale) and (self._batch_fact_changed or self._batch_fact_nothing)
                    use_pixels = self._batch_view_only or not helper_fresh_facts
                    nochange_now = False
                    pixel_changed = False
                    if (not use_pixels) and (not self._batch_fact_changed) and self._batch_fact_nothing:
                        # Helper facts (not pixels) verify that the edit changed nothing.
                        nochange_now = True
                    elif self._looked_after and self._batch_sig and self._frame is not None and use_pixels:
                        pixel_changed = frame_changed(frame.img, self._frame.img, fraction=0.0012)
                        if not pixel_changed:
                            nochange_now = True
                    if self._batch_fact_changed and not self._batch_view_only and self._batch_input_sent:
                        if self._scene_fp is not None and self._scene_fp not in seen_scenes:
                            seen_scenes.add(self._scene_fp)
                            last_progress = self.turn
                    elif self._last_helper_stale and pixel_changed and not self._batch_view_only:
                        last_progress = self.turn
                    if not nochange_now and (self._batch_fact_changed or pixel_changed):
                        self._failure.reset()  # verified progress resets the failure count
                    if nochange_now:
                        note = self._failure.record(
                            "nochange:" + self._batch_sig,
                            f"No visible change after {self._batch_desc}.",
                        )
                        feedback.append(note.message)
                        self._event("failure", key=note.key, level=note.level)
                        if note.level >= 3:
                            raise RunStopped("stopped", note.message)
                        if note.level >= 2:
                            self._issue = (
                                f"No visible change after {self._batch_desc} (attempt {note.level} in a row)."
                            )
                    self._prev_change_sig = ""
                    self._prev_change_desc = ""
                    self._prev_frame = self._frame if self._looked_after else frame
                    if terminal is not None and terminal.name == "done":
                        summary = str(terminal.args.get("summary", "Done."))
                        # Deterministic goal-vs-helper-facts check BEFORE accepting
                        # any done (first claim or verification claim).
                        goal_status = self._fresh_status(0.5)
                        if self._baseline_objects is None and goal_status:
                            self._baseline_objects = snapshot_objects(goal_status)
                        issues = verify_done_goal(self.task, summary, goal_status, self._baseline_objects)
                        if issues:
                            msg = (
                                "DONE REJECTED by helper facts: " + "; ".join(issues) +
                                ". Do NOT say done until this is fixed. Look at the fresh screenshot, fix the missing/wrong result, then look again before claiming done."
                            )
                            feedback.append(msg)
                            self._verify_summary = None
                            self._prev_frame = None
                            self._prev_change_sig = ""
                            self._prev_change_desc = ""
                            self._transcript("system", msg)
                            self._event("done_rejected", summary=summary, issues=issues)
                            continue
                        if verifying:
                            self.final_summary = summary
                            raise RunStopped("done", summary)

                        # First "done": require a fresh screenshot verification turn.
                        self._verify_summary = summary
                        self._done_once = True
                        self._recent_notes += " " + summary
                        self._transcript("assistant", f"Claimed done: {summary} — verifying with a fresh screenshot…")
                        self._event("verify", summary=summary)
                        continue
                    if self._stop_ev().is_set():
                        raise StopRequested(self._stop_reason or "stop requested")
                except CorrectionRequested:
                    # A correction arrived while thinking/streaming/pausing: re-plan from a fresh look.
                    feedback.append("The user sent a correction; re-planning from the current screen.")
                    self._verify_summary = None
                    self._prev_change_sig = ""
                    self._prev_change_desc = ""
                    self._prev_frame = None
                    self._reply_repeat = 0
                    self._last_reply_sig = ""
                    self._reply_hist = []
                    self._issue = None
                    self._event("correction_replan")
                    continue
        except (StopRequested, RunStopped) as exc:
            self._finish_from_exception(exc)
        except Exception as exc:
            self._finish("error", f"Stopped after an error: {type(exc).__name__}: {exc}")

    def _append_assistant(self, text: str) -> None:
        self.history.append({"role": "assistant", "text": text})
        # keep model prose for keyword-based skill selection
        self._recent_notes = (self._recent_notes + " " + text)[-3000:]

    def _emit_cost(self, cost: Cost) -> None:
        info = {
            "usd": cost.usd,
            "total_usd": self.total_usd,
            "spent_today": self.budget.spent_today,
            "cap": self.budget.cap_usd,
            "remaining": self.budget.remaining,
            "peak": cost.peak,
            "estimated": cost.estimated,
            "tokens": cost.total_tokens,
            "prompt": cost.prompt_tokens,
            "completion": cost.completion_tokens,
        }
        try:
            self.cb.on_cost(info)
        except Exception:
            pass

    def _drain_user(self) -> list[str]:
        with self._lock:
            lines = list(self._pending_user)
            self._pending_user.clear()
            self._correction_event.clear()
            return lines

    # ------------------------------------------------------------------ batch execution
    def _refocus_if_own_overlay(self) -> bool:
        """BlendVoice's Tk overlay runs in this same Python process. If the user
        clicked/typed in the overlay and it still holds the foreground, bring
        Blender back silently and continue; only refuse (FocusLost) when some
        OTHER app or the user has the foreground. NEVER refocus while the user
        is typing in our own box (their letters would land in Blender)."""
        if self._typing_hold:
            return False
        try:
            if self.hwnd and is_blender_foreground(self.hwnd):
                return False
            info = foreground_info()
            if info and int(info[1] or 0) == os.getpid():
                self._suppress_takeover(0.8)
                if focus_window(self.hwnd):
                    self._event("refocus", reason="own overlay had foreground")
                    time.sleep(0.1)
                    return True
        except Exception:
            pass
        return False

    def _ensure_input_focus(self, retries: int = 3, retry_delay: float = 0.15) -> None:
        """Bring Blender to the foreground before sending any input. Retries a
        few times; if Windows refuses, PAUSES, tells the user, and waits for
        Blender to become foreground again. Sends nothing while waiting and
        never calls the model or advances the turn."""
        if self._typing_hold:
            self._pause_flag.set()
            self._pause_gate()
            self._raise_if_control()
        if self.hwnd and is_blender_foreground(self.hwnd):
            return
        self._refocus_if_own_overlay()
        if self.hwnd and is_blender_foreground(self.hwnd):
            return
        for attempt in range(1, max(1, int(retries)) + 1):
            self._raise_if_control()
            self._suppress_takeover(0.6)
            ok = bool(self.hwnd and focus_window(self.hwnd))
            self._event("focus_try", attempt=attempt, ok=ok)
            if ok and is_blender_foreground(self.hwnd):
                self._suppress_takeover(1.0)
                return
            if attempt < retries:
                self._try_sleep(retry_delay)
        # Windows refused: pause and tell the user; do NOT let a FocusLost
        # error burn a model turn for an action that was never sent.
        info = foreground_info()
        fg_name = (info[2] if len(info) > 2 and info[2] else "") or "another app"
        msg = (
            "PAUSED: Blender is not the foreground window (foreground: %s) and Windows refused to focus it. "
            "Click the Blender window to continue. No input was sent; nothing was typed into another application." % fg_name
        )
        self._set_state("needs_focus", msg)
        self._transcript("assistant", msg)
        try:
            self.cb.on_speak(msg)
        except Exception:
            pass
        self._event("needs_focus", foreground=fg_name)
        while True:
            self._raise_if_control()
            if self.hwnd and is_blender_foreground(self.hwnd):
                break
            self._wake.wait(0.1)
            self._wake.clear()
            self._suppress_takeover(0.4)
            try:
                if self.hwnd and focus_window(self.hwnd) and is_blender_foreground(self.hwnd):
                    break
            except Exception:
                pass
        self._set_state("running", "Blender focused; continuing.")
        self._transcript("system", "Blender is in the foreground again; continuing.")
        self._event("needs_focus_resolved")
        self._suppress_takeover(1.2)

    @staticmethod
    def _new_session_record() -> dict:
        return {"requests": [], "objects": [], "last_target": "", "last_property": "", "last_before": None,
                "last_after": None, "last_change": {}, "last_skills": []}

    def _clear_session_record(self, reason: str = "") -> None:
        self._session_record = self._new_session_record()
        self._active_corrections = []
        self._event("session_record_cleared", reason=reason)

    def _add_active_correction(self, text: str) -> None:
        text = " ".join(str(text or "").split())
        if not text:
            return
        low = text.lower().strip(" .!?")
        simple = {"yes", "no", "y", "n", "ok", "okay", "sure", "continue", "go on", "cancel"}
        if low in simple:
            return
        existing = {c.lower() for c in self._active_corrections}
        if low not in existing:
            self._active_corrections.append(text[:300])

    def _pinned_goal_text(self) -> str:
        """CURRENT GOAL with task + ALL active corrections; sent every turn and
        never trimmed by history budgeting (3.5)."""
        txt = f"CURRENT GOAL (PINNED, never drop): task: {self.task}"
        if getattr(self, "_active_corrections", None):
            txt += "; active user corrections (must keep applying): " + " | ".join(self._active_corrections)
        return txt

    def _prepare_task_record(self, task: str) -> None:
        low = (task or "").lower()
        if any(w in low for w in ("new project", "new scene", "start over", "from scratch")):
            self._clear_session_record("new project")
        self._record_request(task)

    def _record_request(self, text: str) -> None:
        # called for tasks/corrections; active corrections handled separately
        text = " ".join(str(text or "").split())
        if not text:
            return
        rec = self._session_record
        if rec["requests"][-1:] == [text]:
            return
        rec["requests"].append(text[:240])
        rec["requests"] = rec["requests"][-8:]

    def _record_scene_change(self, before: dict | None, after: dict | None) -> None:
        if not isinstance(before, dict) or not isinstance(after, dict):
            return
        b_objs = snapshot_objects(before)
        a_objs = snapshot_objects(after)
        created = sorted(set(a_objs) - set(b_objs))
        deleted = sorted(set(b_objs) - set(a_objs))
        changes: list[dict] = []
        for name in sorted(set(a_objs) & set(b_objs)):
            b, a = b_objs[name], a_objs[name]
            bd, ad = b.get("dimensions") or [], a.get("dimensions") or []
            bl, al = b.get("location") or [], a.get("location") or []
            prop = ""
            bv, av = None, None
            try:
                if len(bd) >= 3 and len(ad) >= 3 and any(abs(float(x) - float(y)) > 1e-3 for x, y in zip(bd, ad)):
                    if abs(float(bd[0]) - float(ad[0])) <= 1e-3 and abs(float(bd[1]) - float(ad[1])) <= 1e-3 and abs(float(bd[2]) - float(ad[2])) > 1e-3:
                        prop = "thickness (dimensions.z)"
                        bv, av = round(float(bd[2]), 4), round(float(ad[2]), 4)
                    else:
                        prop = "dimensions"
                        bv, av = [round(float(v), 4) for v in bd], [round(float(v), 4) for v in ad]
                elif len(bl) >= 3 and len(al) >= 3 and any(abs(float(x) - float(y)) > 1e-3 for x, y in zip(bl, al)):
                    prop = "location"
                    bv, av = [round(float(v), 4) for v in bl], [round(float(v), 4) for v in al]
                elif (b.get("material_info") or []) != (a.get("material_info") or []):
                    prop = "colour/material"
                    bv = [m.get("diffuse_hex") for m in (b.get("material_info") or []) if isinstance(m, dict)]
                    av = [m.get("diffuse_hex") for m in (a.get("material_info") or []) if isinstance(m, dict)]
                elif (b.get("mesh") or {}) != (a.get("mesh") or {}):
                    prop = "geometry/mesh"
                    bv, av = b.get("mesh"), a.get("mesh")
            except Exception:
                continue
            if prop:
                changes.append({"target": name, "property": prop, "before": bv, "after": av})
        rec = self._session_record
        rec["objects"] = list(a_objs.keys())[:20]
        if changes:
            ch = changes[0]
            rec["last_target"] = ch["target"]
            rec["last_property"] = ch["property"]
            rec["last_before"] = ch["before"]
            rec["last_after"] = ch["after"]
            rec["last_change"] = ch
        elif created:
            rec["last_target"] = created[-1]
            rec["last_property"] = "created"
            rec["last_before"] = None
            rec["last_after"] = a_objs.get(created[-1], {}).get("dimensions")
            rec["last_change"] = {"target": created[-1], "property": "created", "before": None, "after": rec["last_after"]}
        elif deleted:
            rec["last_target"] = deleted[-1]
            rec["last_property"] = "deleted"
            rec["last_before"] = None
            rec["last_after"] = None
            rec["last_change"] = {"target": deleted[-1], "property": "deleted", "before": None, "after": None}
        if changes or created or deleted:
            self._event("session_record", record=self._session_record_text()[:300])

    def _session_record_text(self, include_skills: bool = True) -> str:
        rec = self._session_record
        parts: list[str] = []
        if rec.get("requests"):
            parts.append("recent requests: " + " | ".join(rec["requests"][-5:]))
        if rec.get("objects"):
            parts.append("objects: " + ", ".join(rec["objects"][:12]))
        if rec.get("last_target"):
            parts.append("last target: " + str(rec["last_target"]))
        if rec.get("last_property"):
            tail = ""
            if rec.get("last_before") is not None or rec.get("last_after") is not None:
                tail = f": {rec.get('last_before')} -> {rec.get('last_after')}"
            parts.append("last property changed: " + str(rec["last_property"]) + tail)
        if include_skills and rec.get("last_skills"):
            parts.append("last skills: " + ", ".join(rec["last_skills"]))
        if not parts:
            return ""
        txt = "SESSION RECORD (short-term memory across tasks in this file): " + "; ".join(parts) + "."
        if rec.get("last_property") == "thickness (dimensions.z)" and rec.get("last_target"):
            txt += (
                f' RELATIVE EDIT RULE: for "a bit less"/"a bit more"/"thicker"/"thinner" adjust ONLY the last property '
                f'({rec["last_property"]}) on {rec["last_target"]} (e.g. scale Z only), NOT the whole object.'
            )
        return txt

    def _select_skills_for_turn(self) -> list:
        context = (self._recent_notes + " " + self._session_record_text(include_skills=False)).strip()
        skills = select_skills(
            self.task,
            context,
            self.skills,
            max_skills=int(getattr(self.config, "max_skills", 2)),
            budget_chars=int(getattr(self.config, "skill_budget_chars", 15000)),
        )
        try:
            self._session_record["last_skills"] = [s.name for s in skills]
        except Exception:
            pass
        return skills

    def _gate_context(self, status: dict | None, axis_constraint: bool = False) -> GateContext:
        stale = False
        if status is None or status.get("source") != "blendvoice_helper":
            stale = True
        else:
            try:
                stale = (time.time() - float(status.get("timestamp", 0))) > 0.45
            except Exception:
                stale = True
        return GateContext(
            helper=status,
            blender_running=True,
            helper_stale=stale,
            session_created=frozenset(self._session_created),
            axis_constraint=bool(axis_constraint),
        )

    def _track_session_objects(self, status: dict | None) -> None:
        """Track objects that appeared after the session baseline: deletes of
        anything else need confirmation (2.1)."""
        if not isinstance(status, dict):
            return
        fp = str(status.get("filepath", "") or "").strip()
        if self._session_file is None:
            self._session_file = fp
        elif fp != self._session_file:
            old = self._session_file
            self._session_file = fp
            self._clear_session_record(f"another file opened ({old!r} -> {fp!r})")
            self._baseline_objects = None
            self._baseline_names = None
            self._session_created = set()
            self._scene_fp = None
            self._backups = {}
        names = [str(o.get("name")) for o in (status.get("scene_objects") or []) if isinstance(o, dict) and o.get("name")]
        if not names:
            return
        if self._baseline_names is None:
            self._baseline_names = set(names)
        scene = set(names)
        base = set(self._baseline_names or ())
        created = {n for n in scene if n not in base}
        self._session_created = created | {n for n in self._session_created if n in scene and n not in base}

    @staticmethod
    def _scene_fingerprint(status: dict | None) -> tuple | None:
        """Real scene content only: object set, type, dimensions, location,
        materials, mesh counts, filepath. View/selection/mode/active/cursor do
        NOT count as edits (so looking around never enables Ctrl+Z)."""
        if not isinstance(status, dict):
            return None
        objs = status.get("scene_objects")
        if not isinstance(objs, list):
            return None
        rows = []
        for o in objs:
            if not isinstance(o, dict):
                continue
            mats = tuple(
                (str(m.get("name", "")), str(m.get("diffuse_hex", "")))
                for m in (o.get("material_info") or [])
                if isinstance(m, dict)
            )
            dims = tuple(round(float(v), 3) for v in (o.get("dimensions") or []) if isinstance(v, (int, float)))
            loc = tuple(round(float(v), 3) for v in (o.get("location") or []) if isinstance(v, (int, float)))
            mesh = o.get("mesh") if isinstance(o.get("mesh"), dict) else {}
            rows.append(
                (
                    str(o.get("name", "")),
                    str(o.get("type", "")),
                    dims,
                    loc,
                    mats,
                    int(mesh.get("verts", 0) or 0),
                    int(mesh.get("polys", 0) or 0),
                )
            )
        return (str(status.get("filepath", "") or ""), tuple(sorted(rows)))

    def _observe_scene_status(self, status: dict | None, input_pending: bool = False) -> bool:
        fp = self._scene_fingerprint(status)
        if fp is None:
            return False
        if self._scene_fp is None:
            self._scene_fp = fp
            self._pending_agent_change = False
            return False
        if fp == self._scene_fp:
            if input_pending:
                self._pending_agent_change = False
            return False
        recent_agent = self._pending_agent_change and (time.time() - self._last_input_at) < 2.5
        if input_pending or recent_agent:
            self._agent_change_depth += 1
            self._user_took_over_since_edit = False
            self._event("scene_change", by="assistant", depth=self._agent_change_depth)
        else:
            self._agent_change_depth = 0
            self._user_took_over_since_edit = True
            self._event("scene_change", by="external_or_user")
            self._transcript("system", "Scene changed outside BlendVoice (user edit); undo is left to the user.")
        self._assistant_edit_count = self._agent_change_depth
        self._scene_fp = fp
        self._pending_agent_change = False
        return True

    def _fresh_after_input(self) -> dict | None:
        try:
            return self._fresh_status(0.95, after_ts=self._last_input_at)
        except TypeError:
            return self._fresh_status(0.35)

    def _refresh_session_created(self, input_pending: bool = True) -> dict | None:
        try:
            st = self._fresh_after_input()
        except StopRequested:
            raise
        except Exception:
            st = None
        if input_pending:
            self._last_helper_stale = st is None
            if st is None:
                try:
                    self._batch_feedback.append(
                        "HELPER FACTS: STALE/UNAVAILABLE — the helper did not write after the last input within ~0.9 s; do not trust old helper facts, look/verify."
                    )
                except Exception:
                    pass
                self._event("helper_stale", where="after_input")
        self._track_session_objects(st)
        if self._input_was_undo:
            self._input_was_undo = False
            fp = self._scene_fingerprint(st)
            if fp is not None:
                self._scene_fp = fp
            self._pending_agent_change = False
            return st
        if input_pending and st is not None:
            self._observe_scene_status(st, input_pending=True)
        elif st is not None:
            self._observe_scene_status(st, input_pending=False)
        return st

    def _repeated_add_should_block(self, text: str, sig: str) -> bool:
        """Block a repeated creating batch only if the previous identical batch
        was really sent AND actually created an object (3.3)."""
        return bool(
            _is_additive_batch(text)
            and sig
            and self._last_batch_sent_sig == sig
            and self._last_batch_created_sig == sig
        )

    @staticmethod
    def _is_undo_keys(keys: list[str]) -> bool:
        low = {str(k).lower() for k in (keys or [])}
        return "control" in low and "z" in low and not ({"shift", "option", "alt"} & low)

    def _undo_gate(self, action: Action) -> None:
        if self.note_undo_possible():
            return
        decision = Decision(
            "confirm",
            "Ctrl+Z: the latest real scene change was not made by BlendVoice (the user edited/took over, or it is unknown).",
            "Ctrl+Z may undo a change YOU made, not BlendVoice. Allow undo anyway?",
        )
        self._safety_confirm(decision, action)

    def _after_undo(self, before_fp: tuple | None, was_ours: bool) -> None:
        self._input_was_undo = True
        try:
            st = self._fresh_after_input()
        except StopRequested:
            raise
        except Exception:
            st = None
        fp = self._scene_fingerprint(st)
        if fp is not None:
            changed = before_fp is None or fp != before_fp
            self._scene_fp = fp
            if changed and was_ours:
                self._agent_change_depth = max(0, self._agent_change_depth - 1)
            else:
                self._agent_change_depth = 0
        else:
            self._agent_change_depth = 0
        self._assistant_edit_count = self._agent_change_depth
        self._event("undo_checked", changed=bool(fp is not None and before_fp is not None and fp != before_fp), depth=self._agent_change_depth)

    def _update_axis_pending(self, action: Action) -> None:
        if action.name == "key":
            k = str(action.args.get("key", "")).lower()
            if k in ("s", "g", "r"):
                self._axis_pending = True
            elif k in ("x", "y", "z", "escape", "return"):
                self._axis_pending = False
        elif action.name == "sequence":
            pass  # _run_input tracks the axis state inside the sequence
        elif action.name in ("click", "double_click", "right_click", "drag", "move", "scroll", "type", "hotkey", "wait_until_changed"):
            self._axis_pending = False

    def _ensure_backup_before_edit(self, action: Action, status: dict | None) -> None:
        """Before the first edit of a saved .blend, copy the file on disk to a
        timestamped backup and tell the user (unsaved changes are not in it).
        If the copy fails, ask before editing."""
        if not isinstance(status, dict):
            return
        path = str(status.get("filepath", "") or "").strip()
        if not path or path in self._backups:
            return
        src = Path(path)
        dest_dir = Path(self.config.backup_dir)
        try:
            if not src.exists():
                raise FileNotFoundError(f"file not found: {path}")
            dest_dir.mkdir(parents=True, exist_ok=True)
            ts = time.strftime("%Y%m%d-%H%M%S")
            dest = dest_dir / f"{src.stem}-{ts}{src.suffix or '.blend'}"
            n = 1
            while dest.exists():
                dest = dest_dir / f"{src.stem}-{ts}-{n}{src.suffix or '.blend'}"
                n += 1
            shutil.copy2(src, dest)
        except Exception as exc:
            decision = Decision(
                "confirm",
                f"Could not back up the saved .blend {path} before editing ({exc}).",
                f"Backup FAILED for {path} ({exc}). Edit without a backup?",
            )
            self._safety_confirm(decision, action)
            self._backups[path] = "user-allowed-without-backup"
            msg = f"Backup FAILED for {path} ({exc}); user allowed editing without a backup."
            self._transcript("system", msg)
            self._event("backup_failed", source=path, error=str(exc))
            return
        self._backups[path] = str(dest)
        msg = (
            f"Backup created before first edit: {dest}. "
            "Unsaved changes in Blender are NOT in that copy (it is the .blend file on disk)."
        )
        self._transcript("system", msg)
        try:
            get_logger().info("backup created source=%s backup=%s dirty=%s", path, dest, status.get("is_dirty"))
        except Exception:
            pass
        self._event("backup", source=path, backup=str(dest), dirty=status.get("is_dirty"))

    def _guard_repeat_confirmation(self, decision):
        question = decision.question or decision.reason
        if question in self._asked_confirmations:
            raise RunStopped("stopped", "The same protected action was requested twice. No further input sent.")
        self._asked_confirmations.add(question)

    def _safety_confirm(self, decision, action: Action) -> None:
        if decision.blocked:
            raise SafetyAbort(f"BLOCKED by the safety gate: {decision.reason} No input was sent.")
        if not decision.needs_confirmation:
            return
        self._guard_repeat_confirmation(decision)
        self._set_state("awaiting_confirm", decision.question or decision.reason)
        self._event("confirm_request", reason=decision.reason, question=decision.question)
        try:
            ok = bool(self.cb.confirm(decision.question or f"{decision.reason} Continue?"))
        finally:
            if not self._stop_ev().is_set() and self.state == "awaiting_confirm":
                self._set_state("running", "Resumed after confirmation.")
        self._event("confirm_result", ok=ok)
        if self._stop_ev().is_set():
            raise StopRequested(self._stop_reason or "stop requested")
        if self._correction_event.is_set() and self._pending_user:
            raise CorrectionRequested()
        if not ok:
            raise SafetyAbort(
                f"USER DENIED the confirmation ({decision.reason}). The action was NOT executed. Do not retry it; choose another approach or ask the user."
            )
        self._suppress_takeover(0.8)
        if not focus_window(self.hwnd):
            raise SafetyAbort("Could not bring Blender back to the foreground after confirmation; the action was NOT executed.")
        time.sleep(0.15)
        status2 = self._fresh_status(0.4)
        self._track_session_objects(status2)
        d2 = check_action(action, self._gate_context(status2))
        if d2.kind != "allow":
            raise SafetyAbort(f"After confirmation the situation changed ({d2.reason}); the action was NOT executed.")
        self._batch_feedback.append(f"User CONFIRMED: {decision.reason}")

    def _pre_input_safety(self, action: Action, axis_constraint: bool = False) -> None:
        """Safety check with fresh helper facts right before a sequence key."""
        status = self._fresh_for_turn(0.35)
        self._track_session_objects(status)
        decision = check_action(action, self._gate_context(status, axis_constraint=axis_constraint))
        if not decision.allowed:
            self._safety_confirm(decision, action)

    def _properties_click_feedback(self, x: float, y: float, before: dict | None, after: dict | None) -> str:
        """A click inside Properties that is repeated at the same spot without
        changing the helper's PROPERTIES TAB fact gets an explicit correction:
        which tab is open and which controls are missing."""
        if not before or not after:
            return ""
        rect = None
        for a in areas_normalized(before):
            if a.get("type") == "PROPERTIES":
                rect = a.get("rect")
                break
        if not rect:
            return ""
        try:
            inside = rect[0] <= float(x) <= rect[2] and rect[1] <= float(y) <= rect[3]
        except Exception:
            inside = False
        if not inside:
            self._last_props_click = None
            return ""
        tab_before = str(before.get("properties_context", "") or "")
        tab_after = str(after.get("properties_context", "") or "")
        prev = self._last_props_click
        self._last_props_click = (float(x), float(y), tab_after)
        changed = tab_after != tab_before
        repeated = bool(
            prev and abs(prev[0] - float(x)) <= 18 and abs(prev[1] - float(y)) <= 18 and prev[2] == tab_after and not changed
        )
        if not repeated:
            return ""
        act = after.get("active_object") or {}
        name = act.get("name", "?")
        if tab_after.upper() == "MATERIAL":
            mats = act.get("materials") or [m.get("name") for m in (act.get("material_info") or []) if m.get("name")]
            if not mats:
                return (
                    f"PROPERTIES FACT: you clicked the same Properties spot twice and the helper still shows "
                    f"PROPERTIES TAB: MATERIAL; active object {name} has NO material (materials=[]), so the "
                    "Diffuse/Hex controls are missing. Click New (or select the right object) instead of repeating that click."
                )
            return (
                f"PROPERTIES FACT: you clicked the same Properties spot twice with no change; PROPERTIES TAB: MATERIAL "
                f"is open and active object {name} has materials={mats}. Stop repeating the click and continue."
            )
        open_tab = tab_after or "unknown"
        return (
            f"PROPERTIES FACT: you clicked the same Properties spot twice and the helper still shows "
            f"PROPERTIES TAB: {open_tab} (not MATERIAL); the New/Diffuse/materials controls are missing. "
            "Do not repeat that click: scroll the narrow Properties tab row until the sphere Material icon is visible, "
            "or click the sphere icon where the screenshot shows it."
        )

    def _execute_batch(self, actions: list[Action], frame: Frame, verifying: bool = False) -> Action | None:
        self._completed_inputs = 0
        self._batch_feedback = []
        self._batch_had_change = False
        self._batch_fact_changed = False
        self._batch_fact_nothing = False
        self._batch_view_only = True
        self._batch_input_sent = False
        self._batch_created_object = False
        self._batch_sig = ""
        self._batch_desc = ""
        self._looked_after = False
        terminal: Action | None = None
        for idx, action in enumerate(actions):
            self._raise_if_stop()
            if self._correction_event.is_set() and self._pending_user:
                raise CorrectionRequested()
            if self._pause_flag.is_set():
                changed = self._pause_gate()
                self._raise_if_control()
                note = self._resume_note
                self._resume_note = ""
                if note:
                    self._batch_feedback.append(note)
                if changed:
                    if not note:
                        self._batch_feedback.append(
                            "Resumed after Pause: the Blender window changed while paused, so the remaining planned actions were discarded and a fresh screenshot follows."
                        )
                    self._prev_frame = None
                    break
            name = action.name
            try:
                self.cb.on_action(action.brief())
            except Exception:
                pass
            self._event("action", turn=self.turn, action=action.to_json())

            if name == "say":
                text = action.args["text"]
                self._last_say = text
                self._transcript("assistant", text)
                try:
                    self.cb.on_speak(text)
                except Exception:
                    pass
                self._batch_feedback.append(f'Said to user: "{text}"')
                continue

            if name == "ask":
                q = action.args["text"]
                self._transcript("assistant", q)
                try:
                    self.cb.on_speak(q)
                except Exception:
                    pass
                self.question = q
                answer = self._wait_for_answer(q)
                self.question = None
                self._batch_feedback.append(f'You asked: "{q}"')
                self._batch_feedback.append(f"USER ANSWER: {answer}")
                self._event("answer", question=q, answer=answer)
                break

            if name == "done":
                terminal = action
                break

            if name == "look":
                lf = self._capture(tag=f"turn-{self.turn:03d}-look-{idx + 1}")
                frame = lf
                self._frame = lf
                self._prev_frame = lf
                self._prev_change_sig = ""
                self._prev_change_desc = ""
                self._looked_after = True
                if action.args.get("note"):
                    self._recent_notes = (self._recent_notes + " " + str(action.args["note"]))[-3000:]
                self._batch_feedback.append("look: fresh screenshot taken; it is attached to your next turn.")
                if idx + 1 < len(actions):
                    self._batch_feedback.append("Batch stopped at look: actions listed after look were not executed.")
                break

            # ---- input / control actions
            if name in ("launch_blender", "focus"):
                msg = self._handle_control(name)
                self._batch_feedback.append(msg)
                if name == "launch_blender":
                    frame = self._capture(tag="after-launch")
                    self._looked_after = True
                continue

            # Geometry guard: pointer actions must match the screenshot the model saw.
            cur = self._window()
            if cur is None:
                self._batch_feedback.append("Blender window disappeared; remaining actions were discarded.")
                break
            if cur.client_origin != frame.geo.client_origin or cur.client_size != frame.geo.client_size:
                self._batch_feedback.append(
                    "The Blender window moved or resized since the screenshot; remaining actions were discarded. A fresh screenshot follows."
                )
                self._prev_frame = None
                break

            # ---- safety gate with fresh helper facts
            status = self._fresh_for_turn(0.4)
            self._track_session_objects(status)
            self._observe_scene_status(status)
            if not _is_view_only_action(action):
                self._batch_view_only = False
            axis_constraint = bool(
                name == "key" and str(action.args.get("key", "")).lower() in ("x", "y", "z") and self._axis_pending
            )
            ctx = self._gate_context(status, axis_constraint=axis_constraint)
            decision = check_action(action, ctx)
            if decision.blocked:
                note = self._failure.record("blocked:" + action.brief()[:70], f"BLOCKED by the safety gate: {decision.reason} No input was sent.")
                self._batch_feedback.append(note.message)
                self._event("failure", key=note.key, level=note.level, blocked=True)
                if note.level >= 3:
                    raise RunStopped("stopped", note.message)
                break
            if decision.needs_confirmation:
                self._guard_repeat_confirmation(decision)
                self._set_state("awaiting_confirm", decision.question or decision.reason)
                self._event("confirm_request", reason=decision.reason, question=decision.question)
                try:
                    ok = bool(self.cb.confirm(decision.question or f"{decision.reason} Continue?"))
                finally:
                    if not self._stop_ev().is_set() and self.state == "awaiting_confirm":
                        self._set_state("running", "Resumed after confirmation.")
                self._event("confirm_result", ok=ok)
                if self._stop_ev().is_set():
                    raise StopRequested(self._stop_reason or "stop requested")
                if self._correction_event.is_set() and self._pending_user:
                    self._batch_feedback.append("The confirmation was cancelled because a new user message arrived; remaining actions were discarded.")
                    raise CorrectionRequested()
                if not ok:
                    self._batch_feedback.append(
                        f"USER DENIED the confirmation ({decision.reason}). The action was NOT executed. Do not retry it; choose another approach or ask the user."
                    )
                    break
                # The dialog took focus: bring Blender back and re-check the state.
                self._suppress_takeover(0.8)
                if not focus_window(self.hwnd):
                    self._batch_feedback.append("Could not bring Blender back to the foreground after confirmation; the action was NOT executed.")
                    break
                time.sleep(0.15)
                status2 = self._fresh_status(0.4)
                self._track_session_objects(status2)
                d2 = check_action(action, self._gate_context(status2, axis_constraint=axis_constraint))
                if d2.kind != "allow":
                    self._batch_feedback.append(f"After confirmation the situation changed ({d2.reason}); the action was NOT executed.")
                    break
                self._batch_feedback.append(f"User CONFIRMED: {decision.reason}")

            if name not in ("move", "click", "double_click", "right_click", "drag", "scroll", "key", "hotkey", "type", "sequence", "wait_until_changed"):
                self._batch_feedback.append(f"Action {name} is not executable.")
                break

            # Back up a saved .blend on disk before its first edit (2.3).
            if name in ("click", "double_click", "right_click", "drag", "scroll", "key", "hotkey", "type", "sequence"):
                self._ensure_backup_before_edit(action, self._fresh_status(0.3))
            # Focus Blender (retry) before any input; if Windows refuses, pause
            # and tell the user without spending a model turn.
            self._ensure_input_focus()
            self._note_change_candidate(action)
            self._last_input_at = time.time()
            self._pending_agent_change = True
            try:
                msg = self._run_input(action, frame)
            except SafetyAbort as exc:
                self._batch_feedback.append(str(exc))
                self._event("safety_abort", message=str(exc))
                break
            except FocusLost as exc:
                note = self._failure.record(
                    "focus:" + action.brief()[:60],
                    f"NOT SENT: {exc}. Nothing was typed into another app. Use focus (or ask the user to click Blender) and look before retrying.",
                )
                self._batch_feedback.append(note.message)
                self._event("failure", key=note.key, level=note.level)
                if note.level >= 3:
                    raise RunStopped("stopped", note.message)
                break
            except (InputBlocked, ValueError) as exc:
                if "typing in BlendVoice" in str(exc):
                    self._batch_feedback.append("Input held: the user is typing in BlendVoice; nothing was sent to Blender.")
                    self._event("typing_input_held")
                    break
                note = self._failure.record("input:" + action.brief()[:60], f"Input failed for {action.brief()}: {exc}.")
                self._batch_feedback.append(note.message)
                self._event("failure", key=note.key, level=note.level)
                if note.level >= 3:
                    raise RunStopped("stopped", note.message)
                if note.level >= 2:
                    self._issue = f"Input failed for {action.brief()}: {exc}. Nothing was sent."
                break
            if not msg or not msg.startswith("Paused mid-sequence"):
                self._completed_inputs += 1
            self._batch_input_sent = True
            self._update_axis_pending(action)
            post_status = self._refresh_session_created(input_pending=True)
            view_only = _is_view_only_action(action)
            if status is not None and post_status is not None:
                fdiff = diff_status(status, post_status)
                self._batch_feedback.append(f"HELPER FACTS: {fdiff}")
                self._event("helper_facts", diff=fdiff)
                if fdiff not in ("NOTHING CHANGED", "no helper facts to compare"):
                    self._record_scene_change(status, post_status)
                before_names = {str(o.get("name")) for o in (status.get("scene_objects") or []) if isinstance(o, dict)}
                after_names = {str(o.get("name")) for o in (post_status.get("scene_objects") or []) if isinstance(o, dict)}
                if after_names - before_names:
                    self._batch_created_object = True
                    self._batch_fact_changed = True
                if not view_only:
                    if fdiff in ("NOTHING CHANGED", "no helper facts to compare"):
                        self._batch_fact_nothing = True
                    else:
                        self._batch_fact_changed = True
            elif not view_only and post_status is None:
                self._batch_feedback.append(
                    "HELPER FACTS: STALE — no helper write after this input; use the screenshot to check the result."
                )
            if self._current_action_changes and name not in ("move", "wait_until_changed"):
                # The last change is now the assistant's (undo becomes allowed
                # until the user takes over again).
                self._assistant_edit_count += 1
                self._user_took_over_since_edit = False
            if msg:
                self._batch_feedback.append(msg)
            self._event("action_result", turn=self.turn, action=action.name, result=msg[:200])
            if name in ("click", "double_click") and status:
                px, py = float(action.args.get("x", 0)), float(action.args.get("y", 0))
                in_props = False
                for a in areas_normalized(status):
                    if a.get("type") == "PROPERTIES":
                        r = a.get("rect") or (0, 0, 0, 0)
                        in_props = r[0] <= px <= r[2] and r[1] <= py <= r[3]
                        break
                if in_props:
                    after_props = self._fresh_status(0.35)
                    pfb = self._properties_click_feedback(px, py, status, after_props)
                    if pfb:
                        self._batch_feedback.append(pfb)
                        self._event("properties_fact", message=pfb)
            self._try_sleep(0.09)
        if actions and self._batch_had_change:
            self._batch_sig = batch_failure_key(actions)
            if not self._batch_desc:
                self._batch_desc = " ; ".join(a.brief() for a in actions)[:160]
        return terminal

    def _try_sleep(self, seconds: float) -> None:
        if self._stop_ev().wait(seconds):
            raise StopRequested(self._stop_reason or "stop requested")
        if self._correction_event.is_set() and self._pending_user:
            raise CorrectionRequested()

    def _note_change_candidate(self, action: Action) -> None:
        """Track whether a batch contains an action that should visibly change
        the Blender window (used to detect do-nothing attempts)."""
        name = action.name
        changes = False
        self._current_action_changes = False
        if name in ("click", "double_click", "right_click", "drag", "scroll", "type"):
            changes = True
        elif name == "key" and action.args.get("key") not in ("escape",):
            changes = True
        elif name == "hotkey":
            mains = [k for k in action.args.get("keys", []) if k not in ("control", "shift", "option", "rightcontrol", "rightshift", "rightoption")]
            if mains and mains != ["escape"]:
                changes = True
        elif name == "sequence":
            for sub in flatten_sequence(action):
                if sub.name == "hotkey" or (sub.name == "key" and sub.args.get("key") != "escape"):
                    changes = True
                    break
        elif name == "wait_until_changed":
            changes = False  # handled by its own timeout
        if changes:
            self._current_action_changes = True
            self._batch_had_change = True
            if not self._batch_sig:
                self._batch_sig = action.brief()[:80]
                self._batch_desc = action.brief()[:100]
            elif len(self._batch_desc) < 90:
                self._batch_desc += "; " + action.brief()[:40]

    def _handle_control(self, name: str) -> str:
        if name == "focus":
            win = self._window()
            if win is None:
                return "Focus failed: no Blender window. Use launch_blender."
            self._suppress_takeover(0.8)
            ok = focus_window(win.hwnd)
            if ok:
                self._suppress_takeover(1.2)
            self._event("focus", ok=ok)
            return "Blender is now the foreground window." if ok else "Focus failed: could not bring Blender to the foreground."
        return self._launch_or_focus()

    def _wait_for_answer(self, question: str) -> str:
        self._set_state("waiting_input", question)
        self._event("ask", question=question)
        last_poll = 0.0
        while True:
            self._raise_if_stop()
            now = time.monotonic()
            if now - last_poll >= 0.3:
                last_poll = now
                try:
                    st = self._fresh_status(0.02)
                except StopRequested:
                    raise
                except Exception:
                    st = None
                self._observe_scene_status(st, input_pending=False)
            with self._lock:
                if self._pending_user:
                    answer = self._pending_user.popleft()
                    self._correction_event.clear() if not self._pending_user else None
                    self._set_state("running", "Answer received.")
                    return answer
            self._wake.wait(0.05)
            self._wake.clear()

    # ------------------------------------------------------------------ input primitives
    def _screen(self, nx: float, ny: float, frame: Frame) -> tuple[float, float]:
        return norm_to_screen(nx, ny, frame.geo)

    def _run_input(self, action: Action, frame: Frame) -> str:
        c = self.controller
        c.hwnd = frame.win.hwnd
        name = action.name
        a = action.args
        if name == "move":
            x, y = self._screen(a["x"], a["y"], frame)
            c.move(x, y)
            return ""
        if name in ("click", "double_click", "right_click"):
            x, y = self._screen(a["x"], a["y"], frame)
            if name == "click":
                c.click(x, y, button=a.get("button", "left"), count=1, modifiers=a.get("modifiers"))
                return ""
            if name == "double_click":
                c.click(x, y, button="left", count=2, modifiers=a.get("modifiers"))
                return ""
            c.click(x, y, button="right", count=1, modifiers=a.get("modifiers"))
            return ""
        if name == "drag":
            x1, y1 = self._screen(a["x1"], a["y1"], frame)
            x2, y2 = self._screen(a["x2"], a["y2"], frame)
            c.drag(x1, y1, x2, y2, duration_ms=a.get("duration_ms", 450), button=a.get("button", "left"), modifiers=a.get("modifiers"))
            return ""
        if name == "scroll":
            x, y = self._screen(a["x"], a["y"], frame)
            c.scroll(x, y, dy=a.get("dy", 0), dx=a.get("dx", 0))
            return ""
        if name == "key":
            for n in range(int(a.get("repeat", 1))):
                self._raise_if_control()
                c.key(a["key"], hold_ms=a.get("hold_ms", 35))
                if n + 1 < int(a.get("repeat", 1)):
                    self._try_sleep(0.07)
            return ""
        if name == "hotkey":
            keys = a["keys"]
            undo = self._is_undo_keys(keys)
            before_fp = self._scene_fp
            was_ours = self.note_undo_possible()
            if undo:
                self._undo_gate(action)
            c.hotkey(keys, hold_ms=a.get("hold_ms", 40))
            if undo:
                self._after_undo(before_fp, was_ours)
            return ""
        if name == "type":
            c.type_text(a["text"])
            return ""
        if name == "sequence":
            axis_pending = bool(self._axis_pending)
            for i, sub in enumerate(flatten_sequence(action)):
                self._raise_if_control()
                if self._pause_flag.is_set():
                    if self._pause_gate():
                        return "Paused mid-sequence and the screen changed on resume: the rest of the sequence was NOT executed."
                if sub.name == "key":
                    k = str(sub.args.get("key", "")).lower()
                    is_axis = bool(axis_pending and k in ("x", "y", "z"))
                    self._pre_input_safety(sub, axis_constraint=is_axis)
                    if k in ("s", "g", "r"):
                        axis_pending = True
                    elif k in ("x", "y", "z", "escape", "return"):
                        axis_pending = False
                    c.key(sub.args["key"], hold_ms=sub.args.get("hold_ms", 30))
                    self._last_input_at = time.time()
                    self._pending_agent_change = True
                else:
                    axis_pending = False
                    self._pre_input_safety(sub)
                    kkeys = sub.args.get("keys", [])
                    undo = sub.name == "hotkey" and self._is_undo_keys(kkeys)
                    before_fp = self._scene_fp
                    was_ours = self.note_undo_possible()
                    if undo:
                        self._undo_gate(sub)
                    c.hotkey(kkeys, hold_ms=sub.args.get("hold_ms", 35))
                    if undo:
                        self._after_undo(before_fp, was_ours)
                    self._last_input_at = time.time()
                    self._pending_agent_change = True
                if i + 1 < len(a["keys"]):
                    self._try_sleep(0.035)
            self._axis_pending = bool(axis_pending)
            return f"sequence of {len(a['keys'])} keys sent."
        if name == "wait_until_changed":
            return self._wait_until_changed(frame, int(a.get("timeout_ms", 5000)), int(a.get("settle_ms", 220)))
        raise ValueError(f"unsupported action {name}")

    def _wait_until_changed(self, frame: Frame, timeout_ms: int, settle_ms: int) -> str:
        baseline = frame.img
        started = time.monotonic()
        deadline = started + timeout_ms / 1000.0
        changed_at: float | None = None
        while time.monotonic() < deadline:
            self._raise_if_control()
            time.sleep(0.09)
            try:
                cur = self._capture(tag="wait")
            except Exception as exc:
                return f"wait_until_changed: capture failed ({exc})."
            if changed_at is None:
                if frame_changed(baseline, cur.img):
                    changed_at = time.monotonic()
                    baseline = cur.img
            else:
                if frame_changed(baseline, cur.img):
                    changed_at = time.monotonic()
                baseline = cur.img
                if (time.monotonic() - changed_at) * 1000 >= settle_ms:
                    return f"wait_until_changed: the window changed after {int((changed_at - started) * 1000)} ms and settled."
        if changed_at is not None:
            return "wait_until_changed: the window changed but did not settle before the timeout; look before acting."
        # A passive poll is not a failed attempt: report it and let the planner
        # look and decide (the turn limit still bounds a planner that only waits).
        self._event("wait_timeout", timeout_ms=timeout_ms)
        return (
            f"wait_until_changed: NO visible change within {timeout_ms} ms. The window may "
            "already be in the state you expected (a click on an already-active tab changes nothing) "
            "or the last action had no effect. Do not repeat the same wait: look and check the screenshot."
        )
