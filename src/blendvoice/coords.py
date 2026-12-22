"""Coordinate conversion between the model's 0..1000 grid and physical pixels.

Pipeline: model normalised (0..1000, y down) -> captured image pixels ->
Blender client physical pixels -> screen physical pixels for SendInput.
The process is per-monitor DPI aware (see windows.ensure_dpi_aware via
WindowsBackend), so client and screen values are physical pixels at every
Windows scaling factor; the ratios below are therefore scale-independent.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FrameGeometry:
    """Sizes needed to map a model coordinate onto the screen."""

    image_size: tuple[int, int]  # (w, h) of the exact image the model was sent
    client_origin: tuple[int, int]  # screen physical px of client (0, 0)
    client_size: tuple[int, int]  # client physical px
    source_size: tuple[int, int] | None = None  # original capture size (optional)


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def norm_to_image(nx: float, ny: float, image_w: int, image_h: int) -> tuple[float, float]:
    """0..1000 grid (x right, y down) -> pixel position in the model image."""
    nx = clamp(float(nx), 0.0, 1000.0)
    ny = clamp(float(ny), 0.0, 1000.0)
    return nx / 1000.0 * image_w, ny / 1000.0 * image_h


def image_to_client(ix: float, iy: float, image_w: int, image_h: int, client_w: int, client_h: int) -> tuple[float, float]:
    """Pixel in the (possibly downscaled) image -> client physical pixel."""
    if image_w <= 0 or image_h <= 0:
        raise ValueError("image has no size")
    return ix * client_w / image_w, iy * client_h / image_h


def norm_to_client(nx: float, ny: float, frame: FrameGeometry) -> tuple[float, float]:
    ix, iy = norm_to_image(nx, ny, *frame.image_size)
    return image_to_client(ix, iy, *frame.image_size, *frame.client_size)


def norm_to_screen(nx: float, ny: float, frame: FrameGeometry) -> tuple[float, float]:
    cx, cy = norm_to_client(nx, ny, frame)
    ox, oy = frame.client_origin
    x = clamp(ox + cx, ox, ox + frame.client_size[0] - 1)
    y = clamp(oy + cy, oy, oy + frame.client_size[1] - 1)
    return x, y


def client_to_norm(cx: float, cy: float, client_w: int, client_h: int) -> tuple[float, float]:
    """Client physical pixel (e.g. helper editor rect) -> 0..1000 grid."""
    if client_w <= 0 or client_h <= 0:
        return 0.0, 0.0
    return clamp(cx / client_w * 1000.0, 0.0, 1000.0), clamp(cy / client_h * 1000.0, 0.0, 1000.0)


def rect_to_norm(rect: tuple[float, float, float, float], client_w: int, client_h: int) -> tuple[float, float, float, float]:
    """(x, y, w, h) client px -> (x1, y1, x2, y2) on the 0..1000 grid."""
    x, y, w, h = rect
    x1, y1 = client_to_norm(x, y, client_w, client_h)
    x2, y2 = client_to_norm(x + w, y + h, client_w, client_h)
    return round(x1), round(y1), round(x2), round(y2)


def frame_from_capture(window, image_size: tuple[int, int]) -> FrameGeometry:
    return FrameGeometry(
        image_size=image_size,
        client_origin=window.client_origin,
        client_size=window.client_size,
        source_size=window.client_size,
    )
