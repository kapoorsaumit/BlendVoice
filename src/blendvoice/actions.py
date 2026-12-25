"""Action schema, JSONL parsing and validation.

The model answers every turn with a short batch of actions, one JSON object
per line:

    {"action": "click", "x": 520, "y": 470}
    {"action": "key", "key": "escape"}
    {"action": "look"}

Supported actions: launch_blender, focus, move, click, double_click,
right_click, drag, scroll, key, hotkey, type, sequence, wait_until_changed,
look, say, ask, done. ``sequence`` is a keyboard-only batch (key presses and
hotkeys) so a recipe such as G Z 1 Return is one action that Stop can still
interrupt between keystrokes. No action can open a terminal, run code, type
into another app, or touch the filesystem.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .input_ctl import MODIFIER_KEYS, normalize_key

MAX_BATCH = 12
MAX_TYPE_CHARS = 300
MAX_SEQUENCE_ITEMS = 40

ACTION_NAMES = {
    "launch_blender",
    "focus",
    "move",
    "click",
    "double_click",
    "right_click",
    "drag",
    "scroll",
    "key",
    "hotkey",
    "type",
    "sequence",
    "wait_until_changed",
    "look",
    "say",
    "ask",
    "done",
}
TERMINAL_ACTIONS = {"ask", "done"}
EDIT_ACTIONS = {"click", "double_click", "right_click", "drag", "scroll", "key", "hotkey", "type", "sequence"}


class ActionParseError(ValueError):
    def __init__(self, message: str, details: list[str] | None = None):
        super().__init__(message)
        self.details = details or []


@dataclass
class Action:
    name: str
    args: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        d = {"action": self.name}
        d.update({k: v for k, v in self.args.items() if v is not None})
        return json.dumps(d, ensure_ascii=False, separators=(",", ":"))

    def brief(self) -> str:
        if self.name in ("say", "ask", "look", "done"):
            text = str(self.args.get("text") or self.args.get("note") or self.args.get("summary") or "")
            text = " ".join(text.split())
            return f"{self.name}: {text[:90]}" + ("..." if len(text) > 90 else "")
        if self.name == "type":
            text = " ".join(str(self.args.get("text", "")).split())
            return f"type: {text[:60]!r}" + ("..." if len(text) > 60 else "")
        bits = ", ".join(f"{k}={v}" for k, v in self.args.items())
        return f"{self.name}({bits})" if bits else self.name


@dataclass
class ParsedBatch:
    actions: list[Action]
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    raw_text: str = ""
    had_json: bool = False

    def describe(self) -> str:
        return "\n".join(a.brief() for a in self.actions)


def _num(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number 0..1000")
    v = float(value)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(f"{name} must be finite")
    if v < low or v > high:
        raise ValueError(
            f"{name}={v:g} is outside the 0..1000 grid; coordinates are NOT image pixels. "
            "Use grid_x = pixel_x/image_width*1000 and grid_y = pixel_y/image_height*1000 from the screenshot."
        )
    return v


def _int(value: Any, name: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{name} must be an integer")
        value = int(value)
    if not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return max(low, min(high, value))


def _text(value: Any, name: str, max_len: int = 600) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be text")
    value = value.strip()
    if not value:
        raise ValueError(f"{name} must not be empty")
    if len(value) > max_len:
        raise ValueError(f"{name} is too long ({len(value)} > {max_len})")
    if "\x00" in value:
        raise ValueError(f"{name} contains NUL")
    return value


def _keys_list(value: Any) -> list[str]:
    if isinstance(value, str):
        parts = [p for p in value.replace(" ", "").split("+") if p]
    elif isinstance(value, (list, tuple)):
        parts = [str(p) for p in value if str(p).strip()]
    else:
        raise ValueError("keys must be a list like ['control', 'z']")
    if not parts:
        raise ValueError("keys must not be empty")
    return [normalize_key(p) for p in parts]


def _hotkey_args(value: Any) -> list[str]:
    keys = _keys_list(value)
    if len(keys) > 4:
        raise ValueError("a hotkey has at most 4 keys")
    if not any(k not in MODIFIER_KEYS for k in keys):
        raise ValueError("a hotkey needs at least one non-modifier key")
    # Drop duplicate modifiers but keep the order of the rest.
    seen: list[str] = []
    for k in keys:
        if k not in seen:
            seen.append(k)
    return seen


_CLICK_MODIFIERS = {"shift", "control", "option"}


def _modifier_list(value: Any) -> list[str]:
    """Optional held modifiers for click/drag: ["shift"] or "control"."""
    if value in (None, "", []):
        return []
    if isinstance(value, str):
        raw = [p for p in value.replace(" ", "").split("+") if p]
    elif isinstance(value, (list, tuple)):
        raw = [str(p) for p in value if str(p).strip()]
    else:
        raise ValueError("modifiers must be a list like ['shift']")
    mods: list[str] = []
    for m in raw:
        name = normalize_key(m)
        if name not in _CLICK_MODIFIERS:
            raise ValueError("click/drag modifiers may only be shift, control or option")
        if name not in mods:
            mods.append(name)
    if len(mods) > 2:
        raise ValueError("at most 2 modifiers")
    return mods


def _sequence_items(value: Any) -> list[Any]:
    if isinstance(value, str):
        # "g z 1 return": whitespace separated key names.
        raw_items: list[Any] = value.split()
    elif isinstance(value, (list, tuple)):
        raw_items = list(value)
    else:
        raise ValueError("sequence.keys must be a list")
    if not raw_items:
        raise ValueError("sequence is empty")
    if len(raw_items) > MAX_SEQUENCE_ITEMS:
        raise ValueError(f"sequence too long ({len(raw_items)} > {MAX_SEQUENCE_ITEMS})")
    out: list[Any] = []
    for item in raw_items:
        if isinstance(item, str):
            out.append({"key": normalize_key(item)})
        elif isinstance(item, (list, tuple)):
            out.append({"hotkey": _hotkey_args(item)})
        elif isinstance(item, dict) and "hotkey" in item:
            out.append({"hotkey": _hotkey_args(item["hotkey"])})
        elif isinstance(item, dict) and "key" in item:
            out.append({"key": normalize_key(item["key"])})
        else:
            raise ValueError("sequence items must be key names or {'hotkey': [...]} entries")
    return out


def validate_action(name: str, raw: dict[str, Any]) -> Action:
    if name not in ACTION_NAMES:
        raise ValueError(f"unknown action {name!r}; allowed: {', '.join(sorted(ACTION_NAMES))}")
    a = raw.get("args") if isinstance(raw.get("args"), dict) else raw
    if name in ("launch_blender", "focus", "look"):
        if name == "look" and a.get("note"):
            return Action(name, {"note": _text(a.get("note"), "note", 300)})
        return Action(name, {})
    if name == "move":
        return Action(name, {"x": _num(a.get("x"), "x", 0, 1000), "y": _num(a.get("y"), "y", 0, 1000)})
    if name in ("click", "double_click", "right_click"):
        args = {"x": _num(a.get("x"), "x", 0, 1000), "y": _num(a.get("y"), "y", 0, 1000)}
        if name == "click":
            button = str(a.get("button", "left")).lower()
            if button not in ("left", "right", "middle"):
                raise ValueError("click button must be left, right or middle")
            args["button"] = button
        mods = _modifier_list(a.get("modifiers", a.get("modifier")))
        if mods:
            args["modifiers"] = mods
        return Action(name, args)
    if name == "drag":
        x1 = _num(a.get("x1", a.get("x")), "x1", 0, 1000)
        y1 = _num(a.get("y1", a.get("y")), "y1", 0, 1000)
        x2 = _num(a.get("x2"), "x2", 0, 1000)
        y2 = _num(a.get("y2"), "y2", 0, 1000)
        dur = _int(a.get("duration_ms", 450), "duration_ms", 100, 3000)
        button = str(a.get("button", "left")).lower()
        if button not in ("left", "right", "middle"):
            raise ValueError("drag button must be left, right or middle")
        args = {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "duration_ms": dur}
        if button != "left":
            args["button"] = button
        mods = _modifier_list(a.get("modifiers", a.get("modifier")))
        if mods:
            args["modifiers"] = mods
        return Action(name, args)
    if name == "scroll":
        args = {
            "x": _num(a.get("x"), "x", 0, 1000),
            "y": _num(a.get("y"), "y", 0, 1000),
            "dy": _int(a.get("dy", 0), "dy", -30, 30),
            "dx": _int(a.get("dx", 0), "dx", -30, 30),
        }
        if args["dy"] == 0 and args["dx"] == 0:
            raise ValueError("scroll needs a non-zero dy or dx")
        return Action(name, args)
    if name == "key":
        key = normalize_key(str(a.get("key", "")))
        repeat = _int(a.get("repeat", 1), "repeat", 1, 12)
        hold = _int(a.get("hold_ms", 35), "hold_ms", 10, 400)
        return Action(name, {"key": key, "repeat": repeat, "hold_ms": hold})
    if name == "hotkey":
        keys = _hotkey_args(a.get("keys", a.get("key")))
        hold = _int(a.get("hold_ms", 40), "hold_ms", 10, 400)
        return Action(name, {"keys": keys, "hold_ms": hold})
    if name == "type":
        text = a.get("text")
        if not isinstance(text, str) or not text:
            raise ValueError("type needs non-empty text")
        if "\n" in text or "\r" in text:
            raise ValueError("type text must be a single line; use key 'return' for Return")
        if len(text) > MAX_TYPE_CHARS:
            raise ValueError(f"type text too long ({len(text)} > {MAX_TYPE_CHARS})")
        if any(ord(c) < 32 for c in text):
            raise ValueError("type text contains control characters")
        return Action(name, {"text": text})
    if name == "sequence":
        items = _sequence_items(a.get("keys", a.get("items")))
        return Action(name, {"keys": items})
    if name == "wait_until_changed":
        timeout = _int(a.get("timeout_ms", 5000), "timeout_ms", 400, 30000)
        settle = _int(a.get("settle_ms", 220), "settle_ms", 50, 3000)
        return Action(name, {"timeout_ms": timeout, "settle_ms": settle})
    if name == "say":
        return Action(name, {"text": _text(a.get("text"), "text", 500)})
    if name == "ask":
        return Action(name, {"text": _text(a.get("text"), "text", 300)})
    if name == "done":
        summary = a.get("summary", a.get("text", "Done."))
        # A long but valid summary must never fail the batch (live run: a 602-char
        # summary was rejected by the old 600-char limit on the final turn). Accept
        # up to 4000 chars and clip gently instead of erroring.
        summary = _text(summary, "summary", 4000)
        if len(summary) > 1200:
            summary = summary[:1197].rstrip() + "..."
        return Action(name, {"summary": summary})
    raise ValueError(f"unhandled action {name!r}")  # pragma: no cover


import re

_SPECIAL_TOKEN_RE = re.compile(r"<[\uff5c|][^<>]*>")


def sanitize_model_text(text: str) -> str:
    """Strip leaked special/tool-call tokens from a model reply.

    DeepSeek gateways occasionally leak internal markup such as
    ``<｜DSML｜ calls>`` into the content text. Those spans are not JSON
    actions; remove them so the JSON that follows can be parsed.
    """
    text = _SPECIAL_TOKEN_RE.sub("", text or "")
    return text.strip()


def _json_objects(text: str) -> list[Any]:
    """Extract JSON values from model text: whole text, fenced blocks, lines,
    or objects embedded in prose (balanced braces, string-aware)."""
    found: list[Any] = []
    stripped = text.strip()
    if not stripped:
        return found
    # 1. Whole payload as JSON (object, list, or JSONL array).
    try:
        whole = json.loads(stripped)
        if isinstance(whole, list):
            return list(whole)
        if isinstance(whole, dict):
            if isinstance(whole.get("actions"), list):
                return list(whole["actions"])
            return [whole]
    except Exception:
        pass
    # 2. Balanced-brace scan.
    i = 0
    n = len(stripped)
    while i < n:
        ch = stripped[i]
        if ch != "{":
            i += 1
            continue
        depth = 0
        in_str = False
        esc = False
        j = i
        end = -1
        while j < n:
            c = stripped[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        end = j
                        break
            j += 1
        if end == -1:
            break
        chunk = stripped[i : end + 1]
        try:
            obj = json.loads(chunk)
        except Exception:
            i += 1
            continue
        if isinstance(obj, dict):
            found.append(obj)
            i = end + 1
        else:
            i += 1
    return found


def parse_actions(text: str, max_batch: int = MAX_BATCH) -> ParsedBatch:
    """Parse and validate one model reply into a batch of actions."""
    batch = ParsedBatch(actions=[], raw_text=text or "")
    objs = _json_objects(text or "")
    batch.had_json = bool(objs)
    if not objs:
        batch.errors.append("No JSON action found. Reply with one JSON object per line, e.g. {\"action\": \"look\"}.")
        return batch
    terminal_seen = False
    for idx, obj in enumerate(objs):
        if not isinstance(obj, dict):
            batch.errors.append(f"item {idx + 1}: not a JSON object")
            continue
        raw_name = obj.get("action", obj.get("name", obj.get("tool")))
        if raw_name is None and len(obj) == 1:
            # Tolerate common shorthand forms the model sometimes emits:
            # {"look": {}}, {"click": {"x": 1, "y": 2}}, {"key": "escape"}.
            (only_key, only_val), = obj.items()
            cand = str(only_key).strip().lower().replace("-", "_").replace(" ", "_")
            if cand in ACTION_NAMES:
                if isinstance(only_val, dict):
                    obj = {**only_val, "action": cand}
                elif only_val is None or only_val == "":
                    obj = {"action": cand}
                else:
                    arg = "text" if cand in ("type", "say", "ask") else "key" if cand == "key" else "name"
                    obj = {"action": cand, arg: only_val}
                raw_name = cand
        if raw_name is None:
            batch.errors.append(
                f'item {idx + 1}: missing "action" field — every line must be a JSON object like {{"action": "look"}}'
            )
            continue
        name = str(raw_name).strip().lower().replace("-", "_").replace(" ", "_")
        try:
            action = validate_action(name, obj)
        except Exception as exc:
            batch.errors.append(f"{name}: {exc}")
            continue
        if terminal_seen:
            batch.warnings.append(f"ignored {name} after {batch.actions[-1].name}; the batch ends there")
            continue
        if len(batch.actions) >= max_batch:
            batch.warnings.append(f"batch longer than {max_batch} actions; extra actions dropped")
            continue
        batch.actions.append(action)
        if name in TERMINAL_ACTIONS:
            terminal_seen = True
    return batch


def flatten_sequence(action: Action) -> list[Action]:
    """Expand a ``sequence`` action into key/hotkey actions."""
    out: list[Action] = []
    for item in action.args.get("keys", []):
        if "hotkey" in item:
            out.append(Action("hotkey", {"keys": list(item["hotkey"]), "hold_ms": 35}))
        elif "key" in item:
            out.append(Action("key", {"key": item["key"], "repeat": 1, "hold_ms": 30}))
    return out
