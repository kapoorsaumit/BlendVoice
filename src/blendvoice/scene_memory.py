"""Saved, versioned scene edits. Only BlendVoice's own verified outputs are eligible."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3
import time

COLORS = dict(blue="#275eac", red="#ab3020", green="#266946", white="#efeae0",
              black="#25242a", yellow="#e9ad3e", grey="#767b81", gray="#767b81",
              brown="#753e24", purple="#784898", orange="#db6827", pink="#dd8396")
NOUN = r"(roof|house|cottage|castle|tower|tree|pine|bridge|lamp|windmill|fence|palm|rock|flower|door|boy|mother)"
ALIAS = {"cottage":"house"}


def edit_for(text):
    t = re.sub(r"^(?:please |actually[, ]+|in (?:the |my )?last scene[, ]+)+","",text.lower().strip(" .!?"))
    t = re.sub(r" (?:in|to|from) (?:the |my )?(?:last |previous )?scene$", "", t)
    m = re.fullmatch(r"(?:turn|make|change|paint|color|colour|recolor) (?:all |the )?"+NOUN+
                     r"s? (?:to )?([a-z]+|#[0-9a-f]{6})",t)
    if m and (m[2] in COLORS or m[2].startswith("#")):
        return {"op":"color","target":ALIAS.get(m[1],m[1]),"value":COLORS.get(m[2],m[2])}
    m = re.fullmatch(r"move (?:the )?"+NOUN+r" (left|right|up|down|forward|back)(?: by)? (\d+(?:\.\d+)?)(?: meters?| units?)?",t)
    if m and 0<float(m[3])<=15:
        i = ["right","left","back","forward","up","down"].index(m[2])
        return {"op":"move","target":ALIAS.get(m[1],m[1]),"axis":i//2,"value":float(m[3])*(-1 if i%2 else 1)}
    m = re.fullmatch(r"(?:add|place|put) (?:one |a |another |an )?"+NOUN+
                     r"(?: (?:on |to )?(?:the )?(left|right|front|back))?",t)
    if m and m[1] not in ("roof","door"):
        return {"op":"add","target":ALIAS.get(m[1],m[1]),"side":m[2] or "right"}
    return None


def connect(base):
    base.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(base/"history.sqlite")
    db.execute("CREATE TABLE IF NOT EXISTS scenes (folder TEXT PRIMARY KEY, created REAL, engine TEXT, parent TEXT, summary TEXT)")
    return db


def remember(base,folder,engine,parent,summary):
    db=connect(base)
    try:
        with db:
            db.execute("INSERT INTO scenes VALUES (?,?,?,?,?)",
                       (folder.name,time.time(),engine,parent.name if parent else None,summary))
    finally:
        db.close()


def latest(base, preferred=None):
    if not (base/"history.sqlite").exists():
        return None
    db=connect(base)
    try:
        rows=db.execute("SELECT folder,engine FROM scenes ORDER BY created DESC").fetchall()
    finally:
        db.close()
    for name,engine in rows:
        folder=(base/name).resolve()
        if folder.parent!=base.resolve() or (preferred and folder!=preferred.resolve()):
            continue
        if engine not in ("modern","legacy") or not all((folder/f).is_file() for f in ("scene.blend","verified.json","plan.json")):
            continue
        plan=json.loads((folder/"plan.json").read_text())
        if plan["terrain"]!="reference":
            return folder,engine,plan
    return None


def revise(plan,edit,validate):
    plan=validate(plan)
    items=plan["items"]
    target=edit["target"]
    if edit["op"]=="add":
        if len(items)>=48:
            raise ValueError("The 48 group scene limit was reached.")
        sign=-1 if edit["side"]=="left" else 1
        axis=0 if edit["side"] in ("left","right") else 1
        if edit["side"]=="front":
            sign=-1
        scale=.68 if target in ("house","castle","windmill","tower") else 1
        offset=plan["width"]*.32
        candidates=[(sign*offset,y) if axis==0 else (y,sign*offset*.6) for y in (0,-1.2,1.5,-2,2.5)]
        def clearance(p):
            return min((o[1]-p[0])**2+(o[2]-p[1])**2 for o in items)
        x,y=max(candidates,key=clearance)
        items.append([target,x,y,0,scale,scale,scale,0,"#68864e" if target in ("pine","tree","palm") else "#b58762"])
    elif target not in ("roof","door"):
        match=[o for o in items if o[0]==target]
        if not match:
            raise ValueError("No "+target+" in the saved scene.")
        if edit["op"]=="move":
            if len(match)!=1:
                raise ValueError("Select a unique group. Several "+target+" groups exist.")
            match[0][1+edit["axis"]]+=edit["value"]
        else:
            for obj in match:
                obj[8]=edit["value"]
    elif edit["op"]!="color":
        raise ValueError("Move the whole house or recolor its roof or door.")
    return validate(plan)
