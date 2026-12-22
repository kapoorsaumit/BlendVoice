---
name: stars-gears
summary: Build a star, gear or other alternating-point shape in Blender 2.79 with circle, Checker Deselect, scale, fill and extrude.
when: star, stars, gear, cog, cogwheel, wheel, sun, sparkle, badge, flower, snowflake, spiky, points
---

# Stars and gears (Blender 2.79)

Recipe for a 10-point star with 3D thickness (the steps were first tried in
real Blender 2.79; the selection pattern below is the corrected one — see
edit-mode.md: `tab` already selects everything and `a` alone would DESELECT it):

1. Pointer over the 3D viewport. Start from a clean scene: if the default Cube
   is selected, `key x` then `key return` removes it (BlendVoice asks before
   deleting when it would remove every object).
2. `key space` → type "Add Circle" → `key return`. Press `key f9`; the operator
   panel appears at the lower-left. Click its **Vertices** field, Ctrl+A, type
   `1 0` (even number needed), `key return`. Move the pointer back over the
   viewport without clicking.
3. `key tab` (Edit Mode — every vertex is already selected) → `key space` → type
   "Checker Deselect" → `key return`. Now half of the vertices (every other one)
   are selected. Do NOT press `a` between `tab` and "Checker Deselect".
4. Scale the selected inner vertices: sequence `s 0 . 4 5 return` (0.35–0.55
   gives a sharper/softer star).
5. Select everything safely: `key space` → type "Deselect All" → `key return`,
   then `key a` (NEVER Alt+A: in 2.79 that is Play Animation) → `key f`
   makes one face → sequence `e 0 . 3 return` extrudes it upward 0.3 (for a
   gear give a larger value, e.g. `e 0 . 6 return`).
6. `key tab` returns to Object Mode. Give it a material (e.g. gold `D4A017`;
   see the materials skill) and show colours with `hotkey ["shift", "z"]`
   (Toggle Rendered Shading); orbit slightly so the depth is visible.
7. `look` to verify 10 points and visible thickness, then save.

Variants:
- 12 or 16 vertices gives a gear/sun; scale inner ring 0.75–0.85 for a gear-like
  rim and 0.45–0.55 for a star.
- For a smooth 3D star instead of a flat star prism use "Add Circle" (6–8
  vertices) in Edit Mode, alternate vertices scaled, then extrude the centre
  vertex upward and fill triangles.
- If Checker Deselect is not found in search, use the menu: Select → Checker
  Deselect (pointer over the 3D viewport in Edit Mode).
