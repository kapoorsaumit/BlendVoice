---
name: modifiers
summary: Add and tune modifiers (Bevel, Solidify, Mirror, Array, Subdivision Surface, Boolean, Displace) in Blender 2.79.
when: modifier, modifiers, wrench, bevel modifier, solidify, mirror, symmetry, array, repeat copies, subsurf, subdivision surface, smooth, boolean, displace, displacement, smooth shading, round
---

# Modifiers (Blender 2.79)

Modifiers are non-destructive and listed in the Properties editor's **Modifiers
tab (wrench icon)**. Select the target object first and stay in Object Mode.

## Getting there
1. Click the object (or its Outliner name) so it is the active object.
2. In the Properties editor (right column, below the Outliner) click the
   **wrench tab** in the row of tab icons at the top (Renderer, Render Layers,
   Scene, World, Object, Constraints, **Modifiers**, Object Data, Material, ...).
3. Click **Add Modifier** and choose a category → modifier:
   - Generate: Bevel, Solidify, Mirror, Array, Subdivision Surface, Screw, Skin
   - Deform: Displace, Simple Deform (Twist/Bend/Taper), Cast, Smooth, ...
   - Detect: Boolean (2.79 lists it under Generate/Boolean in the Add Modifier
     menu; pick "Boolean" and choose the other object in the Object field)
   A searchable shortcut: with the pointer over the viewport, `key space` and
   type the modifier name, e.g. "Add Bevel Modifier"; if the entry is listed,
   `return` adds it to the active object.

## Common modifiers and fields
- **Bevel**: Amount (width), Segments (2–3 for rounded edges). Works best after
  Ctrl+A → Scale applied.
- **Solidify**: Thickness, Offset. Gives walls/text/planes real thickness.
- **Mirror**: Axis X/Y/Z checkboxes; duplicates geometry across the object's
  origin. Set the object's origin/3D cursor to the symmetry plane first, or
  move the object so its origin sits on the mirror plane.
- **Array**: Count and Relative Offset X/Y/Z (1.0 = one full object width).
- **Subdivision Surface**: Levels Viewport 1–2. Smooths organic shapes; add
  support loops (Ctrl+R) or keep simple on boxes (it turns them into blobs).
- **Boolean**: Operation Difference/Union/Intersect and an Object selector;
  use it to cut door/window openings out of a wall cube.
- **Displace**: needs a texture in the Texture tab; Strength controls height.
  Great on a subdivided plane for terrain.

## Editing number fields
Click the field, `hotkey ["control", "a"]`, type the value, `key return`.
The helper's `ACTIVE: ... modifiers=[...]` line confirms the modifier exists
(but not its values); take a `look` to check the visible result.

## Smooth shading
Object Mode: `key space` → "Shade Smooth" (or "Shade Flat" to undo).
