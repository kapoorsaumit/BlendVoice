"""Safety gate evaluated before every action.

Three outcomes:
  allow   - execute
  confirm - ask the user first (yes/no); execute only on yes
  block   - refused, with a reason the model sees next turn

The gate is independent from the foreground lock in input_ctl (which refuses
to send anything unless Blender is the foreground window). Together they
implement: confirm overwrite, quit/open with unsaved changes, delete
everything; never use terminal, install add-ons, or leave Blender through the
Windows key. Deleting files is impossible by construction: no action can
address the filesystem or a shell.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .actions import Action, flatten_sequence


@dataclass
class GateContext:
    helper: dict | None = None  # helper_status.read_status() payload, if fresh
    blender_running: bool = False
    helper_stale: bool = False
    session_created: frozenset[str] = frozenset()
    axis_constraint: bool = False  # pressing x/y/z after S/G/R is an axis lock, not Delete

    @property
    def mode(self) -> str:
        return str((self.helper or {}).get("mode", ""))

    @property
    def active_name(self) -> str:
        act = (self.helper or {}).get("active_object")
        if isinstance(act, dict) and act.get("name"):
            return str(act["name"])
        return ""

    @property
    def selected_object_names(self) -> list[str] | None:
        """Names of selected objects, or None when the helper cannot tell."""
        h = self.helper or {}
        if not h:
            return None
        if "selected_objects" in h and isinstance(h.get("selected_objects"), list):
            return [str(o.get("name")) for o in h["selected_objects"] if isinstance(o, dict) and o.get("name")]
        objs = h.get("scene_objects")
        if isinstance(objs, list):
            if any(isinstance(o, dict) and "selected" in o for o in objs):
                return [str(o.get("name")) for o in objs if isinstance(o, dict) and o.get("selected")]
        return None

    @property
    def is_dirty(self) -> bool | None:
        if self.helper is None:
            return None
        return bool(self.helper.get("is_dirty", False))

    @property
    def filepath(self) -> str:
        return str((self.helper or {}).get("filepath", "") or "")

    @property
    def total_objects(self) -> int | None:
        if self.helper is None:
            return None
        counts = self.helper.get("object_counts")
        if isinstance(counts, dict) and counts:
            return sum(int(v) for v in counts.values())
        objs = self.helper.get("scene_objects")
        return len(objs) if isinstance(objs, list) else None

    @property
    def selected_count(self) -> int | None:
        if self.helper is None:
            return None
        try:
            return int(self.helper.get("selected_count", 0))
        except Exception:
            return None


@dataclass
class Decision:
    kind: str  # allow | confirm | block
    reason: str = ""
    question: str = ""

    @property
    def allowed(self) -> bool:
        return self.kind == "allow"

    @property
    def needs_confirmation(self) -> bool:
        return self.kind == "confirm"

    @property
    def blocked(self) -> bool:
        return self.kind == "block"


ALLOW = Decision("allow")

# Typed text that would ask a system shell/terminal or Blender's add-on
# installer to do something. BlendVoice never types into other apps, so these
# are refused as a second line of defence.
_FORBIDDEN_TYPED = (
    "powershell",
    "cmd.exe",
    "command prompt",
    "regedit",
    "msconfig",
    "task manager",
    "windows terminal",
    "install add-on",
    "install addon",
    "addon_install",
    "install_addon",
    "uninstall addon",
    "reset to factory",
    "factory settings",
)
_CONFIRM_TYPED = (
    "delete all",
    "delete everything",
    "quit blender",
    "exit blender",
    "revert",
    "recover last session",
    "recover auto save",
)
_MODIFIERS = {"control", "shift", "option", "cmd", "rightcontrol", "rightshift", "rightoption", "rightcmd"}


def _combo(keys: list[str]) -> str:
    return "+".join(sorted(k for k in keys if k not in _MODIFIERS)) + "|" + "+".join(
        sorted(k for k in keys if k in _MODIFIERS)
    )


def _combo_parts(keys: list[str]) -> tuple[frozenset[str], frozenset[str]]:
    return (
        frozenset(k for k in keys if k not in _MODIFIERS),
        frozenset(k for k in keys if k in _MODIFIERS),
    )


def _fmt_combo(keys: list[str]) -> str:
    return "+".join(keys)


def _delete_gate(ctx: GateContext, label: str, targets: list[str] | None = None, edit: bool = False) -> Decision:
    """Ask before deleting anything the agent did not create this session; if
    the helper is missing/stale the target is unknown and any delete asks."""
    if ctx.helper is None or ctx.helper_stale:
        why = "the helper is missing or stale" if ctx.helper is not None else "the helper is unavailable"
        return Decision(
            "confirm",
            f"{label} may delete Blender data, but {why} so BlendVoice cannot tell whether it is something you created this session.",
            f"{label} may delete an existing object. {why.capitalize()}. Delete anyway?",
        )
    created = set(ctx.session_created or ())
    if edit or ctx.mode == "EDIT_MESH":
        active = ctx.active_name
        if active and active in created:
            return ALLOW
        who = active or "the active object"
        return Decision(
            "confirm",
            f"{label} in Edit Mode would delete geometry of {who}, which BlendVoice did not create this session.",
            f"{label} will delete selected geometry of '{who}' (not created this session). Delete anyway?",
        )
    if targets is None:
        targets = ctx.selected_object_names
    if targets is None:
        return Decision(
            "confirm",
            f"{label}: the helper does not say which object(s) are selected, so BlendVoice cannot tell whether they were created this session.",
            f"{label} may delete an object BlendVoice did not create this session. Delete anyway?",
        )
    if not targets:
        return ALLOW  # nothing selected: Delete/X does not remove anything
    foreign = [n for n in targets if n not in created]
    if not foreign:
        return ALLOW
    return Decision(
        "confirm",
        f"{label} would delete {', '.join(foreign)} which BlendVoice did not create this session.",
        f"{label} will delete: {', '.join(foreign)}. This was not created by BlendVoice in this session. Delete anyway?",
    )


def _typed_delete_gate(ctx: GateContext, text: str) -> Decision:
    # Operator search "Delete"/"Remove"/"Erase" deletes the current selection.
    if ctx.mode == "EDIT_MESH":
        return _delete_gate(ctx, "Typed search '" + text.strip() + "'", edit=True)
    return _delete_gate(ctx, "Typed search '" + text.strip() + "'")


def check_hotkey(keys: list[str], ctx: GateContext) -> Decision:
    mains, mods = _combo_parts(keys)
    label = _fmt_combo(keys)
    if "cmd" in mods or "cmd" in mains or "rightcmd" in mods or "rightcmd" in mains:
        return Decision("block", f"{label}: Windows-key shortcuts can leave Blender or open system dialogs; use Blender's own menus instead.")
    if mains == {"tab"} and "option" in mods:
        return Decision("block", f"{label} would switch to another application; BlendVoice stays in Blender.")
    if mains == {"escape"} and ("control" in mods or "option" in mods):
        return Decision("block", f"{label} opens the Windows lock/security screen; not allowed.")
    if mains == {"delete"} and "control" in mods and "option" in mods:
        return Decision("block", f"{label} is a system key combination; not allowed.")
    if mains == {"q"} and "control" in mods:
        return Decision("confirm", f"{label} quits Blender.", "Quit Blender? Unsaved changes will be lost.")
    if mains == {"f4"} and "shift" in mods:
        return Decision("block", f"{label} opens Blender's Python Console; BlendVoice edits only through the visible UI, never a console.")
    if mains == {"f4"} and "option" in mods:
        return Decision("confirm", f"{label} closes the Blender window.", "Close Blender? Unsaved changes will be lost.")
    if mains == {"p"} and ("option" in mods or "alt" in mods):
        return Decision("block", f"{label} runs a script in the Text Editor; BlendVoice never runs text scripts.")
    if mains == {"n"} and "control" in mods and ctx.mode == "EDIT_MESH":
        # In mesh Edit Mode (confirmed by the helper) Ctrl+N is Mesh > Normals >
        # Recalculate Outside; it does not open a file.
        return ALLOW
    if mains in ({"o"}, {"n"}) and "control" in mods:
        if ctx.is_dirty is False:
            return ALLOW
        detail = "The current scene has unsaved changes." if ctx.is_dirty else "Cannot confirm the current scene is saved (helper unavailable)."
        return Decision(
            "confirm",
            f"{label}: {detail}",
            f"{detail} Open/create another file anyway? (Say no and save first to keep your work.)",
        )
    if mains == {"s"} and "control" in mods and "shift" in mods:
        return Decision(
            "confirm",
            f"{label} (Save As) can overwrite an existing .blend file.",
            "Save As may overwrite an existing .blend file. Continue?",
        )
    if mains == {"s"} and "control" in mods and "shift" not in mods:
        path = ctx.filepath
        if path and os.path.exists(path):
            return Decision(
                "confirm",
                f"{label} would overwrite the existing file {path}.",
                f"Overwrite the existing file?\n{path}",
            )
    return ALLOW


def check_key(key: str, ctx: GateContext) -> Decision:
    if key in ("cmd", "rightcmd"):
        return Decision("block", "The Windows key can open the Start menu or system dialogs; not allowed.")
    if key == "x" and ctx.axis_constraint:
        return ALLOW  # S X 2 / G X / R X: axis constraint, not delete
    if key in ("x", "forwarddelete"):
        label = "X" if key == "x" else "Delete"
        return _delete_gate(ctx, label)
    return ALLOW


def check_type(text: str, ctx: GateContext) -> Decision:
    low = " ".join(text.lower().split())
    for token in _FORBIDDEN_TYPED:
        if token in low:
            return Decision("block", f"Typed text asks for {token!r}: BlendVoice never uses a terminal, system tools, factory reset or add-on installation.")
    if re.search(r"\b(python console|interactive console|run script|run script \(text\)|run script in console)\b", low) or low.strip(" .!?") == "console":
        return Decision("block", "Typed text opens the Python Console or runs a text script; BlendVoice edits only through the visible mouse and keyboard, never scripts or a console.")
    if re.search(r"\b(delete|remove|erase)\b", low):
        return _typed_delete_gate(ctx, text)
    for token in _CONFIRM_TYPED:
        if token in low:
            return Decision(
                "confirm",
                f"Typed text {token!r} may discard scene data or close Blender.",
                f"The action types {token!r} into Blender's operator search, which may discard work or quit. Continue?",
            )
    # Menu/operator-search commands that create/open/quit files or Save As.
    for token, why in (
        ("new", "starts a new file/replaces the scene"),
        ("open", "opens another file/replaces the scene"),
        ("quit", "quits Blender"),
        ("save as", "can overwrite an existing .blend file"),
    ):
        if re.search(r"\b" + re.escape(token) + r"\b", low):
            return Decision(
                "confirm",
                f"Typed text {token!r} {why}.",
                f"The action types {token!r} into Blender's menu/search, which {why}. Continue?",
            )
    return ALLOW


def check_action(action: Action, ctx: GateContext) -> Decision:
    name = action.name
    if name in ("launch_blender", "focus", "move", "click", "double_click", "right_click", "drag", "scroll", "look", "say"):
        return ALLOW
    if name == "key":
        return check_key(action.args.get("key", ""), ctx)
    if name == "hotkey":
        return check_hotkey(list(action.args.get("keys", [])), ctx)
    if name == "type":
        return check_type(str(action.args.get("text", "")), ctx)
    if name == "sequence":
        axis_pending = False
        for sub in flatten_sequence(action):
            if sub.name == "key":
                k = str(sub.args.get("key", "")).lower()
                if k in ("s", "g", "r"):
                    axis_pending = True
                    continue
                if axis_pending and k in ("x", "y", "z"):
                    axis_pending = False
                    ctx_axis = GateContext(
                        helper=ctx.helper, blender_running=ctx.blender_running, helper_stale=ctx.helper_stale,
                        session_created=ctx.session_created, axis_constraint=True,
                    )
                    d = check_action(sub, ctx_axis)
                    if d.kind != "allow":
                        return d
                    continue
                axis_pending = False
            else:
                axis_pending = False
            d = check_action(sub, ctx)
            if d.kind != "allow":
                return d
        return ALLOW
    if name == "wait_until_changed":
        return ALLOW
    if name in ("ask", "done"):
        return ALLOW
    return Decision("block", f"Unknown action {name!r}")


def check_batch(actions: list[Action], ctx: GateContext) -> list[tuple[Action, Decision]]:
    """Decisions for a batch. Stops at the first block/confirm so nothing
    after an unconfirmed risky step is executed blind."""
    out: list[tuple[Action, Decision]] = []
    for action in actions:
        d = check_action(action, ctx)
        out.append((action, d))
        if d.kind != "allow":
            break
    return out
