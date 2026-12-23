"""Listen-only user input monitor around Freefall's UserInputMonitor.

- Real (untagged) keyboard/mouse activity while Blender is foreground means the
  user took over -> the agent pauses immediately.
- Esc twice within one second -> KillSwitch -> stop.
- Our own injected input carries Freefall's OUR_TAG and is ignored.

The monitor never blocks or modifies events.
"""

from __future__ import annotations

import sys
import threading
import time
from typing import Callable

from freefall.act.interrupt import UserInputMonitor
from freefall.safety.killswitch import KillSwitch

from .logs import get_logger
from .windows import foreground_info

VK_F8 = 0x77


def any_input_held() -> bool:
    """True when any physical mouse button or keyboard key is currently down
    (GetAsyncKeyState). Used to wait for "2 s idle with nothing held" before
    auto-resuming after a takeover pause; tests monkeypatch this."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        u = ctypes.windll.user32
        for vk in list(range(0x01, 0x07)) + list(range(0x08, 0xFE)):
            if u.GetAsyncKeyState(vk) & 0x8000:
                return True
    except Exception:
        return False
    return False


def _cursor_pos() -> tuple[int, int]:
    """Current physical pointer position (used to ignore hand jitter on the mouse)."""
    try:
        import ctypes
        from ctypes import wintypes

        pt = wintypes.POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return int(pt.x), int(pt.y)
    except Exception:
        pass
    return (0, 0)


class InputWatch:
    def __init__(
        self,
        on_takeover: Callable[[str], None],
        on_kill: Callable[[], None],
        is_active: Callable[[], bool],
        ptt_vk: int | list[int] | set[int] | None = None,
        ptt_vks: list[int] | set[int] | None = None,
    ):
        self.on_takeover = on_takeover
        self.on_kill = on_kill
        self.is_active = is_active
        if ptt_vks is None:
            if ptt_vk is None:
                ptt_vks = {VK_F8}
            elif isinstance(ptt_vk, int):
                ptt_vks = {ptt_vk}
            else:
                ptt_vks = set(ptt_vk)
        self.ptt_vks = {int(v) for v in ptt_vks}
        self.ptt_vk = min(self.ptt_vks) if self.ptt_vks else VK_F8
        self.killswitch = KillSwitch(1.0)
        self.monitor = UserInputMonitor(self.killswitch, on_user_input=self._on_input, on_kill=self._on_kill)
        self._suppress_until = 0.0
        self._ptt_until = 0.0
        self._move_streak = 0
        self._last_move_at = 0.0
        self._move_origin: tuple[int, int] | None = None
        self._lock = threading.Lock()
        self.started = False
        self.takeovers = 0
        self.last_takeover_info: dict = {}

    _MOD_FAMILY = {0xA0: 0x10, 0xA1: 0x10, 0xA2: 0x11, 0xA3: 0x11, 0xA4: 0x12, 0xA5: 0x12}

    def _is_ptt_key(self, keycode: int | None) -> bool:
        """True for the PTT key or its left/right-specific variant.

        Low-level hooks report VK_LMENU (0xA4) for the Alt key while the config
        says 'Alt' -> VK_MENU (0x12); without this mapping Alt+Space looked like
        a user key press and paused the agent."""
        if keycode is None:
            return False
        if keycode in self.ptt_vks:
            return True
        generic = self._MOD_FAMILY.get(keycode)
        return generic is not None and generic in self.ptt_vks

    # Called by the agent around its own focus_window calls (the Alt-tap used
    # to raise Blender is injected without our tag and must not count).
    def suppress(self, seconds: float = 0.5) -> None:
        with self._lock:
            self._suppress_until = max(self._suppress_until, time.monotonic() + seconds)

    def ptt_grace(self, seconds: float = 0.7) -> None:
        with self._lock:
            self._ptt_until = max(self._ptt_until, time.monotonic() + seconds)

    def _on_kill(self) -> None:
        try:
            self.on_kill()
        except Exception:
            pass

    def _on_input(self, kind: str, keycode: int | None, at: float) -> None:
        now = time.monotonic()
        moved = 0
        with self._lock:
            if now < self._suppress_until:
                return
            if kind == "key_down" and self._is_ptt_key(keycode):
                # The push-to-talk key/combo itself (Alt left/right, Space, ...) is
                # BlendVoice's, not a takeover.
                self._ptt_until = max(self._ptt_until, now + 0.8)
                return
            if now < self._ptt_until:
                return
            if kind == "mouse_move":
                # Ignore hand jitter / touchpad wobble: it takes 3+ move events in
                # quick succession AND at least 40 px of pointer travel from where
                # the streak started before it counts as the user moving the mouse.
                # (Observed live: nudging the mouse after the window gained focus
                # moved it ~25-35 px and paused the run; a deliberate move is
                # normally well over 100 px.)
                if now - self._last_move_at > 0.3 or self._move_origin is None:
                    self._move_streak = 0
                    self._move_origin = _cursor_pos()
                self._last_move_at = now
                self._move_streak += 1
                cx, cy = _cursor_pos()
                ox, oy = self._move_origin
                moved = max(abs(cx - ox), abs(cy - oy))
                if self._move_streak < 3 or moved < 40:
                    # Tiny hand jitter/touchpad wobble: ignored (still logged at debug).
                    return
            else:
                self._move_streak = 0
                self._move_origin = None
        if not self.is_active():
            with self._lock:
                self._move_streak = 0
                self._move_origin = None
            return
        _h, _p, name, _c = foreground_info()
        if "blender" not in (name or ""):
            # Typing in BlendVoice's own bar or another app is not a takeover of Blender.
            return
        with self._lock:
            self._move_streak = 0
            self._move_origin = None
        self.takeovers += 1
        meta = dict(getattr(self.monitor, "last_event_meta", {}) or {})
        device = meta.get("device") or ("mouse" if kind.startswith("mouse") or kind == "scroll" else "keyboard")
        injected = bool(meta.get("injected", False))
        info = {
            "device": device,
            "event": kind,
            "keycode": keycode,
            "distance": int(moved) if kind == "mouse_move" else 0,
            "injected": injected,
            "injected_by": "other-software" if injected else "real-or-untagged",
        }
        self.last_takeover_info = info
        try:
            get_logger().info("takeover_trigger %s", info)
        except Exception:
            pass
        try:
            self.on_takeover(kind)
        except Exception:
            pass

    def start(self) -> None:
        try:
            self.monitor.start()
            self.started = self.monitor.error is None
        except Exception:
            self.started = False

    def stop(self) -> None:
        try:
            self.monitor.stop()
        except Exception:
            pass

    @property
    def error(self) -> str | None:
        return self.monitor.error


class PttGuard:
    """Low-level keyboard hook that swallows the MAIN key of the push-to-talk
    combo while its modifiers are held (default Alt+Space), so Windows does not
    open the focused window's system menu and other apps never see the combo.

    It also tracks the combo state itself (``pressed``), so push-to-talk works
    even though the key events are swallowed. Every other key passes through
    untouched, and the hook is removed when the UI closes.
    """

    _MODS = {0x10, 0x11, 0x12, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}  # shift/ctrl/alt (+left/right)
    _KEYDOWN = {0x100, 0x104}  # WM_KEYDOWN, WM_SYSKEYDOWN
    _KEYUP = {0x101, 0x105}  # WM_KEYUP, WM_SYSKEYUP

    def __init__(self, combo_vks: list[int]):
        self.mod_vks = sorted(v for v in combo_vks if v in self._MODS)
        self.main_vks = {v for v in combo_vks if v not in self._MODS}
        self.enabled = bool(self.mod_vks and self.main_vks)
        self.pressed = False
        self.swallowed = 0
        self.error: str | None = None
        self._hook = None
        self._proc = None
        self._tid: int | None = None
        self._thread: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self._hook is not None

    def handle_key_event(self, vk: int, is_down: bool, is_up: bool, mods_down: bool,
                         injected: bool = False, tagged: bool = False) -> bool:
        """Return True when this talk key event must be swallowed. Injected or
        OUR_TAG events are ignored (never treated as the user's PTT)."""
        if injected or tagged:
            return False
        if vk in self.main_vks:
            if is_down:
                if mods_down or self.pressed:
                    self.pressed = True
                    self.swallowed += 1
                    return True
            elif is_up:
                if self.pressed:
                    self.pressed = False
                    self.swallowed += 1
                    return True
        return False

    def start(self) -> bool:
        if not self.enabled or sys.platform != "win32":
            return False
        self._thread = threading.Thread(target=self._run, name="blendvoice-ptt-guard", daemon=True)
        self._thread.start()
        # give the hook a moment to install before the first PTT press is read
        for _ in range(20):
            if self._hook is not None:
                return True
            time.sleep(0.01)
        return False

    def stop(self) -> None:
        self.pressed = False
        try:
            if self._tid:
                import ctypes

                ctypes.windll.user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT
        except Exception:
            pass

    def _run(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        class KBDLLHOOKSTRUCT(ctypes.Structure):
            _fields_ = [
                ("vkCode", wintypes.DWORD),
                ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_void_p),
            ]

        HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.SetWindowsHookExW.restype = ctypes.c_void_p
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, ctypes.c_void_p, wintypes.DWORD]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        guard = self

        def proc(nCode, wParam, lParam):
            if nCode == 0:
                try:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    injected = bool(int(kb.flags) & 0x10)  # LLKHF_INJECTED
                    tagged = False
                    try:
                        from freefall._win32 import OUR_TAG

                        tagged = int(kb.dwExtraInfo or 0) == int(OUR_TAG)
                    except Exception:
                        pass
                    if kb.vkCode in guard.main_vks and wParam in (guard._KEYDOWN | guard._KEYUP):
                        mods_down = all(bool(user32.GetAsyncKeyState(m) & 0x8000) for m in guard.mod_vks)
                        if guard.handle_key_event(
                            int(kb.vkCode), wParam in guard._KEYDOWN, wParam in guard._KEYUP,
                            mods_down, injected=injected, tagged=tagged,
                        ):
                            return 1
                except Exception:
                    pass
            return user32.CallNextHookEx(None, nCode, wParam, lParam)

        self._proc = HOOKPROC(proc)  # keep a reference so ctypes does not GC it
        self._tid = int(kernel32.GetCurrentThreadId())
        h = user32.SetWindowsHookExW(13, self._proc, None, 0)  # WH_KEYBOARD_LL
        if not h:
            self.error = f"SetWindowsHookEx failed ({ctypes.GetLastError()})"
            return
        self._hook = h
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            user32.UnhookWindowsHookEx(h)
        except Exception:
            pass
        self._hook = None
