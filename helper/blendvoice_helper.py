"""BlendVoice read-only status helper for Blender 2.79 (also loads on 2.8x/5.x).

Run at launch (no installation, no preferences changed):

    blender --python helper/blendvoice_helper.py

It is an optional reporter only. There are NO edit commands here: no operators
that modify the scene, no exec/eval, no network, no file writes other than one
small JSON status file in the temp directory (or BLENDVOICE_STATUS_FILE).
Every bpy access happens on Blender's main thread inside a pass-through modal
operator timer (Blender 2.79 has no bpy.app.timers). BlendVoice still works if
this file is not loaded; it then relies on screenshots alone.
"""

bl_info = {
    "name": "BlendVoice read-only status",
    "author": "BlendVoice contributors",
    "version": (0, 1, 0),
    "blender": (2, 79, 0),
    "location": "Started with --python; no UI",
    "description": "Reports Blender mode, selection and editor rectangles as JSON. Never edits.",
    "category": "System",
}

import json
import os
import tempfile
import time

import bpy

_last_write = 0.0
_last_payload = None


def _status_path():
    return os.environ.get("BLENDVOICE_STATUS_FILE") or os.path.join(
        tempfile.gettempdir(), "blendvoice_status.json"
    )


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _lin_to_srgb(c):
    try:
        c = float(c)
    except Exception:
        return 0.0
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _material_info(obj):
    """Read-only colours of the materials on an object (diffuse -> sRGB hex)."""
    out = []
    for slot in _safe(lambda: obj.material_slots, []) or []:
        mat = _safe(lambda: slot.material, None)
        if mat is None:
            continue
        d = _safe(lambda: list(mat.diffuse_color), [0.0, 0.0, 0.0]) or [0.0, 0.0, 0.0]
        rgb = [round(_lin_to_srgb(v), 4) for v in d[:3]]
        out.append(
            {
                "name": mat.name,
                "diffuse_hex": "#%02X%02X%02X" % tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in rgb),
            }
        )
    return out


def _object_info(obj):
    if obj is None:
        return None
    d = {
        "name": obj.name,
        "type": obj.type,
        "location": [round(v, 4) for v in _safe(lambda: obj.location, [])],
        "dimensions": [round(v, 4) for v in _safe(lambda: obj.dimensions, [])],
        "scale": [round(v, 4) for v in _safe(lambda: obj.scale, [])],
        "rotation_deg": [round(v * 57.29577951308232, 2) for v in _safe(lambda: obj.rotation_euler, [])],
        "selected": bool(_safe(lambda: obj.select, False)),
        "hide": bool(_safe(lambda: obj.hide, False)),
        "hide_viewport": bool(_safe(lambda: obj.hide_viewport, False)),
        "modifiers": [m.type for m in _safe(lambda: obj.modifiers, [])],
        "materials": [s.material.name for s in _safe(lambda: obj.material_slots, []) if s.material],
        "material_info": _material_info(obj),
    }
    if obj.type == "MESH":
        mesh = _safe(lambda: obj.data, None)
        if mesh is not None:
            d["mesh"] = {
                "verts": len(_safe(lambda: mesh.vertices, [])),
                "edges": len(_safe(lambda: mesh.edges, [])),
                "polys": len(_safe(lambda: mesh.polygons, [])),
            }
            d["materials"].extend(
                m.name for m in _safe(lambda: mesh.materials, []) if m is not None and m.name not in d["materials"]
            )
    if obj.type == "FONT":
        d["body"] = _safe(lambda: obj.data.body, "")
    return d


def _edit_selection(active, mode):
    """Live read-only Edit Mode mesh selection counts via bmesh (no edits)."""
    if active is None or getattr(active, "type", "") != "MESH" or str(mode) != "EDIT_MESH":
        return None
    try:
        import bmesh

        bm = bmesh.from_edit_mesh(active.data)
        return {
            "verts": {"selected": sum(1 for v in bm.verts if v.select), "total": len(bm.verts)},
            "edges": {"selected": sum(1 for e in bm.edges if e.select), "total": len(bm.edges)},
            "faces": {"selected": sum(1 for f in bm.faces if f.select), "total": len(bm.faces)},
        }
    except Exception:
        return None


