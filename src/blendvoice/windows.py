"""Windows window discovery, focus lock, and Blender-window-only capture.

Everything here is physical pixels: the process is made per-monitor DPI aware
before any window rectangle is read (Freefall's ``ensure_dpi_aware``).
"""

from __future__ import annotations

import ctypes
import glob
import io
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

if sys.platform == "win32":
    import mss
    import win32api
    import win32con
    import win32gui
    import win32process
    import win32ui
    from ctypes import wintypes

    from freefall._win32 import ensure_dpi_aware
else:  # pragma: no cover - the app targets Windows; imports stay testable elsewhere
    win32gui = None


@dataclass
class BlenderWindow:
    hwnd: int
    pid: int
    title: str
    window_rect: tuple[int, int, int, int]  # left, top, right, bottom (screen px)
    client_origin: tuple[int, int]  # screen px
    client_size: tuple[int, int]  # width, height (physical px)
    minimized: bool
    maximized: bool

    @property
    def area(self) -> int:
        return self.client_size[0] * self.client_size[1]


def process_name(pid: int) -> str:
    try:
        import psutil

        return psutil.Process(pid).name().lower()
    except Exception:
        return ""


def _window_info(hwnd: int) -> BlenderWindow | None:
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if "blender" not in process_name(pid):
            return None
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        cx, cy, cw, ch = win32gui.GetClientRect(hwnd)
        origin = win32gui.ClientToScreen(hwnd, (0, 0))
        return BlenderWindow(
            hwnd=int(hwnd),
            pid=int(pid),
            title=win32gui.GetWindowText(hwnd),
            window_rect=(int(left), int(top), int(right), int(bottom)),
            client_origin=(int(origin[0]), int(origin[1])),
            client_size=(int(cw), int(ch)),
            minimized=bool(win32gui.IsIconic(hwnd)),
            maximized=bool(ctypes.windll.user32.IsZoomed(hwnd)),
        )
    except Exception:
        return None


def find_blender_windows() -> list[BlenderWindow]:
    """All visible top-level Blender windows, usable ones first."""
    if sys.platform != "win32":
        return []
    found: list[BlenderWindow] = []

    def cb(hwnd, _extra):
        if win32gui.IsWindowVisible(hwnd):
            info = _window_info(hwnd)
            # Minimized windows report a 0x0 / -32000 rect; keep them so
            # launch_blender can restore the window it just started.
            if info is not None and (
                info.minimized or (info.client_size[0] > 200 and info.client_size[1] > 150)
            ):
                found.append(info)

    win32gui.EnumWindows(cb, None)
    found.sort(key=lambda w: (w.minimized, -w.area))
    return found


def find_blender_window(hwnd: int | None = None) -> BlenderWindow | None:
    windows = find_blender_windows()
    if hwnd is not None:
        for w in windows:
            if w.hwnd == hwnd:
                return w
    return windows[0] if windows else None


def foreground_info() -> tuple[int, int, str, str]:
    """(hwnd, pid, process name, class) of the current foreground window."""
    if sys.platform != "win32":
        return 0, 0, "", ""
    hwnd = int(win32gui.GetForegroundWindow() or 0)
    if not hwnd:
        return 0, 0, "", ""
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        return hwnd, int(pid), process_name(pid), win32gui.GetClassName(hwnd)
    except Exception:
        return hwnd, 0, "", ""


def is_blender_foreground(hwnd: int | None = None) -> bool:
    """True when the foreground window belongs to the same Blender process.

    Blender menus and popups are drawn inside the same window; comparing the
    foreground process (not just hwnd equality) also accepts a separate Blender
    popup window should a build create one.
    """
    if sys.platform != "win32":
        return False
    target = find_blender_window(hwnd) if hwnd is None else None
    fg_hwnd, fg_pid, fg_name, _ = foreground_info()
    if not fg_hwnd:
        return False
    if target is None:
        # hwnd was given explicitly (or no window was found): resolve pid.
        if hwnd is not None:
            try:
                _, tpid = win32process.GetWindowThreadProcessId(hwnd)
                return int(tpid) == fg_pid and "blender" in fg_name
            except Exception:
                return False
        return False
    return fg_pid == target.pid and "blender" in fg_name


