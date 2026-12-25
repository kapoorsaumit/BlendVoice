"""Skill files: concise Blender 2.79 know-how loaded only when relevant.

Each ``skills/*.md`` starts with a small front matter block:

    ---
    name: house
    summary: one line
    when: house, home, roof, ...
    ---
    body...

``select`` scores skills by keyword overlap with the user's request and the
model's latest notes, then includes only the best few within a character
budget. Nothing is embedded in every prompt, which keeps per-turn cost low.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import SKILLS_DIR


@dataclass
class Skill:
    name: str
    summary: str
    when: list[str]
    body: str
    path: str = ""
    order: int = 0

    def render(self) -> str:
        return f"## Skill: {self.name}\n\n{self.body.strip()}"


def parse_skill(text: str, path: str = "", order: int = 0) -> Skill:
    name = Path(path).stem if path else "skill"
    summary = ""
    when: list[str] = []
    body = text
    m = re.match(r"^\s*---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if m:
        front, body = m.group(1), m.group(2)
        for line in front.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if key == "name":
                name = value
            elif key == "summary":
                summary = value
            elif key == "when":
                when = [w.strip().lower() for w in value.split(",") if w.strip()]
    return Skill(name=name, summary=summary, when=when, body=body.strip(), path=path, order=order)


def load_skills(directory: str | Path | None = None) -> list[Skill]:
    root = Path(directory) if directory else SKILLS_DIR
    skills: list[Skill] = []
    if not root.is_dir():
        return skills
    for idx, p in enumerate(sorted(root.glob("*.md"))):
        try:
            skills.append(parse_skill(p.read_text(encoding="utf-8"), str(p), idx))
        except Exception:
            continue
    return skills


def _phrase_hits(phrase: str, haystack: str) -> int:
    phrase = phrase.lower().strip()
    if not phrase:
        return 0
    if " " in phrase or "-" in phrase:
        return haystack.count(phrase)
    return len(re.findall(r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])", haystack))


def score_skill(skill: Skill, haystack: str) -> int:
    score = 0
    for kw in skill.when:
        hits = _phrase_hits(kw, haystack)
        if hits:
            # Multi-word phrases and longer keywords are more specific.
            score += min(hits, 3) * (3 if (" " in kw or "-" in kw) else 2 if len(kw) >= 5 else 1)
    return score


def select_skills(
    task_text: str,
    recent_text: str = "",
    skills: list[Skill] | None = None,
    max_skills: int = 3,
    budget_chars: int = 15000,
    force: list[str] | None = None,
) -> list[Skill]:
    """Pick relevant skills. Task text counts double; recent model notes and
    say/ask text count once."""
    skills = skills if skills is not None else load_skills()
    task = (task_text or "").lower()
    recent = (recent_text or "").lower()
    task_scores = {id(s): score_skill(s, task) for s in skills}
    ctx_scores = {id(s): score_skill(s, recent) for s in skills}
    has_task_hits = any(task_scores.values())
    scored: list[tuple[int, Skill]] = []
    for s in skills:
        if has_task_hits:
            # Current request dominates; session context only breaks ties or
            # fills the remaining slot (it must not lock in previous skills).
            sc = 10 * task_scores[id(s)] + ctx_scores[id(s)]
        else:
            # Relative/follow-up request ("a bit less"): use session context.
            sc = ctx_scores[id(s)]
        if sc > 0:
            scored.append((sc, s))
    def name_hit(sk: Skill) -> bool:
        tokens = [t for t in re.split(r"[-_ ]+", sk.name.lower()) if len(t) >= 3]
        return any(
            re.search(r"(?<![a-z0-9])" + re.escape(t.rstrip("s")) + r"s?(?![a-z0-9])", task) for t in tokens
        )

    # Higher score first; on ties prefer the skill whose own name matches the task
    # (e.g. "star" -> stars-gears rather than a generic skill that mentions stars).
    scored.sort(key=lambda t: (-t[0], not name_hit(t[1]), t[1].order))
    chosen: list[Skill] = []
    forced = set(force or [])
    if forced:
        for s in skills:
            if s.name in forced or Path(s.path).stem in forced:
                chosen.append(s)
    used = sum(len(s.render()) for s in chosen)
    for sc, s in scored:
        if len(chosen) >= max_skills:
            break
        if s in chosen:
            continue
        size = len(s.render())
        # The first (best) skill is always included; further skills only while the
        # character budget allows, which keeps the per-turn prompt small.
        if chosen and used + size > budget_chars:
            continue
        chosen.append(s)
        used += size
    return chosen


def index_text(skills: list[Skill]) -> str:
    return "\n".join(f"- {s.name}: {s.summary}" for s in skills)
