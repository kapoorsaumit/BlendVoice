"""Visible input injection with a foreground lock before EVERY input.

Reuses Freefall's SendInput backend (``freefall.act.windows.WindowsBackend``)
so injected events carry Freefall's OUR_TAG and the read-only input monitor
can tell agent input from the user's own mouse and keyboard.
"""

from __future__ import annotations

import sys
import threading
import time

from .windows import (
    find_blender_window,
    is_blender_foreground,
    window_at_point,
    window_point_is_blender,
)

if sys.platform == "win32":
    from freefall.act.events import OSEvent
    from freefall.act.windows import VK_NAMES, WindowsBackend

    # Blender 2.79's operator search has NO standard-view commands ("View Front",
    # "View Top", ... return an EMPTY list - measured live), while the Numpad
    # keys switch views directly: Numpad1=Front, Numpad3=Right, Numpad7=Top,
    # Numpad5=perspective/ortho, Numpad . = frame selected, Numpad0=camera view.
    # Register the numpad VKs additively in Freefall's Windows key table so they
    # go through the same SendInput + OUR_TAG + foreground-lock path as every
    # other key.
    for _i in range(10):
        VK_NAMES.setdefault(f"numpad{_i}", 0x60 + _i)
    VK_NAMES.setdefault("numpadperiod", 0x6E)
    VK_NAMES.setdefault("numpadmultiply", 0x6A)
    VK_NAMES.setdefault("numpadadd", 0x6B)
    VK_NAMES.setdefault("numpadsubtract", 0x6D)


class InputBlocked(RuntimeError):
    """Input was not sent (stop requested, focus lost, or no window)."""


class StopRequested(InputBlocked):
    pass


class FocusLost(InputBlocked):
    """Blender is not the foreground window; nothing was typed elsewhere."""

    def __init__(self, message: str, foreground: str = ""):
        super().__init__(message)
        self.foreground = foreground


ALIASES = {
    "enter": "return",
    "esc": "escape",
    "ctrl": "control",
    "alt": "option",
    "win": "cmd",
    "super": "cmd",
    "backspace": "delete",
    "del": "forwarddelete",
    "pgup": "pageup",
    "pgdn": "pagedown",
    "ins": "help",
    "spacebar": "space",
    "numpad.": "numpadperiod",
    "numpad_dot": "numpadperiod",
    "numpad_del": "numpadperiod",
    "numpad_enter": "return",
    "kp1": "numpad1",
    "kp3": "numpad3",
    "kp5": "numpad5",
    "kp7": "numpad7",
    "kp0": "numpad0",
    "kp.": "numpadperiod",
}
MODIFIER_KEYS = {"control", "shift", "option", "cmd", "rightcontrol", "rightshift", "rightoption", "rightcmd"}
# Keys accepted by Freefall's Windows backend. Normalized before lookup.
VALID_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789=+-[]';\\,/ .`") - {" "}
VALID_KEYS |= {
    "return", "tab", "space", "delete", "escape", "forwarddelete", "home", "end", "pageup", "pagedown",
    "left", "up", "right", "down", "help", "capslock", *(f"f{i}" for i in range(1, 13)),
    "cmd", "shift", "option", "control", "rightcmd", "rightshift", "rightoption", "rightcontrol",
    *(f"numpad{i}" for i in range(10)), "numpadperiod", "numpadmultiply", "numpadadd", "numpadsubtract",
}


def normalize_key(name: str) -> str:
    raw = str(name).strip().lower()
    key = ALIASES.get(raw, raw)
    if key not in VALID_KEYS:
        raise ValueError(f"unsupported key name: {name!r}")
    return key


def key_combo(parts: list[str]) -> tuple[list[str], list[str]]:
    """Split a hotkey into (modifiers in press order, main keys)."""
    keys = [normalize_key(k) for k in parts]
    mods = [k for k in keys if k in MODIFIER_KEYS]
    mains = [k for k in keys if k not in MODIFIER_KEYS]
    # Preserve order while dropping duplicates.
    mods = list(dict.fromkeys(mods))
    if not mains and not mods:
        raise ValueError("empty hotkey")
    return mods, mains


