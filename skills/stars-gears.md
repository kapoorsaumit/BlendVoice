---
name: stars-gears
summary: Build a star, gear or other alternating-point shape in Blender 2.79 with a 10-vertex circle, Checker Deselect, inner-ring scale, fill and extrude.
when: star, stars, gear, cog, cogwheel, wheel, sun, sparkle, badge, flower, snowflake, spiky, points
---

# Stars and gears (Blender 2.79)

Short verified recipe for a 5-point star with real thickness (tested in a
background Blender 2.79b session with disposable scenes). It uses only visible
operator searches and keys, no add-ons.

1. Pointer over the 3D viewport. If the helper `SCENE` shows the default Cube
   (or another object) exists, keep it unless the task says replace it; create
   the star as a separate object. `key space` -> type "Add Circle" -> `key return`.
2. Press `key f9`; the "Add Circle" panel appears lower-left. Double-click its
   blue **Vertices** number field at grid about **(45, 635)** (in the 0..1000
   grid, NOT image pixels; left side just above the bottom edge), `hotkey
   ["control","a"]`, type `10`, `key return`. Move the pointer back over the
   viewport without clicking.
3. `key tab` enters Edit Mode. Read the helper line `EDIT SELECTION: verts
   10/10 selected; ...` (every vertex is already selected; do NOT press `a` now).
   If the header/helper shows 32 vertices, the F9 Vertices field was missed:
   do NOT delete and re-add the circle; press `key f9` again, double-click the
   Vertices field at about (45,635), set 10, return, and look again.
4. `key space` -> type "Checker Deselect" -> `key return`. The helper now shows
   `EDIT SELECTION: verts 5/10 selected` (every other vertex, the 5 inner points).
   If it is not found, use the menu path Select -> Checker Deselect with the
   pointer over the viewport in Edit Mode.
5. Scale the 5 selected inner vertices: sequence `s 0 . 4 5 return` (0.35-0.55
   gives a sharper/softer star). Helper still shows verts 5/10 selected.
6. Select all vertices by the count rule (`SOME selected`): press `key a` twice
   (sequence `a`, `a`): first deselects to 0/10, second selects all to 10/10.
   Confirm the helper shows `verts 10/10 selected` before continuing.
7. `key f` makes the face, then sequence `e 0 . 3 return` extrudes it upward
   0.3 (real thickness; for a gear use a larger value, e.g. `e 0 . 6 return`).
8. `key tab` returns to Object Mode. The helper scene now has the star as ONE
   mesh object (dims about 1.9 x 1.8 x 0.3) plus whatever existed before. Give
   it a material (e.g. gold `D4A017`; see materials skill), then
   `hotkey ["shift", "z"]` toggles Rendered shading and shows the colour.
9. `look` to verify 5 points and visible thickness, then save.

## Variants
- 12 or 16 vertices gives a gear/sun; scale the inner ring 0.75-0.85 for a
  gear-like rim and 0.45-0.55 for a star. Same Checker Deselect and `a, a` rule.
- For a smooth 3D star instead of a flat star prism, use 6-8 vertices, scale
  alternate vertices, then extrude the centre vertex upward and fill triangles.

## Why not the Extra Objects "Simple Star" menu entry
- Blender 2.79 bundles "Simple Star" in the Add Mesh: Extra Objects add-on, but
  that add-on is NOT enabled at factory startup ("Simple Star" is absent from
  operator search). Enabling it would change user preferences; launch-only
  enablement is not part of the verified visible-UI path.
- In 2.79 the add-on's inner-radius property is misspelled `innter_radius`, so
  scripted calls with the normal spelling fail with a TypeError.
- The 10-vertex circle recipe above needs no add-on, produces one mesh object,
  and proves 5 points with real thickness (background check: 20 verts, 12 polys,
  dims ~1.9 x 1.8 x 0.3).
