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
from dataclasses import dataclass

from .actions import Action, flatten_sequence


@dataclass
class GateContext:
    helper: dict | None = None  # helper_status.read_status() payload, if fresh
    blender_running: bool = False

    @property
    def mode(self) -> str:
        return str((self.helper or {}).get("mode", ""))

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
    if mains == {"f4"} and "option" in mods:
        return Decision("confirm", f"{label} closes the Blender window.", "Close Blender? Unsaved changes will be lost.")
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
    if key in ("x", "forwarddelete") and ctx.mode == "OBJECT":
        total = ctx.total_objects
        selected = ctx.selected_count
        if total is not None and selected is not None:
            if selected > 0 and selected >= total:
                return Decision(
                    "confirm",
                    f"Delete key in Object Mode with all {selected} scene object(s) selected could remove everything.",
                    f"This deletes all {selected} objects in the scene. Delete everything?",
                )
        else:
            return Decision(
                "confirm",
                "Delete key in Object Mode, but the helper is unavailable so BlendVoice cannot tell whether everything is selected.",
                "Delete the selected object(s)? BlendVoice cannot confirm what is selected.",
            )
    return ALLOW


def check_type(text: str, ctx: GateContext) -> Decision:
    low = " ".join(text.lower().split())
    for token in _FORBIDDEN_TYPED:
        if token in low:
            return Decision("block", f"Typed text asks for {token!r}: BlendVoice never uses a terminal, system tools, factory reset or add-on installation.")
    for token in _CONFIRM_TYPED:
        if token in low:
            return Decision(
                "confirm",
                f"Typed text {token!r} may discard scene data or close Blender.",
                f"The action types {token!r} into Blender's operator search, which may discard work or quit. Continue?",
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
        for sub in flatten_sequence(action):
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