def _active_operators():
    wm = _safe(lambda: bpy.context.window_manager, None)
    ops = _safe(lambda: wm.operators, None)
    out = []
    if ops is None:
        return out
    try:
        for op in ops:
            name = getattr(op, "bl_idname", None) or _safe(lambda: op[0], "")
            # Exclude this reporter itself: it is a modal operator but not a
            # scene operation, and Blender 2.79 lists it alongside real ones.
            if name and not str(name).startswith("BLENDVOICE_"):
                out.append(str(name))
    except Exception:
        pass
    return out


def build_status():
    ctx = _safe(lambda: bpy.context, None)
    window = _safe(lambda: ctx.window, None)
    screen = _safe(lambda: ctx.screen, None) or _safe(lambda: window.screen, None)
    prefs = _safe(lambda: ctx.user_preferences, None)
    areas = []
    if screen is not None:
        for area in screen.areas:
            areas.append(
                {
                    "type": area.type,
                    "x": int(area.x),
                    "y": int(area.y),
                    "width": int(area.width),
                    "height": int(area.height),
                }
            )
    selected = list(_safe(lambda: ctx.selected_objects, []) or [])
    active = _safe(lambda: ctx.active_object, None)
    view3d = None
    for area in _safe(lambda: screen.areas, []) or []:
        if area.type == "VIEW_3D":
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    r3d = _safe(lambda: space.region_3d, None)
                    view3d = {
                        "shading": _safe(lambda: space.viewport_shade, ""),
                        "perspective": _safe(lambda: r3d.view_perspective, ""),
                        "distance": round(float(_safe(lambda: r3d.view_distance, 0.0)), 3),
                        "pivot": _safe(lambda: space.pivot_point, ""),
                    }
                    try:
                        view3d["overlays"] = bool(space.show_manipulator or space.show_relationship_lines)
                    except Exception:
                        pass
                    break
    ops = _active_operators()
    props_context = ""  # which tab is open in the Properties editor (RENDER, MODIFIER, MATERIAL, ...)
    non_info = []
    for area in _safe(lambda: screen.areas, []) or []:
        if area.type == "PROPERTIES":
            for space in _safe(lambda: area.spaces, []) or []:
                if space.type == "PROPERTIES":
                    props_context = str(_safe(lambda: space.context, ""))
                    break
        if area.type != "INFO":
            non_info.append(area)
    maximized_area = ""
    if window is not None and len(non_info) == 1:
        a = non_info[0]
        try:
            if int(a.width) >= 0.85 * max(1, int(window.width)) and int(a.height) >= 0.70 * max(1, int(window.height)):
                maximized_area = str(a.type)
        except Exception:
            pass
    payload = {
        "schema": 1,
        "source": "blendvoice_helper",
        "pid": os.getpid(),
        "timestamp": round(time.time(), 3),
        "blender_version": _safe(lambda: bpy.app.version_string, ""),
        "properties_context": props_context,
        "maximized_area": maximized_area,
        "window_size": [int(_safe(lambda: window.width, 0)), int(_safe(lambda: window.height, 0))],
        "ui_scale_dpi": int(_safe(lambda: prefs.system.dpi, 0)),
        "filepath": _safe(lambda: bpy.data.filepath, ""),
        "is_dirty": bool(_safe(lambda: bpy.data.is_dirty, False)),
        "mode": _safe(lambda: ctx.mode, ""),
        "edit_selection": _edit_selection(active, _safe(lambda: ctx.mode, "")),
        "active_object": _object_info(active),
        "selected_count": len(selected),
        "selected_objects": [_object_info(o) for o in selected[:24]],
        "object_counts": _object_counts(),
        "scene_objects": _scene_objects(40),
        "operation_active": bool(ops),
        "active_operators": ops,
        "areas": areas,
        "view3d": view3d,
        "render_engine": _safe(lambda: ctx.scene.render.engine, ""),
        "frame": int(_safe(lambda: ctx.scene.frame_current, 0)),
        "cursor": [round(float(v), 4) for v in _safe(lambda: ctx.scene.cursor_location, [0.0, 0.0, 0.0])],
    }
    if active is not None and len(selected) == 1 and selected[0] == active:
        payload["single_selection"] = True
    else:
        payload["single_selection"] = False
    if os.environ.get("BLENDVOICE_HELPER_DEBUG"):
        dbg = []
        wm = _safe(lambda: bpy.context.window_manager, None)
        for op in _safe(lambda: wm.operators, []) or []:
            entry = {"attrs": [a for a in dir(op) if not a.startswith("_")]}
            for attr in ("bl_idname", "is_active", "is_invoke", "is_modal", "properties"):
                try:
                    entry[attr] = str(getattr(op, attr))
                except Exception as exc:
                    entry[attr] = "ERR " + str(exc)
            dbg.append(entry)
        payload["operators_debug"] = dbg
    return payload


