---
name: edit-mode
summary: Edit Mode mesh editing in Blender 2.79: select modes, fill, merge, normals, delete menu.
when: edit mode, tab, vertex, vertices, edge, edges, face, faces, fill, merge, remove doubles, normals, recalculate, subdivision, subdivide, loop cut, knife, delete vertex, dissolve
---

# Edit Mode (meshes, Blender 2.79)

Enter/leave with `key tab` while the mesh is the active selected object. The
helper reports `mode=EDIT_MESH` or `mode=OBJECT`. Only one mesh is edited at a
time (multi-object editing did not exist in 2.79).

## Selection modes
`key 1` vertices, `key 2` edges, `key 3` faces. Commands like Fill need
vertices or edges selected; Extrude/Inset need faces, edges or vertices.

## Selection (important 2.79 quirk)
- Entering Edit Mode with `tab` ALREADY selects all vertices of the mesh. **Do
  not press `a` right after `tab`**: in Blender 2.79 `a` is a toggle — if
  everything is already selected, `a` DESELECTS everything (the header then
  shows `Verts:0/8` and transforms do nothing).
- NEVER use Alt+A (`hotkey ["option", "a"]`) to deselect in Blender 2.79: Alt+A
  is **Play Animation** (Screen: Play Animation) and starts timeline playback
  (a red "Anim Player" appears in the top bar and frames advance). If that ever
  happens, press `escape` to stop playback.
- Safe "select everything" pattern at any time, using the helper `EDIT
  SELECTION` counts (`verts S/T selected`): if NONE are selected, `key a` once
  selects all; if SOME are selected (e.g. after Checker Deselect), `key a` twice
  (`a`, `a`) deselects then selects all; if ALL are selected, `key a` once
  deselects all. Verify the helper shows `verts T/T selected` before continuing.
- `key a` alone: selects all when nothing is selected; deselects all when
  something is already selected (a toggle - see the count rule above).

## Common operations
- Make edge/face: with 2+ vertices selected, `key f` creates an edge or a face
  (an n-gon, or triangles/quads for 3-4 vertices). With a closed loop of
  vertices selected, F fills the loop.
- Subdivide: operator search "Subdivide". Repeating the last operation is
  `hotkey ["shift", "r"]`.
- Merge duplicate/coincident vertices: operator search "Remove Doubles"
  (this is the 2.79 name; 2.8+ calls it Merge by Distance).
- Recalculate normals outside: make sure all faces are selected (check helper
  `EDIT SELECTION`: NONE selected -> `a` once; SOME selected -> `a` twice; ALL
  selected -> no press; header `Verts:N/N`), then `hotkey ["control", "n"]` (in
  Edit Mode Ctrl+N is Recalculate Outside and is allowed when the helper
  confirms Edit Mode) or use operator search "Recalculate Outside".
- Delete: `key x` opens the Delete menu (Vertices/Edges/Faces/...). With the
  default Vertex mode, `x` then `return` deletes selected vertices. Deleting
  all vertices of a scene object needs confirmation when it removes everything.
- Loop cut: `hotkey ["control", "r"]`, hover over the mesh, scroll to set the
  number of cuts, then left click to place the loop. (Untested detail: prefer
  numeric Subdivide when exact cuts are needed.)
- Knife: `key k`, right-click each point, `return` to cut. Risky freehand;
  prefer Loop Cut, Subdivide or operator search. (Untested: use Loop Cut or
  Subdivide when possible.)
- "Checker Deselect": with all vertices of a closed loop selected (e.g. a
  circle in vertex mode), search "Checker Deselect"; alternating vertices stay
  selected. Used for stars/gears when combined with scaling the selection.

## Entering numbers in Edit Mode
Transform shortcuts work exactly as in Object Mode: `s`, `0`, `.`, `4`, `5`,
`return` scales the selection by 0.45 around its median.

## Leaving
`key tab` returns to Object Mode with the object selected. After Edit Mode
operations the shading can look inside-out until normals are recalculated
(Ctrl+N) or the mesh is closed (F / extruded).