def focus_window(hwnd: int, timeout: float = 1.5) -> bool:
    """Bring a window to the foreground and verify it; never forces over a
    UAC/secure desktop. Uses the Alt-key + AttachThreadInput technique."""
    if sys.platform != "win32":
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        fg = int(win32gui.GetForegroundWindow() or 0)
        _, tpid = win32process.GetWindowThreadProcessId(hwnd)
        _, fpid = win32process.GetWindowThreadProcessId(fg) if fg else (0, 0)
        if fg and fpid == tpid:
            return True
        cur = win32api.GetCurrentThreadId()
        fg_thread = win32process.GetWindowThreadProcessId(fg)[0] if fg else 0
        tgt_thread = win32process.GetWindowThreadProcessId(hwnd)[0]
        # Sending an Alt key-up via keybd_event lets SetForegroundWindow
        # succeed from a background process (documented foreground-lock rule).
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        attached_fg = False
        attached_tgt = False
        try:
            if fg_thread and fg_thread != cur:
                attached_fg = bool(win32process.AttachThreadInput(cur, fg_thread, True))
            if tgt_thread and tgt_thread != cur:
                attached_tgt = bool(win32process.AttachThreadInput(cur, tgt_thread, True))
            win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
            win32gui.BringWindowToTop(hwnd)
            win32gui.SetForegroundWindow(hwnd)
        finally:
            if attached_tgt:
                win32process.AttachThreadInput(cur, tgt_thread, False)
            if attached_fg:
                win32process.AttachThreadInput(cur, fg_thread, False)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            fg_now, fg_pid, fg_name, _ = foreground_info()
            if fg_now and fg_pid == tpid:
                return True
            time.sleep(0.03)
    except Exception:
        return False
    return False


# ------------------------------------------------------------------ launching
def discover_blender() -> str | None:
    """Locate blender.exe without touching user projects or the registry.

    Order: explicit env, PATH, then common install roots (including E:\\blender
    because this machine keeps portable builds there).
    """
    for var in ("BLENDVOICE_BLENDER_EXE", "BLENDER_EXE"):
        p = os.environ.get(var)
        if p and Path(p).is_file():
            return str(Path(p))
    which = shutil.which("blender")
    if which:
        return which
    patterns = [
        r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
        r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",
        r"E:\blender\blender-*\blender.exe",
        r"D:\blender\blender-*\blender.exe",
        str(Path.home() / r"blender\blender-*\blender.exe"),
        str(Path.home() / r"scoop\apps\blender\current\blender.exe"),
    ]
    hits: list[str] = []
    for pat in patterns:
        hits.extend(glob.glob(pat))
    if not hits:
        return None
    # Newest version first (2.79 < 2.80 < 5.2 lexicographically after sort).
    hits.sort(reverse=True)
    return hits[0]


def launch_blender(
    executable: str | None = None,
    extra_args: list[str] | None = None,
    env: dict[str, str] | None = None,
) -> int:
    """Start Blender detached from the calling console. Launching through the
    OS is the one Blender-related operation allowed outside input injection."""
    import subprocess

    exe = executable or discover_blender()
    if not exe:
        raise FileNotFoundError("Blender executable not found; set BLENDVOICE_BLENDER_EXE")
    args = [exe, "--factory-startup", "--disable-autoexec"]
    if extra_args:
        args.extend(extra_args)
    # Do not break away from a job object: the child lives with this session.
    creation = 0
    if sys.platform == "win32":
        creation = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        args,
        cwd=str(Path(exe).parent),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation,
        close_fds=True,
    )
    return int(proc.pid)


# ------------------------------------------------------------------ capturing
def _printwindow_image(hwnd: int, width: int, height: int, flag: int = 2):
    from PIL import Image

    hwnd_dc = win32gui.GetWindowDC(hwnd)
    mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
    save_dc = mfc_dc.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    try:
        bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(bitmap)
        ok = ctypes.windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(), flag)
        if not ok:
            return None
        info = bitmap.GetInfo()
        bits = bitmap.GetBitmapBits(True)
        return Image.frombuffer(
            "RGB", (info["bmWidth"], info["bmHeight"]), bits, "raw", "BGRX", 0, 1
        ).copy()
    finally:
        win32gui.DeleteObject(bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)


def _screen_crop(info: BlenderWindow):
    from PIL import Image

    left, top = info.client_origin
    w, h = info.client_size
    if w <= 0 or h <= 0:
        return None
    with mss.MSS() as sct:
        shot = sct.grab({"left": left, "top": top, "width": w, "height": h})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX").copy()