def _object_counts():
    counts = {}
    for obj in _safe(lambda: bpy.data.objects, []) or []:
        counts[obj.type] = counts.get(obj.type, 0) + 1
    return counts


def _scene_objects(limit):
    out = []
    for obj in _safe(lambda: bpy.context.scene.objects, []) or []:
        if len(out) >= limit:
            break
        entry = {
            "name": obj.name,
            "type": obj.type,
            "selected": bool(_safe(lambda: obj.select, False)),
            "location": [round(v, 3) for v in _safe(lambda: obj.location, [])],
            "dimensions": [round(v, 3) for v in _safe(lambda: obj.dimensions, [])],
            "material_info": _material_info(obj),
            "modifiers": [m.type for m in _safe(lambda: obj.modifiers, [])],
        }
        if obj.type == "MESH":
            mesh = _safe(lambda: obj.data, None)
            if mesh is not None:
                entry["mesh"] = {
                    "verts": len(_safe(lambda: mesh.vertices, [])),
                    "edges": len(_safe(lambda: mesh.edges, [])),
                    "polys": len(_safe(lambda: mesh.polygons, [])),
                }
        out.append(entry)
    return out


def write_status(force=False):
    """Write status JSON atomically. Called only from the main thread."""
    global _last_write, _last_payload
    now = time.time()
    if not force and now - _last_write < 0.15:
        return
    _last_write = now
    try:
        payload = build_status()
        _last_payload = payload
        path = _status_path()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=True)
        os.replace(tmp, path)
    except Exception:
        # A reporter must never interrupt Blender; stay silent and retry later.
        pass


class BLENDVOICE_OT_watch(bpy.types.Operator):
    """Read-only status reporter (passes every event through to Blender)."""

    bl_idname = "blendvoice.watch"
    bl_label = "BlendVoice read-only status reporter"

    def invoke(self, context, event):
        write_status(force=True)
        self._timer = context.window_manager.event_timer_add(0.2, context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "TIMER":
            write_status()
        return {"PASS_THROUGH"}

    def cancel(self, context):
        try:
            context.window_manager.event_timer_remove(self._timer)
        except Exception:
            pass


def _start_watch():
    """Start (or restart after a file load) the read-only modal reporter."""
    try:
        if not hasattr(bpy.types, "BLENDVOICE_OT_watch"):
            register()
    except Exception:
        try:
            register()
        except Exception:
            pass
    try:
        bpy.ops.blendvoice.watch("INVOKE_DEFAULT")
    except Exception as exc:  # background mode has no window; reported only on launch console
        print("BlendVoice helper could not start:", exc)


@bpy.app.handlers.persistent
def _on_load_post(*args):
    """Blender 2.79 stops modal operators when another file is opened; a
    persistent load_post handler restarts the read-only reporter and writes a
    fresh status for the newly loaded file (never edits the file)."""
    try:
        write_status(force=True)
    except Exception:
        pass
    _start_watch()


def _install_load_handler():
    try:
        if _on_load_post not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_on_load_post)
        return True
    except Exception:
        return False


def register():
    bpy.utils.register_class(BLENDVOICE_OT_watch)


def unregister():
    bpy.utils.unregister_class(BLENDVOICE_OT_watch)


if __name__ == "__main__":
    register()
    _install_load_handler()
    _start_watch()
