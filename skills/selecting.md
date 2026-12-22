---
name: selecting
summary: Select and deselect objects, vertices, edges and faces in Blender 2.79 (right click selects in the 3D viewport; left click moves the 3D cursor there).
when: select, selection, deselect, click, right click, shift click, active object, outliner, pick, box select, vertex, edge, face, select all, alt+a, loopt, loop
---

# Selecting (Blender 2.79)

Verified in real Blender 2.79 (factory startup): inside the **3D Viewport**
**right click selects** the object or vertex under the pointer; **left click
does NOT select** — it places the 3D cursor (the red/white circle). Every
primitive added afterwards is created at the 3D cursor. UI controls (Properties,
Outliner, menus, F9 fields) still use normal left click.

## Object Mode
- Select an object: `right_click` its geometry, or left-click its name in the
  Outliner (top-right). Right click on empty viewport does NOT deselect in 2.79.
- `click` with `"button":"right"` and `"modifiers":["shift"]` (or
  `right_click` plus Shift) adds to the selection.
- `key a`: toggles select-all. It selects every object when some/none are
  selected, but if ALL objects are already selected it DESELECTS them all.
  Reliable "select all": `key space` → type "Deselect All" → `key return`, then
  `key a`. NEVER press Alt+A (`option+a`) in Blender 2.79: it is Play Animation
  and starts timeline playback. "Deselect All" works in Object Mode too.
- The last object selected is the **active** object; the helper's `ACTIVE:` line
  names it. Properties/Modifier/Material tabs edit the active object.
- Left clicks in the viewport to "clear the selection" are a bug source: they
  move the 3D cursor. If the helper's CURSOR line warns, run operator search
  "Snap Cursor to Center" (`key space`, type, `key return`) before adding
  anything new.

## Edit Mode (meshes)
- `key tab` toggles Edit Mode for the selected mesh. The helper shows `mode=EDIT_MESH`.
- `key 1` vertex select, `key 2` edge select, `key 3` face select.
- Entering Edit Mode already selects all vertices. `key a` is a TOGGLE: after
  `tab` it would deselect everything. To be sure everything is selected, search
  "Deselect All" (`key space` → type → `key return`) then `key a` (select all).
  Do not use Alt+A: in 2.79 Alt+A is Play Animation, not deselect.
- Select a vertex/edge/face with `right_click` on it; Shift+right-click extends.
- Box select: `key b`, then drag a rectangle (left button drag draws the box).
- `hotkey ["control"] + key i` (Ctrl+I) inverts the selection.
- Operator search examples: "Checker Deselect" selects alternating vertices
  (needs a closed loop selected first, e.g. a circle in vertex mode); "Select
  Non-Manifold"; "Select Linked"; "Deselect All".

## Rules
- If a click misses, the helper's `SELECTED` / `ACTIVE:` lines tell you. Right
  click again (or click the Outliner name); repeated blind clicking costs a turn.
- `escape` closes any open menu or popup before selecting.
