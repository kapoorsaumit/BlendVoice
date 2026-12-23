---
name: house
summary: Build a coloured 3D house (walls, pyramid roof, door, windows, chimney, ground) from primitives with typed transforms and Blender Render materials in Blender 2.79.
when: house, home, building, cottage, cabin, roof, door, window, chimney, architecture, hut, villa, bungalow, shack, school, shed
---

# 3D house recipe (Blender 2.79)

Reference build: walls 4.8 wide (X) x 3.6 deep (Y) x 2.6 tall; hipped pyramid
roof from z=2.6 to apex 4.3 (0.3 overhang); door and two windows on the lit
+X wall (x=2.4), visible from the default startup view (the lamp sits at
+X,+Y, so a -Y "front" wall is in shadow and shows black in Rendered shading);
chimney; ground plane. All numbers are typed with `sequence`; transforms
happen in Edit Mode on the whole primitive.

## READ FIRST: mouse in the 2.79 viewport
Right click selects objects/vertices in the 3D Viewport; left click in the
viewport places the 3D cursor (new objects spawn there — the helper prints a
CURSOR warning, run operator search "Snap Cursor to Center" to fix it). UI
clicks (Properties tab, New, Diffuse, Hex field) are normal left clicks.
Selection rule in 2.79
`tab` into Edit Mode ALREADY selects every vertex of the primitive. **Do not
press `a` after `tab`**: in Blender 2.79 `a` is a toggle — if everything is
selected, `a` DESELECTS everything and the transforms do nothing. Only when a
step below says "select all": read the helper `EDIT SELECTION: verts S/T
selected` line and use the `a` toggle rule — NONE selected: `key a` once;
SOME selected: `key a` twice (first deselects, second selects all); ALL
selected: nothing. NEVER use Alt+A in 2.79: Alt+A is Play Animation and starts
timeline playback; if playback starts, press `escape` to stop it.

## READ FIRST: colours — get to the Material tab the robust way (verified in real 2.79)
1. Move the pointer over the Properties editor (≈ 930,500) → `key space` → type
   "Maximize Area" → `key return` → `look`. Properties now fills the window.
2. `click` the sphere **Material** tab at ≈ (162,54) → `look`; the helper shows
   `PROPERTIES TAB: MATERIAL`.
3. Restore the layout IMMEDIATELY: pointer over the Properties area → `key space` → type
   "Maximize Area" → `key return` → `look` (the five editors are back, no
   LAYOUT WARNING, and the Material context stays open). Read the screenshot: a
   "Back to Previous" button at top-left means the layout is still maximized -
   do not continue with the narrow-panel numbers until it is gone (or find the
   controls in the screenshot instead).
4. In the restored narrow panel: only if the object is NEW (helper
   `materials=[]`): `click` **New** (≈ 934,412), `wait_until_changed`. The
   startup Cube already has a material — do NOT click New there (that position
   is then the unlink X).
4. `click` the **Diffuse** colour bar (≈ 900,772), `wait_until_changed` →
   colour picker popup opens.
5. `click` **Hex** (≈ 896,620), `wait_until_changed` → the button row becomes a
   field `Hex: E7E7E7`.
6. `click` that field (≈ 881,674) → `hotkey ["control","a"]` → `type` the 6
   hex digits without `#` → `return`.
7. **Confirm** the colour: `click` the Properties label spot ≈ (897,846) just
   below the popup (next to the Specular row). Verified in real 2.79: it closes
   the popup, keeps the hex colour and does not move the 3D cursor. Never click
   an empty viewport spot for this (left click there places the 3D cursor and
   later objects spawn at that spot) and never press `escape` while the picker
   is open (escape cancels the colour change).
8. `look`: the swatch in the panel and the helper line
   `ACTIVE: ... material_info=[Material.001=#8B3A2E]` confirm the colour.
Split a colouring step into two batches: (A) Material tab, New if needed,
Diffuse, Hex, look; (B) click hex field, Ctrl+A, type hex, return, click the
Properties label (897,846), look. If the panel layout looks different (Preview section collapsed
or scrolled), use the screenshot: the target is always the Diffuse colour bar of
the Material context. One batch per popup stage keeps clicks reliable.

