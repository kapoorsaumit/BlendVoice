---
name: selecting
summary: Select and deselect objects, vertices, edges and faces in Blender 2.79 using helper selection counts and the a-toggle rule (right click selects in the 3D viewport; left click moves the 3D cursor).
when: select, selection, deselect, click, right click, shift click, active object, outliner, pick, box select, vertex, edge, face, select all, alt+a, loopt, loop
---

# Selecting (Blender 2.79)

Verified in real Blender 2.79 (factory startup): inside the **3D Viewport**
**right click selects** the object or vertex under the pointer; **left click
does NOT select** — it places the 3D cursor (the red/white circle). Every
primitive added afterwards is created at the 3D cursor. UI controls (Properties,
Outliner, menus, F9 fields) still use normal left click.

## Read the counts first
- Object Mode: the helper `SELECTED (N): ...` line lists what is selected.
- Edit Mode: the helper `EDIT SELECTION: verts S/T selected; edges S/T selected;
  faces S/T selected` line reports live selected/total counts.
- `key a` is a TOGGLE. Count-based rule for vertices/edges/faces in Edit Mode
  (also use the count shown by the helper, not guesses):
  - NONE selected: `a` once selects all.
  - SOME selected: `a` once deselects all; `a` twice selects all (first clears,
    then selects).
  - ALL selected: `a` once deselects all.
- NEVER press Alt+A (`option+a`) in Blender 2.79: it is Play Animation.
- Do not search for a Deselect All operator: 2.79 operator search does not have
  it; use the `a` toggle rule above.

## Object Mode
- Select an object: `right_click` its geometry, or left-click its name in the
  Outliner (top-right). Right click on empty viewport does NOT deselect in 2.79.
- `click` with `"button":"right"` and `"modifiers":["shift"]` (or
  `right_click` plus Shift) adds to the selection.
- Clicking an Outliner name or right-clicking geometry updates the helper's
  `SELECTED` list and `ACTIVE:` line.
- The last object selected is the **active** object; the helper's `ACTIVE:` line
  names it. Properties/Modifier/Material tabs edit the active object.
- Left clicks in the viewport to "clear the selection" are a bug source: they
  move the 3D cursor. If the helper's CURSOR line warns, run operator search
  "Snap Cursor to Center" (`key space`, type, `key return`) before adding
  anything new.

## Edit Mode (meshes)
- `key tab` toggles Edit Mode for the selected mesh. The helper shows `mode=EDIT_MESH`.
- `key 1` vertex select, `key 2` edge select, `key 3` face select.
- Entering Edit Mode already selects all vertices. Read `EDIT SELECTION` before
  touching `a`: if verts show 10/10, `a` once would DESELECT everything.
- Select a vertex/edge/face with `right_click` on it; Shift+right-click extends.
- Box select: `key b`, then drag a rectangle (left button drag draws the box).
- `hotkey ["control"] + key i` (Ctrl+I) inverts the selection.
- Operator search examples: "Checker Deselect" (alternating vertices from a
  selected loop, e.g. circle); "Select Non-Manifold"; "Select Linked".

## Rules
- If a click misses, the helper's `SELECTED` / `ACTIVE:` / `EDIT SELECTION`
  lines tell you. Right click again (or click the Outliner name); repeated blind
  clicking costs a turn.
- `escape` closes any open menu or popup before selecting.
