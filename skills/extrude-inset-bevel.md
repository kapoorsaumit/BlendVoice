---
name: extrude-inset-bevel
summary: Extrude, inset and bevel meshes in Blender 2.79 to give them thickness and rounded edges.
when: extrude, inset, bevel, thickness, solidify, 3d shape, raised, depth, rounded, chamfer, gear, star, rim, wall thickness
---

# Extrude, inset, bevel (Blender 2.79, Edit Mode)

Work on the selected mesh in Edit Mode (`key tab`). Select the faces/edges to
change (`key 3` for faces, `right_click` them in the viewport, or select
everything by the helper `EDIT SELECTION` count rule: NONE selected -> `key a`
once; SOME selected -> `key a` twice; ALL selected -> already done. Alt+A in
2.79 is Play Animation, never deselect).

## Extrude (adds depth)
- For a filled region (after `key f`, or any face): `key e`, then the distance,
  `return` — `e`, `0`, `.`, `3`, `return` lifts a 0.3-unit thick solid along +Z
  (verified in real 2.79).
- AXIS QUIRK (verified real 2.79 on this machine): the axis letters pressed
  right after `e` can go to the WRONG axis. On a filled face, `e z 0 . 5` moved
  the extrusion sideways along X (dims +X) and `e y 0 . 5` along Y; only
  `e 0 . 5` (no axis) went up along Z. On an UNFILLED circle ring, `e z 1 . 7`
  did go up (that is why the house roof recipe still works). Rule: fill the
  loop with `f` first and extrude WITHOUT an axis letter (`e <number> return`).
- `escape` right after `e` leaves the new geometry at the original place; then
  `g`, `z`, number, `return` moves it. Useful when the extrude direction is
  uncertain.
- Zero-scale collapse (for pyramid/tapered shapes): extrude up first
  (`e`, `1`, `.`, `5`, `return`), then `s`, `0`, `return`. Follow with operator search "Remove Doubles" to weld
  the coincident top vertices, then select all by the helper count rule (SOME
  selected -> `key a` twice), then operator search "Recalculate Outside" (or
  Ctrl+N in Edit Mode).

## Inset (border around a face)
- Select face(s), `key i`, type the inset thickness, `return`. A second
  number or scrolling adjusts depth. For a flat panel keep depth 0.
- Typical use: inset a face then extrude it inward (window recess) or outward
  (chimney, plinth).

## Bevel (rounded edges)
- `hotkey ["control", "b"]` starts Bevel on the selected edges (switch to
  `key 2`, then make sure edges are selected by the helper `EDIT SELECTION`
  rule: NONE -> `a` once; SOME -> `a` twice). Move the mouse or type a width, then
  `return`. Scroll (or type digits) to choose segments before confirming.
- If the typed width does nothing, cancel with `escape` and use the Bevel
  modifier instead: Object Mode → Properties → Modifiers (wrench) → Add
  Modifier → Generate → Bevel → set Width/Amount and Segments. Parameters there
  can be edited by clicking the number field, Ctrl+A, typing, Return.

## Solidify instead of hand-extruding
For a flat mesh (plane, text, open curve converted to mesh) the Solidify
modifier gives thickness non-destructively: Object Mode → Modifiers (wrench) →
Add Modifier → Generate → Solidify → set Thickness.

## After extruding
Leave Edit Mode (`key tab`) and `look` at the result from an angled view; a
flat outline that never got depth means no faces were selected.
