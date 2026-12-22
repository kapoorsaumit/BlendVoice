"""Listen-only user input monitor around Freefall's UserInputMonitor.

- Real (untagged) keyboard/mouse activity while Blender is foreground means the
  user took over -> the agent pauses immediately.
- Esc twice within one second -> KillSwitch -> stop.
- Our own injected input carries Freefall's OUR_TAG and is ignored.

The monitor never blocks or modifies events.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from freefall.act.interrupt import UserInputMonitor
from freefall.safety.killswitch import KillSwitch

from .windows import foreground_info

VK_F8 = 0x77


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
        self._lock = threading.Lock()
        self.started = False
        self.takeovers = 0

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
        with self._lock:
            if now < self._suppress_until:
                return
            if kind == "key_down" and keycode in self.ptt_vks:
                # The push-to-talk key/combo itself is BlendVoice's, not a takeover.
                self._ptt_until = max(self._ptt_until, now + 0.8)
                return
            if now < self._ptt_until:
                return
        if not self.is_active():
            return
        _h, _p, name, _c = foreground_info()
        if "blender" not in (name or ""):
            # Typing in BlendVoice's own bar or another app is not a takeover of Blender.
            return
        self.takeovers += 1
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
