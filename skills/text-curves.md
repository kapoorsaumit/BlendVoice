---
name: text-curves
summary: Add and edit 3D text and curves in Blender 2.79 (extrude, bevel, convert).
when: text, lettering, words, title, label, font, typeface, curve, bezier, path, spline, tube, rope, pipe, circle curve, extrude text, 3d text, sign
---

# Text and curves (Blender 2.79)

## 3D Text
1. Pointer over viewport: `space` → type "Add Text" → `return`. A text object is
   added in Edit Mode-like text editing state.
2. Select all: Ctrl+A does not select text in all 2.79 versions; hold Backspace
   repeatedly, or press `key home` then `hotkey ["shift", "end"]` to select the
   line, then type the new text. If in doubt: leave text edit with `key tab`,
   select the text object, and re-enter with `key tab` (in 2.79 this toggles
   text edit mode).
3. Rotate upright for a sign: `key r`, `key x`, `9`, `0`, `return`.
   Scale: `key s`, number, `return`.
4. To give text depth: Object Mode → `key space` → "Convert Curve" (search
   "Convert" with the text active and choose Convert to Curve) so the Curve
   geometry settings become available, or simply use the Text tab's Geometry
   panel: Extrude (depth), Bevel Depth, Bevel Resolution. 2.79 text objects have
   their own **Text tab** (an icon with a "T"/font in Properties) with Extrude
   and Bevel Depth fields.
5. Move into place with G, rotate to face the camera with R X 90 (signs stand
   upright in the XZ plane facing -Y).

## Curves (paths, tubes, wires)
1. `space` → "Add Bezier" or "Add Circle"/"Add Path"; in 2.79 curves are under
   Add → Curve, operator names are "Add Bezier" and "Add Circle" (the circle
   from Add → Curve → Circle is a Bezier circle).
2. `key tab` enters curve Edit Mode (all points are already selected; press
   `a` only to toggle). Move points with G;
   `key e` extrudes a new point from the selected end point.
3. Toggle cyclic (closed loop): `hotkey ["option", "c"]` or `key space` →
   type "Toggle Cyclic".
4. Give thickness: Object Mode → Properties → **Curve tab** (curve icon) →
   Geometry → Bevel → Depth (e.g. 0.05) and Resolution. This turns a Bezier
   circle or path into a tube.
5. Handles: select a point and `key v` chooses handle type (Auto, Vector,
   Aligned, Free). "Set Handle Type" via operator search also works.

## Converting
With the curve/text active in Object Mode: `space` → "Convert Mesh" converts
to a mesh so Edit Mode extrude/bevel tools apply. Converted text becomes a mesh
you can edit vertex by vertex.