## 1. Walls (reuse the default Cube)
Default Cube is active. `move` to the viewport (430,470) → `tab` → sequence
`s x 2 . 4 return`, `s y 1 . 8 return`, `s z 1 . 3 return`, `g z 1 . 3 return`
→ `tab` → `look`. Walls now span x -2.4..2.4, y -1.8..1.8, z 0..2.6.
Colour "WallCream" `F2E3C6`.

## 2. Hipped roof
Pointer over the viewport: `space` → type "Add Circle" → `return` → `look`.
`f9` → operator panel at the lower left → click the **Vertices** number field
(≈ 50,632) → `hotkey ["control","a"]` → `type` "4" → `return`. Move the pointer
back over the viewport (do not click the model). `tab` → sequences
`r z 4 5 return`, `s x 3 . 8 return`, `s y 3 return`, `g z 2 . 6 return`,
`e z 1 . 7 return`, `s 0 return` → `space`, type "Remove Doubles", `return` →
select all (check helper `EDIT SELECTION`; SOME selected -> `key a` twice) →
`space`, type "Recalculate Outside", `return` → `tab` → `look`.
This gives a pyramid roof overhanging 0.3 on every side, apex at z=4.3.
Always type the axis on this extrude: verified in real 2.79, `e 1 . 7 return`
on the unfilled circle ring moved the ring sideways along X (+1.7 in X, zero
height); `e z 1 . 7 return` lifts it to a proper pyramid.
(Use the search "Recalculate Outside" rather than Ctrl+N: in Object Mode
Ctrl+N is File > New and the safety gate asks the user before opening a new
file with unsaved changes; in Edit Mode Ctrl+N is allowed only when the helper
confirms Edit Mode.)
If the result is flat or messy: undo the bad step and retry. Colour it "RoofRed"
`8B3A2E` (new object → click New).

## 3. Door (on the +X wall at x = 2.4, the lit side in the default view)
Search "Add Cube" (`space`, type, `return`) → `tab` → sequences
`s x 0 . 0 6 return`, `s y 0 . 4 5 return`, `s z 1 return`, `g z 1 return`,
`g x 2 . 4 2 return` → `tab` → `look`. Colour "DoorWood" `6B3E26`.

## 4. Windows (also on the +X wall, either side of the door)
Search "Add Cube" → `tab` → sequences `s x 0 . 0 6 return`, `s y 0 . 4 8 return`,
`s z 0 . 4 2 return`, `g y 1 . 3 5 return`, `g z 1 . 6 return`,
`g x 2 . 4 2 return` → `tab` → `look`. Colour "GlassBlue" `7EC8E3`.
Duplicate for the other window: pointer over viewport → `hotkey ["shift","d"]` →
`escape` → sequence `g y - 2 . 7 return` → `look` (the copy keeps the material).

## 5. Chimney and ground
Chimney: search "Add Cube" → `tab` → sequences `s x 0 . 2 2 return`,
`s y 0 . 2 2 return`, `s z 0 . 7 return`, `g x - 1 . 4 return`,
`g y 0 . 6 return`, `g z 3 . 6 return` → `tab` → `look`. Colour "BrickRed"
`7B3F2A`.
Ground (optional): search "Add Plane" → sequences `s 8 return`,
`g z - 0 . 0 2 return` (Object Mode, no Tab) → colour "Grass" `4F8A5B`.

## 6. Show colours and check
Solid shading is grey. With the pointer over the viewport press
`hotkey ["shift","z"]` = Toggle Rendered Shading (helper shows
`VIEW3D: shading=RENDERED`); in 2.79 the default Blender Render preview shows
the real material colours. (`z` alone only toggles wireframe/solid.)
`scroll` down once or twice over the viewport if the house does not fit, then
`look`: cream walls, red roof, brown door, blue windows, chimney above the
roof slope. Press Shift+Z again to return to solid shading if needed. Do not
left-click the viewport to "focus" it before Shift+Z — just `move` the pointer
there.

## 7. Save
`hotkey ["control","s"]`, type the filename, confirm Save As. Report the path.

## Time-savers
- `shift+d` + `escape` + `g x ...` copies any finished part with its material.
- Keep every transform numeric. If a step looks wrong, `hotkey ["control","z"]`
  once and redo it rather than stacking corrections.
- One material at a time: after clicking New, the Diffuse bar, picker and Hex
  field are in fixed places; a `look` between steps costs little and prevents
  clicking the wrong control (which can collapse the Preview panel).