def capture_blender_window(hwnd: int | None = None) -> tuple["object", BlenderWindow, str]:
    """Capture only the Blender client area.

    Uses PrintWindow(PW_RENDERFULLCONTENT) first so other windows (including
    BlendVoice's own floating bar) never appear in the image. Falls back to a
    screen crop ONLY when Blender is foreground and PrintWindow gave no pixels.
    Returns (PIL image, window info, method).
    """
    info = find_blender_window(hwnd)
    if info is None:
        raise RuntimeError("no visible Blender window")
    wl, wt, wr, wb = info.window_rect
    ww, wh = wr - wl, wb - wt
    if ww <= 0 or wh <= 0:
        raise RuntimeError("Blender window has no size")
    img = None
    method = "printwindow"
    if not info.minimized:
        for flag in (2, 0):
            img = _printwindow_image(info.hwnd, ww, wh, flag)
            if img is not None:
                # Crop the client area out of the full-window image.
                ox = info.client_origin[0] - wl
                oy = info.client_origin[1] - wt
                cw, ch = info.client_size
                img = img.crop((ox, oy, ox + cw, oy + ch))
                # A blank frame (all black / uniform) means the GPU surface was
                # not returned; try the other flag, then the crop fallback.
                lo, hi = img.convert("L").getextrema()
                if hi - lo > 4:
                    return img, info, method
                img = None
    if is_blender_foreground(info.hwnd):
        img = _screen_crop(info)
        method = "screen-crop"
        if img is not None:
            lo, hi = img.convert("L").getextrema()
            if hi - lo > 4:
                return img, info, method
    raise RuntimeError("Blender window could not be captured (minimized or occluded?)")


def image_to_jpeg(img, max_edge: int = 1280, quality: int = 78) -> tuple[bytes, tuple[int, int], tuple[int, int]]:
    """Downscale for the model and return (jpeg bytes, image size, source size)."""
    source = img.size
    if max(img.size) > max_edge:
        scale = max_edge / max(img.size)
        size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        small = img.resize(size)
    else:
        small = img
    buf = io.BytesIO()
    small.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=False)
    return buf.getvalue(), small.size, source

# ---------------------------------------------------------------- overlay input safety
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
GA_ROOT = 2


def set_window_click_through(hwnd: int, enabled: bool) -> bool:
    """Make one of BlendVoice's own windows ignore mouse hit-testing and never
    activate while the agent is driving Blender; restore normal clicks when
    paused/finished. Keeps WS_EX_LAYERED (needed by Tk's -transparentcolor)."""
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        ex = int(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE))
        if enabled:
            ex |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_LAYERED
        else:
            ex &= ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE, ex)
        return True
    except Exception:
        return False


def click_through_exstyle(ex: int, enabled: bool) -> int:
    """Pure bit calculation used by set_window_click_through (unit tests)."""
    ex = int(ex)
    if enabled:
        return ex | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_LAYERED
    return ex & ~(WS_EX_TRANSPARENT | WS_EX_NOACTIVATE)


def tk_window_handle(widget) -> int:
    """Real top-level Win32 HWND behind a Tk toplevel (or 0 on failure)."""
    if sys.platform != "win32" or widget is None:
        return 0
    try:
        hwnd = int(widget.winfo_id())
        parent = int(ctypes.windll.user32.GetParent(hwnd) or 0)
        return parent or hwnd
    except Exception:
        return 0


def window_at_point(x: float, y: float) -> tuple[int, int, str, str] | None:
    """(root hwnd, pid, process name, title) of the top-most window at physical
    screen point (x, y). Click-through windows are skipped by WindowFromPoint."""
    if sys.platform != "win32":
        return None
    try:
        pt = wintypes.POINT(int(round(float(x))), int(round(float(y))))
        hwnd = int(win32gui.WindowFromPoint((pt.x, pt.y)) or 0)
        if not hwnd:
            return None
        root = int(ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT) or hwnd)
        title = str(win32gui.GetWindowText(hwnd) or "")
        try:
            _, pid = win32process.GetWindowThreadProcessId(root)
        except Exception:
            pid = 0
        return root, int(pid), process_name(int(pid)), title
    except Exception:
        return None


def window_point_is_blender(point_info: tuple[int, int, str, str] | None, blender_pid: int, blender_hwnd: int) -> bool:
    if not point_info:
        return True  # unknown (API unavailable): foreground lock still applies
    root, pid, name, _title = point_info
    try:
        broot = int(ctypes.windll.user32.GetAncestor(int(blender_hwnd), GA_ROOT) or int(blender_hwnd))
    except Exception:
        broot = int(blender_hwnd or 0)
    if blender_hwnd and root == broot:
        return True
    return bool(blender_pid and int(pid) == int(blender_pid) and "blender" in str(name).lower())