class InputController:
    """Mouse/keyboard primitives. Every public method checks the foreground
    lock before posting each OS event and checks the abort flag between events."""

    def __init__(self, abort_event: threading.Event | None = None, backend=None, window_at_fn=None, modifier_probe=None):
        self.abort_event = abort_event or threading.Event()
        self.modifier_probe = modifier_probe  # tests inject; production reads GetAsyncKeyState
        self.backend = backend if backend is not None else WindowsBackend()
        # Production uses the real WindowFromPoint check; tests inject a fake.
        if window_at_fn is None and sys.platform == "win32" and backend is None:
            window_at_fn = window_at_point
        self._window_at = window_at_fn
        self._lock = threading.RLock()
        self.held_keys: list[str] = []
        self.held_button: str | None = None
        self.hwnd: int | None = None
        self.last_foreground: str = ""
        self.seq = 0
        self.user_hold: threading.Event | None = None  # set while the user types in BlendVoice

    # ------------------------------------------------------------ gate helpers
    def _window(self):
        info = find_blender_window(self.hwnd)
        if info is None:
            raise InputBlocked("no visible Blender window")
        self.hwnd = info.hwnd
        return info

    _MOD_GROUPS = {
        "option": ("option", "rightoption", "alt"),
        "control": ("control", "rightcontrol"),
        "shift": ("shift", "rightshift"),
        "cmd": ("cmd", "rightcmd"),
    }
    _MOD_VKS = {
        "option": (0x12, 0xA4, 0xA5),
        "control": (0x11, 0xA2, 0xA3),
        "shift": (0x10, 0xA0, 0xA1),
        "cmd": (0x5B, 0x5C),
    }

    def _physical_modifiers(self) -> list[str]:
        if self.modifier_probe is not None:
            try:
                return list(self.modifier_probe() or [])
            except Exception:
                return []
        if sys.platform != "win32":
            return []
        try:
            import ctypes

            u = ctypes.windll.user32
            down = []
            for name, vks in self._MOD_VKS.items():
                if any(u.GetAsyncKeyState(vk) & 0x8000 for vk in vks):
                    down.append(name)
            return down
        except Exception:
            return []

    def _we_hold_mod(self, mod: str) -> bool:
        group = set(self._MOD_GROUPS.get(mod, (mod,)))
        return any(k in group for k in self.held_keys)

    def _check_physical_modifiers(self) -> None:
        for mod in self._physical_modifiers():
            if not self._we_hold_mod(mod):
                raise InputBlocked(f"physical modifier {mod} is held down; injected key refused")

    def _check(self) -> None:
        if self.user_hold is not None and self.user_hold.is_set():
            raise InputBlocked("input held: user is typing in BlendVoice")
        if self.abort_event.is_set():
            raise StopRequested("stop requested")
        info = self._window()
        if not is_blender_foreground(info.hwnd):
            from .windows import foreground_info

            _h, _p, fg_name, _c = foreground_info()
            self.last_foreground = fg_name or "another app"
            raise FocusLost(f"Blender is not the foreground window (foreground: {self.last_foreground})", self.last_foreground)

    def _check_point(self, x, y) -> None:
        """Before each pointer event, the top-most (non-click-through) window at
        that screen point must belong to Blender; otherwise a click/move would
        land on another app or on BlendVoice's own overlay."""
        if self._window_at is None:
            return
        info = self._window()
        try:
            point = self._window_at(x, y)
        except Exception:
            point = None
        if not window_point_is_blender(point, getattr(info, "pid", 0), getattr(info, "hwnd", self.hwnd or 0)):
            name = point[2] if point and len(point) > 2 and point[2] else "another window"
            raise FocusLost(
                f"the window at ({int(round(float(x)))},{int(round(float(y)))}) is {name}, not Blender; pointer input not sent",
                name,
            )

    def _post(self, event) -> None:
        self._check()
        kind = str(getattr(event, "kind", ""))
        if kind == "key_down":
            self._check_physical_modifiers()
        if kind.startswith("mouse"):
            ex = getattr(event, "x", None)
            ey = getattr(event, "y", None)
            if ex is not None and ey is not None:
                self._check_point(ex, ey)
        self.backend.post(event)
        self.seq += 1

    def _sleep(self, seconds: float) -> None:
        if seconds <= 0:
            self._check()
            return
        if self.abort_event.wait(seconds):
            raise StopRequested("stop requested")
        self._check()

    # ------------------------------------------------------------ key state
    def key_down(self, key: str) -> None:
        k = normalize_key(key)
        with self._lock:
            if k in self.held_keys:
                return
            posted = False
            try:
                self._post(OSEvent("key_down", key=k))
                posted = True
                self.held_keys.append(k)
            except Exception:
                if posted:
                    self._release_untracked([k], None)
                raise

    def key_up(self, key: str, untracked: bool = False) -> None:
        k = normalize_key(key)
        with self._lock:
            if not untracked and k not in self.held_keys:
                return
            try:
                self._post(OSEvent("key_up", key=k))
            except Exception:
                # A key-up is harmless in any app and must always go out so a
                # key can never stay physically held after focus loss/abort.
                try:
                    self.backend.post(OSEvent("key_up", key=k))
                except Exception:
                    pass
                raise
            finally:
                if k in self.held_keys:
                    self.held_keys.remove(k)

    def _release_untracked(self, keys: list[str], button: str | None) -> None:
        """Safety release: key-up/mouse-up are harmless in any app and MUST go
        out even if focus was lost or Stop was pressed mid-gesture."""
        for b in ([button] if button else []):
            try:
                self.backend.post(OSEvent("mouse_up", button=b))
            except Exception:
                pass
            if self.held_button == b:
                self.held_button = None
        for k in reversed(keys):
            try:
                self.backend.post(OSEvent("key_up", key=k))
            except Exception:
                pass
        for k in keys:
            if k in self.held_keys:
                self.held_keys.remove(k)

    def _release_emergency(self) -> None:
        """Immediately release every key/button this controller still holds
        (used on FocusLost, Stop and any exception mid-gesture)."""
        keys = list(self.held_keys)
        button = self.held_button
        self.held_keys.clear()
        self.held_button = None
        if keys or button:
            self._release_untracked(keys, button)

    def release_all(self, cancel_operation: bool = True) -> None:
        """Release every held key and mouse button, then cancel an unfinished
        Blender operation with one tagged Escape when Blender is foreground."""
        with self._lock:
            keys = list(self.held_keys)
            button = self.held_button
            self.held_keys.clear()
            self.held_button = None
            self._release_untracked(keys, button)
            if cancel_operation:
                try:
                    info = self._window()
                    if is_blender_foreground(info.hwnd):
                        self.backend.post(OSEvent("key_down", key="escape"))
                        self.backend.post(OSEvent("key_up", key="escape"))
                except Exception:
                    pass

    # ------------------------------------------------------------ press helpers
    def key(self, key: str, hold_ms: float = 35) -> None:
        with self._lock:
            self.key_down(key)
            try:
                self._sleep(hold_ms / 1000.0)
            except BaseException:
                self._release_emergency()
                raise
            try:
                self.key_up(key)
            except BaseException:
                self._release_emergency()
                raise

    def hotkey(self, keys: list[str], hold_ms: float = 40) -> None:
        mods, mains = key_combo(keys)
        with self._lock:
            pressed: list[str] = []
            try:
                try:
                    for m in mods:
                        if m not in self.held_keys:
                            self.key_down(m)
                            pressed.append(m)
                        self._sleep(0.025)
                    # If the caller already holds modifiers, keep them; otherwise the
                    # pressed list holds them and is released after the main keys.
                    if not mains:
                        self._sleep(hold_ms / 1000.0)
                    for k in mains:
                        self.key_down(k)
                        try:
                            self._sleep(hold_ms / 1000.0)
                            self.key_up(k)
                        except BaseException:
                            self._release_emergency()
                            raise
                        self._sleep(0.015)
                except BaseException:
                    self._release_emergency()
                    raise
            finally:
                for m in reversed(pressed):
                    if m in self.held_keys:
                        try:
                            self.key_up(m)
                        except Exception:
                            self._release_untracked([m], None)

    def _char_to_key(self, ch: str) -> tuple[str, bool] | None:
        """Map a character to (key name, needs_shift) for the active Windows
        keyboard layout. Blender 2.79's GHOST text fields ignore
        KEYEVENTF_UNICODE, so typing uses real virtual-key presses instead.
        Returns None when the character cannot be produced without AltGr or
        Ctrl/Alt, in which case the caller falls back to a Unicode event."""
        if ch == " ":
            return "space", False
        if ch in ("\n", "\r"):
            return "return", False
        if ch == "\t":
            return "tab", False
        if sys.platform != "win32":
            return None
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
        user32.VkKeyScanW.restype = ctypes.c_short
        code = int(user32.VkKeyScanW(ch)) & 0xFFFF
        if code == 0xFFFF:
            return None
        vk = code & 0xFF
        shift_state = (code >> 8) & 0xFF
        if shift_state & ~1:
            return None
        name = _VK_TO_NAME.get(vk)
        if name is None or name in MODIFIER_KEYS:
            return None
        return name, bool(shift_state & 1)

    def _clipboard_paste(self, text: str) -> bool:
        """Paste Unicode text through the clipboard + Ctrl+V. Blender 2.79 ignores
        Unicode key events, so this is the fallback for characters the keyboard
        layout cannot produce (accents, symbols, non-Latin scripts). The previous
        clipboard text is restored half a second later."""
        if sys.platform != "win32":
            return False
        try:
            import win32clipboard
            import win32con
        except Exception:
            return False
        prev = None
        had_prev = False
        try:
            win32clipboard.OpenClipboard()
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    prev = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                    had_prev = True
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            pass
        try:
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
            return False
        try:
            self.hotkey(["control", "v"], hold_ms=45)
        except Exception:
            return False
        self._sleep(0.2)

        def restore() -> None:
            time.sleep(0.6)
            try:
                win32clipboard.OpenClipboard()
                try:
                    win32clipboard.EmptyClipboard()
                    if had_prev and prev is not None:
                        win32clipboard.SetClipboardText(prev, win32con.CF_UNICODETEXT)
                finally:
                    win32clipboard.CloseClipboard()
            except Exception:
                pass

        threading.Thread(target=restore, daemon=True, name="blendvoice-clip-clipboard").start()
        return True

    def type_text(self, text: str, max_chars: int = 400) -> None:
        """Type text with real key presses, one character at a time so Stop is
        honoured between characters. Works in Blender 2.79 text fields (its
        search box, F9 fields, rename, numeric entries). Text containing
        characters the keyboard layout cannot produce is pasted via the clipboard
        (Ctrl+V) because Blender 2.79 ignores Unicode key events."""
        text = str(text).replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > max_chars:
            raise ValueError(f"text too long ({len(text)} > {max_chars})")
        if "\x00" in text:
            raise ValueError("NUL in text")
        with self._lock:
            if sys.platform == "win32" and any(self._char_to_key(ch) is None for ch in text):
                if self._clipboard_paste(text):
                    return
            shift_held_by_us = False
            try:
                for ch in text:
                    mapped = self._char_to_key(ch)
                    if mapped is None:
                        if shift_held_by_us:
                            self.key_up("shift")
                            shift_held_by_us = False
                        # Last resort for characters the layout cannot produce.
                        self._post(OSEvent("unicode", text=ch))
                        continue
                    name, need_shift = mapped
                    if need_shift and not shift_held_by_us and "shift" not in self.held_keys:
                        self.key_down("shift")
                        shift_held_by_us = True
                    elif not need_shift and shift_held_by_us:
                        self.key_up("shift")
                        shift_held_by_us = False
                    self.key_down(name)
                    self._sleep(0.012)
                    self.key_up(name)
                    self._sleep(0.012)
            except BaseException:
                # FocusLost/Stop/any error mid-typing: release Shift + any held key now.
                self._release_emergency()
                shift_held_by_us = False
                raise
            finally:
                if shift_held_by_us and "shift" in self.held_keys:
                    try:
                        self._release_untracked(["shift"], None)
                    except Exception:
                        pass

    # ------------------------------------------------------------ mouse
    def move(self, x: float, y: float) -> None:
        with self._lock:
            self._post(OSEvent("mouse_move", x, y))

    def mouse_down(self, button: str = "left") -> None:
        if button not in ("left", "right", "middle"):
            raise ValueError(f"unknown button {button!r}")
        with self._lock:
            if self.held_button:
                return
            self._post(OSEvent("mouse_down", button=button))
            self.held_button = button

    def mouse_up(self, button: str | None = None) -> None:
        button = button or self.held_button
        if not button:
            return
        with self._lock:
            try:
                self._post(OSEvent("mouse_up", button=button))
            except Exception:
                try:
                    self.backend.post(OSEvent("mouse_up", button=button))
                except Exception:
                    pass
                raise
            finally:
                if self.held_button == button:
                    self.held_button = None

    def _hold_mods(self, modifiers: list[str] | None) -> list[str]:
        """Press modifier keys (Shift/Ctrl/Alt) and return the ones we pressed."""
        held: list[str] = []
        for m in modifiers or []:
            k = normalize_key(m)
            if k not in MODIFIER_KEYS:
                raise ValueError(f"not a modifier: {m!r}")
            if k not in self.held_keys:
                self.key_down(k)
                held.append(k)
                self._sleep(0.02)
        return held

    def _release_mods(self, held: list[str]) -> None:
        for k in reversed(held):
            if k in self.held_keys:
                # Direct post: modifiers must be released even if aborting.
                self._release_untracked([k], None)

    def click(
        self,
        x: float,
        y: float,
        button: str = "left",
        count: int = 1,
        delay_ms: float = 70,
        modifiers: list[str] | None = None,
    ) -> None:
        if button not in ("left", "right", "middle"):
            raise ValueError(f"unknown button {button!r}")
        with self._lock:
            held: list[str] = []
            try:
                self._post(OSEvent("mouse_move", x, y))
                self._sleep(0.035)
                held = self._hold_mods(modifiers)
                for n in range(max(1, int(count))):
                    self._post(OSEvent("mouse_down", x, y, button=button))
                    self.held_button = button
                    try:
                        self._sleep(delay_ms / 1000.0)
                        self._post(OSEvent("mouse_up", x, y, button=button))
                        self.held_button = None
                    except BaseException:
                        # Never leave the physical button stuck down.
                        if self.held_button == button:
                            self.held_button = None
                            try:
                                self.backend.post(OSEvent("mouse_up", button=button))
                            except Exception:
                                pass
                        raise
                    if n + 1 < count:
                        self._sleep(0.06)
            except BaseException:
                self._release_emergency()
                raise
            finally:
                self._release_mods(held)

    def drag(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        duration_ms: float = 500,
        button: str = "left",
        steps: int = 14,
        modifiers: list[str] | None = None,
    ) -> None:
        if button not in ("left", "right", "middle"):
            raise ValueError(f"unknown button {button!r}")
        with self._lock:
            held: list[str] = []
            try:
                self._post(OSEvent("mouse_move", x1, y1))
                self._sleep(0.05)
                held = self._hold_mods(modifiers)
                self._post(OSEvent("mouse_down", x1, y1, button=button))
                self.held_button = button
                try:
                    steps = max(4, min(40, int(steps)))
                    step_wait = max(0.0, (duration_ms / 1000.0) / steps)
                    for i in range(1, steps + 1):
                        t = i / steps
                        self._post(OSEvent("mouse_drag", x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, button=button))
                        if i < steps:
                            self._sleep(step_wait)
                    self._sleep(0.06)
                finally:
                    # Even on abort/focus-loss release the physical button.
                    if self.held_button == button:
                        self.held_button = None
                        try:
                            self.backend.post(OSEvent("mouse_up", button=button))
                        except Exception:
                            pass
            except BaseException:
                self._release_emergency()
                raise
            finally:
                self._release_mods(held)

    def scroll(self, x: float, y: float, dy: int = 0, dx: int = 0) -> None:
        """Mouse wheel. dy > 0 scrolls up (wheel away), dy < 0 down."""
        with self._lock:
            self._post(OSEvent("mouse_move", x, y))
            self._sleep(0.03)
            self._post(OSEvent("scroll", x, y, dx=int(dx), dy=int(dy)))
            self._sleep(0.08)


# Reverse of Freefall's canonical Windows virtual-key table, for character typing.
def _build_vk_to_name() -> dict[int, str]:
    if sys.platform != "win32":
        return {}
    from freefall.act.windows import VK_NAMES

    out: dict[int, str] = {}
    # First occurrence wins: letters/space names precede modifier aliases.
    for name, vk in VK_NAMES.items():
        if name in MODIFIER_KEYS:
            continue
        out.setdefault(int(vk), name)
    out[int(VK_NAMES["space"])] = "space"
    out[int(VK_NAMES["return"])] = "return"
    out[int(VK_NAMES["tab"])] = "tab"
    return out


_VK_TO_NAME: dict[int, str] = _build_vk_to_name()
