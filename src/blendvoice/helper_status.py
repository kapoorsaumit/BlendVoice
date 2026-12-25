"""Read and summarise the optional Blender helper's read-only status file.

The helper is optional: every function here returns None / "unavailable" when
the file is missing, stale, from another process, or malformed. The planner
then works from screenshots alone.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


def status_path() -> Path:
    return Path(os.environ.get("BLENDVOICE_STATUS_FILE") or Path(tempfile.gettempdir()) / "blendvoice_status.json")


def _candidate_paths() -> list[Path]:
    env = os.environ.get("BLENDVOICE_STATUS_FILE")
    default = Path(tempfile.gettempdir()) / "blendvoice_status.json"
    home = Path.home() / ".blendvoice" / "status.json"
    out: list[Path] = []
    for p in ([Path(env)] if env else []) + [default, home]:
        if p not in out:
            out.append(p)
    return out


def read_status(pid: int | None = None, max_age_s: float = 2.0, path: Path | None = None) -> dict[str, Any] | None:
    """Newest valid helper payload. Returns None when the helper is absent,
    stale, from another Blender process, or malformed."""
    paths = [Path(path)] if path else _candidate_paths()
    best: dict[str, Any] | None = None
    for p in paths:
        try:
            raw = p.read_text(encoding="utf-8")
            data = json.loads(raw)
        except Exception:
            continue
        if not isinstance(data, dict) or data.get("source") != "blendvoice_helper":
            continue
        ts = data.get("timestamp")
        if not isinstance(ts, (int, float)) or abs(time.time() - ts) > max_age_s + 1.0:
            continue
        if pid is not None and int(data.get("pid", -1)) != int(pid):
            continue
        if best is None or float(ts) > float(best.get("timestamp", 0)):
            best = data
    return best


def areas_normalized(status: dict[str, Any]) -> list[dict[str, Any]]:
    """Helper editor rectangles (origin bottom-left) -> 0..1000 grid, y down."""
    ws = status.get("window_size") or [0, 0]
    W, H = float(ws[0] or 0), float(ws[1] or 0)
    out: list[dict[str, Any]] = []
    if W <= 0 or H <= 0:
        return out
    for a in status.get("areas") or []:
        try:
            x, y, w, h = float(a["x"]), float(a["y"]), float(a["width"]), float(a["height"])
            out.append(
                {
                    "type": a.get("type", "?"),
                    "rect": (
                        round(x / W * 1000),
                        round((1.0 - (y + h) / H) * 1000),
                        round((x + w) / W * 1000),
                        round((1.0 - y / H) * 1000),
                    ),
                }
            )
        except Exception:
            continue
    return out


def find_area(status: dict[str, Any], area_type: str = "VIEW_3D") -> tuple[int, int, int, int] | None:
    for a in areas_normalized(status):
        if a["type"] == area_type:
            return a["rect"]
    return None


def summarize(status: dict[str, Any] | None, note: str = "") -> str:
    """Compact text for the model prompt (keeps tokens low)."""
    if not status:
        return "HELPER: unavailable (use screenshots only)." + (f" {note}" if note else "")
    lines: list[str] = []
    # Note: Blender 2.79's window_manager.operators only lists recently invoked
    # operators (it keeps stale entries and does not list modal transforms), so
    # it is reported as "recent_ops" and must not be read as "nothing active".
    lines.append(
        "HELPER: Blender {ver}; mode={mode}; file={fp!r}; unsaved={dirty}; engine={eng}{ops}".format(
            ver=status.get("blender_version", "?"),
            mode=status.get("mode", "?"),
            fp=status.get("filepath", ""),
            dirty=status.get("is_dirty", False),
            eng=status.get("render_engine", "?"),
            ops=("; recent_ops=" + ",".join((status.get("active_operators") or [])[-3:])) if status.get("active_operators") else "",
        )
    )
    active = status.get("active_object")
    if active:
        dims = "x".join(str(round(v, 3)) for v in active.get("dimensions", []))
        loc = ",".join(str(round(v, 3)) for v in active.get("location", []))
        minfo = active.get("material_info") or []
        mats_txt = ", ".join(f"{m.get('name')}={m.get('diffuse_hex')}" for m in minfo) if minfo else str(active.get("materials") or [])
        lines.append(
            f"ACTIVE: {active.get('name')} [{active.get('type')}]; dims={dims}; loc={loc}; "
            f"materials=[{mats_txt}]; modifiers={active.get('modifiers') or []}"
            + (f"; mesh={active.get('mesh')}" if active.get("mesh") else "")
        )
    sel = status.get("selected_objects") or []
    names = [f"{o.get('name')}[{o.get('type')}]" for o in sel]
    lines.append(f"SELECTED ({status.get('selected_count', len(sel))}): {', '.join(names) if names else 'none'}")
    es = status.get("edit_selection")
    if isinstance(es, dict):
        parts: list[str] = []
        any_sel = False
        all_sel = True
        for key in ("verts", "edges", "faces"):
            v = es.get(key) or {}
            try:
                n_sel, n_tot = int(v.get("selected", 0)), int(v.get("total", 0))
            except Exception:
                n_sel, n_tot = 0, 0
            parts.append(f"{key} {n_sel}/{n_tot} selected")
            if n_sel > 0:
                any_sel = True
            if n_tot <= 0 or n_sel < n_tot:
                all_sel = False
        if not any_sel:
            rule = "NONE selected: key a once = select all (a twice clears again)"
        elif all_sel:
            rule = "ALL selected: key a once = deselect all; key a twice = select all (clear, then select)"
        else:
            rule = "SOME selected: key a once = deselect all; key a twice = select all (first clears, second selects)"
        lines.append("EDIT SELECTION: " + "; ".join(parts) + " — " + rule)
    objs = status.get("scene_objects") or []
    if objs:
        lines.append(
            "SCENE: "
            + "; ".join(
                f"{o.get('name')}[{o.get('type')}]@({','.join(str(v) for v in o.get('location', []))})"
                + (f" dims({','.join(str(v) for v in o.get('dimensions', []))})" if o.get("type") == "MESH" else "")
                + (
                    " mat(" + ",".join(f"{m.get('diffuse_hex')}" for m in (o.get("material_info") or [])) + ")"
                    if o.get("material_info")
                    else ""
                )
                for o in objs[:20]
            )
            + (" ..." if len(objs) > 20 else "")
        )
    areas = areas_normalized(status)
    if areas:
        lines.append(
            "EDITORS (0-1000 rect x1,y1,x2,y2): "
            + "; ".join(f"{a['type']}={','.join(str(v) for v in a['rect'])}" for a in areas)
        )
        # The fixed coordinates in the skills assume the normal 5-editor layout.
        types = {a["type"] for a in areas}
        expected = {"VIEW_3D", "PROPERTIES", "OUTLINER", "TIMELINE"}
        if not expected.issubset(types):
            lines.append(
                "LAYOUT WARNING: an editor is maximized or hidden (editors now: "
                + ", ".join(sorted(types))
                + "). All fixed grid coordinates in the skills are for the NORMAL layout. "
                "Restore it first: click the 'Back to Previous' button at the top-left, or pointer over the big editor "
                "-> key space -> type 'Maximize Area' -> key return; then look."
            )
    maximized = status.get("maximized_area")
    if maximized:
        lines.append(
            f"MAXIMIZED AREA: {maximized} — fixed grid coordinates do NOT apply. Restore the normal layout FIRST "
            "(click 'Back to Previous' at top-left, or pointer over the big editor -> key space -> 'Maximize Area' -> return) and look."
        )
    v = status.get("view3d")
    if v:
        lines.append(f"VIEW3D: shading={v.get('shading')}; perspective={v.get('perspective')}; distance={v.get('distance')}")
    pc = status.get("properties_context")
    if pc:
        if str(pc).upper() == "MATERIAL":
            lines.append(f"PROPERTIES TAB: {pc} (Material context is OPEN)")
        else:
            lines.append(
                f"PROPERTIES TAB: {pc} (NOT MATERIAL — New/Diffuse/materials controls are missing; "
                "scroll the narrow Properties tab row to the sphere Material icon and click it where the screenshot shows it)"
            )
    cur = status.get("cursor")
    try:
        cur_off = cur is not None and any(abs(float(c)) > 1e-4 for c in cur)
    except Exception:
        cur_off = False
    if cur_off:
        lines.append(
            "CURSOR: 3D cursor is at ("
            + ",".join(f"{float(c):.2f}" for c in cur)
            + ") — NOT at the origin. New objects (Add ...) are created here. Left clicks in the 3D viewport move the cursor; "
            "recover with operator search \"Snap Cursor to Center\" before adding objects."
        )
    return "\n".join(lines)


def _objects_map(status: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for o in (status or {}).get("scene_objects") or []:
        if isinstance(o, dict) and o.get("name"):
            out[str(o["name"])] = o
    return out


def _fmt_vec(v: Any) -> str:
    try:
        return "[" + ", ".join(f"{float(x):.3f}" for x in v) + "]"
    except Exception:
        return str(v)


def _mats(o: dict[str, Any]) -> list[str]:
    info = o.get("material_info")
    if isinstance(info, list) and info:
        return [f"{m.get('name', '?')}={m.get('diffuse_hex', '?')}" for m in info if isinstance(m, dict)]
    return [str(m) for m in (o.get("materials") or [])]


def diff_status(before: dict[str, Any] | None, after: dict[str, Any] | None) -> str:
    """Short CREATED / CHANGED / DELETED / MODE / SELECTION summary between two
    helper payloads (used to tell the model what changed after a pause and to
    give stale-fact feedback). Returns NOTHING CHANGED when equal."""
    if not before or not after:
        return "no helper facts to compare"
    parts: list[str] = []
    b_objs, a_objs = _objects_map(before), _objects_map(after)
    created = sorted(set(a_objs) - set(b_objs))
    deleted = sorted(set(b_objs) - set(a_objs))
    if created:
        parts.append("CREATED: " + ", ".join(created))
    if deleted:
        parts.append("DELETED: " + ", ".join(deleted))
    changed: list[str] = []
    for name in sorted(set(a_objs) & set(b_objs)):
        b, a = b_objs[name], a_objs[name]
        bits: list[str] = []
        for key, label in (("location", "location"), ("dimensions", "dimensions")):
            bv, av = b.get(key), a.get(key)
            if bv is not None and av is not None:
                try:
                    if any(abs(float(x) - float(y)) > 1e-3 for x, y in zip(bv, av)) or len(bv) != len(av):
                        bits.append(f"{label} {_fmt_vec(bv)} -> {_fmt_vec(av)}")
                except Exception:
                    if bv != av:
                        bits.append(f"{label} {bv} -> {av}")
        bm, am = _mats(b), _mats(a)
        if bm != am:
            bits.append(f"materials {bm} -> {am}")
        if b.get("type") != a.get("type"):
            bits.append(f"type {b.get('type')} -> {a.get('type')}")
        if bits:
            changed.append(f"{name} (" + "; ".join(bits) + ")")
    if changed:
        parts.append("CHANGED: " + ", ".join(changed))
    if str(before.get("mode", "")) != str(after.get("mode", "")):
        parts.append(f"MODE: {before.get('mode')} -> {after.get('mode')}")
    b_sel = sorted(str(o.get("name")) for o in (before.get("selected_objects") or []) if isinstance(o, dict) and o.get("name"))
    a_sel = sorted(str(o.get("name")) for o in (after.get("selected_objects") or []) if isinstance(o, dict) and o.get("name"))
    b_es, a_es = before.get("edit_selection"), after.get("edit_selection")
    if b_sel != a_sel or b_es != a_es:
        sel = f"SELECTION: objects {b_sel} -> {a_sel}"
        if a_es:
            sel += "; edit verts %s/%s -> %s/%s" % (
                (b_es or {}).get("verts", {}).get("selected", "?"),
                (b_es or {}).get("verts", {}).get("total", "?"),
                a_es.get("verts", {}).get("selected", "?"),
                a_es.get("verts", {}).get("total", "?"),
            )
        parts.append(sel)
    ba = (before.get("active_object") or {}).get("name")
    aa = (after.get("active_object") or {}).get("name")
    if ba != aa:
        parts.append(f"ACTIVE: {ba} -> {aa}")
    bpc, apc = str(before.get("properties_context", "") or ""), str(after.get("properties_context", "") or "")
    if bpc != apc:
        parts.append(f"UI: PROPERTIES TAB {bpc or '?'} -> {apc or '?'}")
    bma, ama = str(before.get("maximized_area", "") or ""), str(after.get("maximized_area", "") or "")
    if bma != ama:
        parts.append(f"UI: MAXIMIZED AREA {bma or 'none'} -> {ama or 'none'}")
    return "; ".join(parts) if parts else "NOTHING CHANGED"


def viewport_center(status: dict[str, Any] | None) -> tuple[float, float] | None:
    if not status:
        return None
    rect = find_area(status, "VIEW_3D")
    if not rect:
        return None
    return (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0
