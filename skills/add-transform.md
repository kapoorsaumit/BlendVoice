---
name: add-transform
summary: Add primitives and transform them with typed numeric shortcuts in Blender 2.79.
when: add, primitive, cube, circle, cylinder, cone, uv sphere, ico sphere, plane, torus, monkey, transform, move, grab, rotate, scale, size, position, place, location, resize, duplicate, origin
---

# Adding and transforming (Blender 2.79)

## Adding primitives
Fastest is operator search with the pointer over the 3D viewport:
`space` → type "Add Cube" / "Add Circle" / "Add Cylinder" / "Add Cone" /
"Add UV Sphere" / "Add Plane" / "Add Torus", `return`.
(Shift+A opens the same mesh menu if you prefer: `hotkey ["shift", "a"]`.)

Primitives appear at the 3D cursor (world origin at startup) and are selected
in Object Mode. If an extra object is not wanted, check the Outliner. If the
helper's CURSOR line says the cursor is not at the origin (for example after a
left click in the viewport), run operator search "Snap Cursor to Center" first.

## Typed numeric transforms (fastest, most precise)
The pointer must be over the 3D viewport and no unfinished operation active.

- Move: `key g`, then optionally `key x`/`y`/`z` to lock an axis, then digits,
  then `return`. Example: move 2 up = `g`, `z`, `2`, `return`.
- Rotate: `key r`, optional axis, number in degrees, `return`. Example: 45°
  around Z = `r`, `z`, `4`, `5`, `return`.
- Scale: `key s`, optional axis, factor, `return`. Example: twice as wide =
  `s`, `x`, `2`, `return`. Shrink height to 0.5 = `s`, `z`, `0`, `.`, `5`, `return`.
- Use the `sequence` action for the whole string, e.g.
  `{"action":"sequence","keys":["g","z","1",".","3","return"]}`.
- During a transform: `escape` (or right click) cancels, `return` or left click
  confirms. **Always cancel unfinished transforms before the next shortcut.**
- Negative numbers: include `-` as a key. Decimal: `.`.

## Object Mode vs Edit Mode
- In Object Mode G/R/S move/rotate/scale the whole object.
- In Edit Mode they affect only the selected mesh elements (vertex/edge/face).
- Scaling in Edit Mode around the median of the selection; if the selection is a
  whole flat primitive, S Z does nothing visible. Enter Edit Mode first when the
  shape needs stretching relative to its origin.

## Duplicating
- `hotkey ["shift", "d"]` duplicates the selection. In Object Mode press
  `escape` right after to keep the copy in place (it is selected!), or type an
  axis and number to offset it. Then transform the copy.
- Duplicate + Escape + G is the reliable way to make repeated parts (windows,
  trees, posts).

## Clean-up
- Naming is optional; the helper lists objects as Cube.001, Cube.002, ...
- `hotkey ["control", "a"]` → menu; choose "Scale" to apply scale before
  modifiers such as Bevel or Solidify so widths are in real units.
