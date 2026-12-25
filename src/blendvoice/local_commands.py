"""Small, closed grammar for fast Blender 2.79 commands. Never type user text."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .actions import validate_action
from .helper_status import viewport_center

HELP = ("Try 'add a cube', 'move it up 2', 'scale it by 2', 'rotate it around Z by 45', "
        "'what is selected?' or 'build a simple house'. Use Object Mode and let BlendVoice launch Blender.")
MESHES = {"cube": "Cube", "sphere": "UV Sphere", "uv sphere": "UV Sphere",
          "plane": "Plane", "cylinder": "Cylinder", "cone": "Cone", "torus": "Torus",
          "monkey": "Monkey", "ico sphere": "Ico Sphere"}
WORDS = "zero one two three four five six seven eight nine ten".split()
DIRECTIONS = {"up": "z", "down": "z", "left": "x", "right": "x"}


@dataclass(frozen=True)
class Command:
    kind: str
    axis: str = ""
    value: float = 0


def parse(text: str) -> Command | None:
    t = " ".join(text.lower().split()).strip(" .!?")
    t = re.sub(r"^(?:please |can you |could you )", "", t).removesuffix(" please")
    if t in {"help", "local commands", "what can you do"}:
        return Command("help")
    if t in {"what is selected", "what's selected", "what did i select"}:
        return Command("selection")
    m = re.fullmatch(r"(?:add|create|make|build|draw) (?:me )?(?:a |an )?(?:3d )?(.+)", t)
    if m:
        obj = m[1]
        if obj in MESHES or obj in {"house", "simple house"}:
            return Command(obj)
        return None
    t = " ".join(str(WORDS.index(w)) if w in WORDS else w for w in t.split())
    t = t.replace("minus ", "-").replace("negative ", "-")
    m = re.fullmatch(r"(move|scale|rotate) (?:it |the selection |the selected object )?"
                     r"(?:(?:on |along |around )?(?:the )?([xyz]|up|down|left|right)(?: axis)? )?"
                     r"(?:by )?(-?\d{1,3}(?:\.\d{1,3})?)(?: units?| degrees?| times)?", t)
    if not m:
        return None
    op, axis, amount = m.groups()
    if (not axis and op != "scale") or (axis in DIRECTIONS and op != "move"):
        return None
    n = float(amount)
    if not n or (n < 0 and (op == "scale" or axis in DIRECTIONS)):
        return None
    return Command(op, DIRECTIONS.get(axis, axis or ""), -n if axis in {"down", "left"} else n)


def sequence(*keys):
    return validate_action("sequence", {"keys": list(keys)})


def transform(cmd):
    key = {"move": "g", "scale": "s", "rotate": "r"}[cmd.kind]
    return sequence(key, *cmd.axis, *f"{cmd.value:g}", "return")


def run_local(agent, cmd):
    if cmd.kind == "help":
        return HELP
    launched = agent._window() is None
    message = agent._launch_or_focus()
    if agent._window() is None:
        raise ValueError(message)
    status = agent._fresh_status(1)
    if not status or not str(status.get("blender_version")).startswith("2.79"):
        raise ValueError("Local commands need the Blender 2.79 helper. Save your work, close Blender and let BlendVoice launch it.")

    def describe_selection():
        names = [o["name"] for o in status["selected_objects"]]
        return f'{status["mode"]} mode. Selected {status["selected_count"]} objects. ' + ", ".join(names)

    if cmd.kind == "selection" and not launched:
        return describe_selection()
    center = viewport_center(status)
    if not center or status.get("mode") != "OBJECT":
        raise ValueError("Open a 3D View in Object Mode and try again.")
    frame = agent._capture("local")

    def send(*actions):
        nonlocal status
        agent._raise_if_control()
        agent._execute_batch(list(actions), frame)
        if agent._completed_inputs != len(actions):
            raise ValueError("Input interrupted. Check Blender before continuing. " + " ".join(agent._batch_feedback[-1:]))
        status = agent._fresh_status(1, after_ts=agent._last_input_at)
        if not status or status.get("mode") != "OBJECT" or viewport_center(status) != center:
            raise ValueError("Lost the original 3D View or helper. Check Blender before continuing.")

    def selected():
        obj = status.get("active_object")
        if not obj or status.get("selected_count") != 1 or not obj.get("selected"):
            raise ValueError("Select exactly one active object first.")
        return obj

    def add(shape):
        previous = {o["name"] for o in status["scene_objects"]}
        count = status["object_counts"].get("MESH", 0)
        send(sequence("space"), validate_action("type", {"text": "Add " + MESHES[shape]}), sequence("return"))
        obj = selected()
        if (status["object_counts"].get("MESH", 0) != count + 1 or obj["type"] != "MESH"
                or obj["name"] in previous or (shape == "cube" and obj["mesh"]["verts"] != 8)):
            raise ValueError("Could not verify the new mesh. Check Blender before retrying.")
        return obj

    def check(obj, field, expected):
        current = selected()
        if current["name"] != obj["name"] or any(abs(a-b) > .001 for a,b in zip(current[field], expected, strict=True)):
            raise ValueError(f"Could not verify {field} for {obj['name']}. Check Blender.")

    send(validate_action("move", dict(x=center[0], y=center[1])), *([sequence("escape")] if launched else []))
    if cmd.kind == "selection":
        return describe_selection()
    if cmd.kind in MESHES:
        return f"Added {add(cmd.kind)['name']} at the 3D cursor."
    if cmd.kind in {"house", "simple house"}:
        # All parts are new objects. The startup cube stays inside the walls.
        origin = status["cursor"]
        parts = [
            ("walls", (2.4, 1.8, 1.3), (0, 0, 0), 0),
            ("roof", (1.65, 2.1, .14), (-1.35, 0, 2.1), -30),
            ("roof", (1.65, 2.1, .14), (1.35, 0, 2.1), 30),
            ("door", (.08, .4, .95), (2.4, 0, -.35), 0),
            ("window", (.09, .35, .4), (2.4, -1.1, .35), 0),
            ("window", (.09, .35, .4), (2.4, 1.1, .35), 0),
            ("chimney", (.25, .25, .85), (-1.6, 1, 2.35), 0),
        ]
        for i, (part, size, offset, angle) in enumerate(parts, 1):
            agent._set_state("running", f"Building {part} ({i}/{len(parts)})")
            obj = add("cube")
            check(obj, "location", origin)
            check(obj, "scale", [1]*3)
            check(obj, "rotation_deg", [0]*3)
            steps = [transform(Command(op, axis, val)) for op, values in (("scale", size), ("move", offset))
                     for axis, val in zip("xyz", values) if val]
            if angle:
                steps.append(transform(Command("rotate", "y", angle)))
            for step in steps:
                send(step)
                if selected()["name"] != obj["name"]:
                    raise ValueError("Selection changed. Stopped building.")
            check(obj, "scale", size)
            check(obj, "location", [a+b for a,b in zip(origin, offset)])
            check(obj, "rotation_deg", [0, angle, 0])
        return "Built a simple house with a pitched roof, door, two windows and chimney."
    obj = selected()
    field = {"move": "location", "rotate": "rotation_deg", "scale": "scale"}[cmd.kind]
    expected = list(obj[field])
    for axis in cmd.axis or "xyz":
        i = "xyz".index(axis)
        expected[i] = expected[i] * cmd.value if cmd.kind == "scale" else expected[i] + cmd.value
    send(transform(cmd))
    check(obj, field, expected)
    return f"{obj['name']} {field.replace('_', ' ')} is now {expected}."
