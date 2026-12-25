---
name: map-terrain
summary: Build a coloured 3D map or terrain model (water, islands, mountains, river, roads) from primitives in Blender 2.79; optional Displace relief.
when: map, terrain, island, landscape, relief, mountain, mountains, river, lake, sea, ocean, country, world, continent, geography, topo, elevation, forest, valley, hill
---

# 3D map / terrain recipe (Blender 2.79)

Use **Top view** while laying out (`key numpad7` with the pointer over the viewport; operator search "View Top" does NOT exist in 2.79) and a 3/4 orbit
(see navigation-views) for the final check. All numbers are typed.

IMPORTANT selection rule in 2.79: `tab` into Edit Mode ALREADY selects every
vertex of the new primitive, so never press `a` right after `tab` (`a` is a
toggle and would deselect everything, making the next transforms do nothing).
Only when a step below says "select all": read the helper `EDIT SELECTION:
verts S/T selected` line and use the `a` toggle rule — NONE selected: `key a`
once; SOME selected: `key a` twice; ALL selected: nothing. NEVER use Alt+A in
Blender 2.79: Alt+A is Play Animation and starts timeline playback; if playback
starts, press `escape`.

## A. Island map from shapes (planned recipe; parts tested in real Blender 2.79)
1. **Water**: search "Add Plane" → `s x 7 return`, `s y 5 return` → material
   "Water" `2E86C1` (Specular 0.7). At z=0.
2. **Main island**: search "Add Circle" → `tab` → `f` (fills the loop with a
   face) → sequence `s x 2 . 6 return`, `s y 1 . 8 return`, `r z 1 5 return`,
   `g z 0 . 0 5 return`, `e 0 . 3 5 return` → `tab`. Material "Land" `5C9E5A`.
   The `f` before `e` is essential: it fills the loop so the extrude goes up
   (+Z); extruding an unfilled edge ring can move sideways.
3. **Second island**: "Add Circle" → `tab` → `f` → `s x 1 . 2 return`,
   `s y 0 . 9 return`, `g x 3 . 8 return`, `g y - 1 . 5 return`, `g z 0 . 0 5 return`,
   `e 0 . 2 5 return` → `tab`. Material "LandLight" `6FAE62`.
4. **Mountain**: "Add Cone" (Object Mode) → `s 0 . 6 return`, `s z 1 . 2 return`,
   `g x - 0 . 9 return`, `g y 0 . 5 return`, `g z 1 . 1 2 return`.
   Material "Rock" `7A6A58`. Base sits on the island top (z=0.40).
   Smaller hill: "Add Cone" → `s 0 . 4 return`, `s z 0 . 9 return`,
   `g x 0 . 8 return`, `g y 0 . 8 return`, `g z 0 . 8 6 return`. Material "Rock".
5. **River**: "Add Cube" → `tab` → `s x 0 . 1 2 return`, `s y 1 . 6 return`,
   `s z 0 . 0 3 return`, `g x 0 . 7 return`, `g z 0 . 4 3 return` → `tab`, then
   `r z 2 0 return`. Material "RiverBlue" `2E86C1` (create with New; the
   browse dropdown for an existing material is fiddly, a second blue is fine).
6. **Road**: "Add Cube" → `tab` → `s x 1 . 0 return`, `s y 0 . 0 7 return`,
   `s z 0 . 0 2 return`, `g x 1 . 3 return`, `g y - 0 . 5 return`, `g z 0 . 4 3 return`
   → `tab`. Material "Road" `F1C27D`.
7. Optional **trees**: small cones (`s 0 . 1 5 return`, `s z 2 return`) placed with
   G on the flat island, material dark green `2F6B3A`. Duplicate with Shift+D.
8. Optional **title**: "Add Text", type e.g. "ISLAND MAP", R X 90, S 0.5,
   G Y 4.5, G Z 0.1 (above the water at the top edge). Material dark navy.

Order matters: view from Top, confirm each island/mountain sits inside the
water rectangle and on top of the island (check helper dims and Z). If a
mountain floats or sinks, G Z by the difference.

## B. Relief terrain with Displace (organic look, needs visual checks)
1. "Add Plane" → `tab` → search "Subdivide" → `return` (the whole plane is
   already selected); repeat last op with `hotkey ["shift","r"]` 4–5 times
   (dense grid) → `tab`.
2. With the plane active: `space` → type "Add Displace Modifier". If it appears,
   `return`; otherwise Properties → Modifiers (wrench) → Add Modifier → Deform →
   Displace.
3. Modifiers tab → Displace panel: click **New** next to Texture. Open the
   Texture tab (red checkered icon) → Type: **Clouds**. Return to Modifiers;
   set Strength around 0.8 (click the field, Ctrl+A, type, Return).
4. `look`: if the plane is a noisy mountain field, add a material (green or
   sand) and show colours with `hotkey ["shift", "z"]`. If nothing changed, the
   texture was not generated correctly: undo the modifier steps and use A.

## Final check
Top view for layout (`key numpad7`), then Front (`key numpad1`) + `key numpad4` ×2 + `key numpad8` and
`look`: water below, land raised, mountains above land, river/road on top.
Colours need Rendered shading (`hotkey ["shift","z"]`, see materials skill). Save with
Ctrl+S and report the path.
