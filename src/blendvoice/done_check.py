"""Deterministic goal-versus-helper checks before accepting a model's "done".

The model is not trusted to verify its own work: when helper facts are available
we compare the user's request with the live scene (objects, thickness, duplicates,
requested colour, basic touch/inside relations). Any failed check is returned as
a short human-readable reason so the planner sends it back to the model.
"""
from __future__ import annotations

import math
import re
from typing import Any

COLOR_WORDS: dict[str, tuple[int, int, int]] = {
    "gold": (212, 160, 23),
    "golden": (212, 160, 23),
    "yellow": (230, 210, 40),
    "red": (200, 35, 35),
    "crimson": (190, 25, 45),
    "blue": (45, 105, 210),
    "green": (55, 155, 75),
    "orange": (230, 125, 30),
    "purple": (135, 60, 180),
    "violet": (135, 60, 180),
    "pink": (235, 130, 170),
    "brown": (125, 75, 40),
    "cream": (242, 227, 198),
    "white": (240, 240, 240),
    "black": (25, 25, 25),
    "grey": (128, 128, 128),
    "gray": (128, 128, 128),
    "silver": (190, 190, 195),
}

ADD_WORDS = ("add", "create", "make a", "make an", "new", "another", "second", "two", "three", "extra", "build")


def snapshot_objects(status: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for o in (status or {}).get("scene_objects") or []:
        if not isinstance(o, dict) or not o.get("name"):
            continue
        out[str(o["name"])] = {
            "name": str(o["name"]),
            "type": o.get("type", ""),
            "location": list(o.get("location") or []),
            "dimensions": list(o.get("dimensions") or []),
            "mesh": dict(o.get("mesh") or {}) if isinstance(o.get("mesh"), dict) else {},
            "material_info": list(o.get("material_info") or []),
        }
    return out


def _dims(o: dict[str, Any]) -> list[float]:
    d = []
    try:
        for v in o.get("dimensions") or []:
            d.append(abs(float(v)))
    except Exception:
        pass
    return d


def _loc(o: dict[str, Any]) -> list[float]:
    try:
        return [float(v) for v in (o.get("location") or [])]
    except Exception:
        return []


def _mesh_stats(o: dict[str, Any]) -> dict[str, int]:
    m = o.get("mesh") if isinstance(o.get("mesh"), dict) else {}
    out = {}
    for k in ("verts", "edges", "polys"):
        try:
            out[k] = int(m.get(k, 0) or 0)
        except Exception:
            out[k] = 0
    return out


def _hex_to_rgb(h: Any) -> tuple[int, int, int] | None:
    s = str(h or "").strip().lstrip("#")
    if len(s) != 6:
        return None
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except Exception:
        return None


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _material_hexes(o: dict[str, Any]) -> list[str]:
    out = []
    for m in o.get("material_info") or []:
        if isinstance(m, dict) and m.get("diffuse_hex"):
            out.append(str(m["diffuse_hex"]))
    for m in o.get("materials") or []:
        if isinstance(m, dict) and m.get("diffuse_hex"):
            out.append(str(m["diffuse_hex"]))
    return out


def _bbox(o: dict[str, Any]) -> tuple[list[float], list[float]] | None:
    loc, dims = _loc(o), _dims(o)
    if len(loc) < 3 or len(dims) < 3:
        return None
    lo = [loc[i] - dims[i] / 2.0 for i in range(3)]
    hi = [loc[i] + dims[i] / 2.0 for i in range(3)]
    return lo, hi


def _graphic_gap(a: dict[str, Any], b: dict[str, Any]) -> float | None:
    ba, bb = _bbox(a), _bbox(b)
    if ba is None or bb is None:
        return None
    gap = 0.0
    for i in range(3):
        d = max(ba[0][i] - bb[1][i], bb[0][i] - ba[1][i], 0.0)
        gap = max(gap, d)
    return gap


def _same_place_and_size(a: dict[str, Any], b: dict[str, Any]) -> bool:
    la, lb = _loc(a), _loc(b)
    da, db = _dims(a), _dims(b)
    if len(la) < 3 or len(lb) < 3 or len(da) < 3 or len(db) < 3:
        return False
    if max(abs(la[i] - lb[i]) for i in range(3)) > 0.35:
        return False
    # same size within a generous relative tolerance -> overlapping duplicate
    for i in range(3):
        scale = max(da[i], db[i], 0.25)
        if abs(da[i] - db[i]) > max(0.15, 0.15 * scale):
            return False
    # a flat zero object is not a duplicate of a solid one handled above; require same kind
    return bool(a.get("type") == b.get("type") == "MESH")


def _is_star_candidate(o: dict[str, Any]) -> bool:
    name = str(o.get("name", "")).lower()
    st = _mesh_stats(o)
    dims = _dims(o)
    if "star" in name:
        return True
    # A star built from a 10-vertex circle then extruded has >=20 verts and many side polys;
    # a flat filled circle has 1 face and zero thickness, so it is not accepted.
    if st.get("verts", 0) >= 10 and st.get("polys", 0) >= 4:
        return True
    return False


def _color_request(task: str) -> tuple[tuple[int, int, int] | None, str]:
    low = task.lower()
    m = re.search(r"#([0-9a-fA-F]{6})\b", task)
    if m:
        rgb = _hex_to_rgb(m.group(1))
        if rgb:
            return rgb, "#" + m.group(1)
    for word, rgb in COLOR_WORDS.items():
        if re.search(r"\b" + re.escape(word) + r"\b", low):
            return rgb, word
    return None, ""


def _wants_color(task: str, summary: str) -> tuple[tuple[int, int, int] | None, str]:
    rgb, name = _color_request(task)
    if rgb:
        return rgb, name
    # "make it gold" may be the request; otherwise the model's done summary may
    # claim a colour (reject a false claim).
    if any(w in task.lower() for w in ("colou", "color", "paint")):
        return None, "colour"
    return None, ""


def _is_3d_requested(task: str, summary: str) -> bool:
    low = (task + " " + summary).lower()
    if re.search(r"\b(flat|2d|2-d|planar)\b", task.lower()):
        return False
    return any(w in low for w in ("3d", "3-d", "three-dimensional", "extrud", "thick", "depth", "solid", "height", "raise", "prism"))


def _created(scene: dict[str, dict[str, Any]], baseline: dict[str, dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not baseline:
        return list(scene.values())
    base = set(baseline)
    return [o for n, o in scene.items() if n not in base]


def verify_done_goal(task: str, summary: str, status: dict[str, Any] | None,
                     baseline: dict[str, dict[str, Any]] | None = None) -> list[str]:
    """Return reasons the goal does not match helper facts (empty = accept)."""
    if not status:
        return []
    scene = snapshot_objects(status)
    if baseline is not None:
        baseline = {str(k): v for k, v in baseline.items()}
    created = _created(scene, baseline)
    low = (task or "").lower()
    sum_low = (summary or "").lower()
    issues: list[str] = []
    meshes = [o for o in scene.values() if o.get("type") == "MESH"]

    # ---- expected objects / primitives
    wants_star = "star" in low or "star" in sum_low
    if wants_star:
        if not any(_is_star_candidate(o) for o in meshes):
            issues.append(
                "a star mesh with real points/side faces was not found (need an object named Star or a mesh with >=10 verts and >=4 polygons; a flat single-face disc is not a star)"
            )

    noun_rules = [
        ("cube", lambda o: "cube" in str(o.get("name", "")).lower()),
        ("sphere", lambda o: "sphere" in str(o.get("name", "")).lower()),
        ("cylinder", lambda o: "cylinder" in str(o.get("name", "")).lower()),
        ("cone", lambda o: "cone" in str(o.get("name", "")).lower()),
        ("torus", lambda o: "torus" in str(o.get("name", "")).lower()),
        ("plane", lambda o: "plane" in str(o.get("name", "")).lower()),
        ("monkey", lambda o: "suzanne" in str(o.get("name", "")).lower() or "monkey" in str(o.get("name", "")).lower()),
    ]
    count_words = {"two": 2, "2": 2, "pair": 2, "three": 3, "3": 3, "four": 4, "4": 4}
    for noun, pred in noun_rules:
        if not re.search(r"\b" + noun + r"s?\b", low):
            continue
        matches = [o for o in scene.values() if o.get("type") == "MESH" and pred(o)]
        need_count = 1
        for w, n in count_words.items():
            if re.search(r"\b" + re.escape(w) + r"\b", low):
                need_count = max(need_count, n)
                break
        # "move the cube" / "make the cube taller" refers to an existing object
        if any(w in low for w in ADD_WORDS) and not any(w in low for w in ("move", "raise", "thicker", "less")):
            new_matches = [o for o in created if pred(o)]
            if not new_matches and len(matches) <= (len([o for o in (baseline or {}).values() if pred(o)]) if baseline else 0):
                # baseline had no such object and none was created, or only old ones exist
                if baseline is not None and not any(pred(o) for o in baseline.values()):
                    issues.append(f"no new {noun} object was created")
        if len(matches) < need_count:
            issues.append(f"expected {need_count} {noun} object(s) in the scene but found {len(matches)}")
        elif not matches:
            issues.append(f"expected a {noun} object in the scene")

    # chair / house / multi-part builds need at least one new mesh
    if any(w in low for w in ("chair", "house", "bucket", "broom", "building", "table", "lamp")):
        if not created or not any(o.get("type") == "MESH" for o in created):
            issues.append("no new mesh object was created for this multi-part object")

    # ---- thickness when a 3D object was requested (star defaults to 3D unless 'flat')
    wants_3d = _is_3d_requested(task, summary)
    if wants_star and not re.search(r"\b(flat|2d|2-d|planar)\b", low):
        wants_3d = True
    if wants_3d:
        targets = [o for o in (created or meshes) if o.get("type") == "MESH"]
        if wants_star:
            star_objs = [o for o in meshes if _is_star_candidate(o)]
            if star_objs:
                targets = star_objs
        if targets:
            solid = [o for o in targets if len(_dims(o)) >= 3 and min(_dims(o)) > 0.01]
            if not solid:
                dims_txt = "; ".join(f"{o.get('name')}={_dims(o)}" for o in targets[:3])
                issues.append(f"3D thickness is zero/flat (dimensions {dims_txt})")

    # ---- unexpected overlapping duplicates (unless the task asks for several copies)
    allows_multi = bool(re.search(r"\b(two|three|four|2|3|4|pair|duplicate|copy|copies|multiple|twice)\b", low))
    if not allows_multi:
        for i in range(len(meshes)):
            for j in range(i + 1, len(meshes)):
                a, b = meshes[i], meshes[j]
                if _same_place_and_size(a, b):
                    issues.append(
                        f"unexpected duplicate overlapping objects: {a.get('name')} and {b.get('name')} occupy the same place/size"
                    )
                    break
            else:
                continue
            break

    # ---- requested colour
    rgb, cname = _wants_color(task, summary)
    if cname:
        objs = meshes or list(scene.values())
        # prefer star/created/active objects when checking the colour
        pool = [o for o in objs if _is_star_candidate(o)] if wants_star else (created or objs)
        active = status.get("active_object") if isinstance(status.get("active_object"), dict) else None
        if active and active.get("material_info"):
            pool = [active] + [o for o in pool if o.get("name") != active.get("name")]
        if rgb is None:
            # only "colour/color" was requested, no specific word: require some material
            if not any(_material_hexes(o) for o in (objs or [])):
                issues.append("a colour was requested but no object has a material colour")
        else:
            ok = False
            seen = []
            for o in pool or []:
                for h in _material_hexes(o):
                    seen.append(h)
                    c = _hex_to_rgb(h)
                    if c and _distance(c, rgb) <= 115:
                        ok = True
                        break
                if ok:
                    break
            if not ok:
                issues.append(
                    f"requested colour {cname} ({rgb}) is not set on the target object; helper colours seen: {seen[:4] or 'none'}"
                )

    # ---- parts that should touch or be inside
    spatial = any(w in low for w in ("inside", "touch", "touching", "on top of", "under")) or any(
        w in low for w in ("chair", "house")
    )
    if spatial and len(meshes) >= 2:
        created_meshes = [o for o in meshes if o in created] if created else meshes
        if len(created_meshes) >= 2:
            min_gap = 999.0
            for i in range(len(created_meshes)):
                for j in range(i + 1, len(created_meshes)):
                    g = _graphic_gap(created_meshes[i], created_meshes[j])
                    if g is not None:
                        min_gap = min(min_gap, g)
            if min_gap > 0.75:
                issues.append(
                    f"parts should touch or sit inside each other, but the created objects are all separated (nearest gap {min_gap:.2f} m)"
                )

    return issues
