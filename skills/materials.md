---
name: materials
summary: Create materials, set diffuse colours by hex and show them in the viewport in Blender 2.79 (normal narrow Properties editor, no maximize).
when: material, materials, color, colour, paint, gold, shiny, texture, diffuse, hex, shade, shading, red, blue, green, brown, yellow, appear, look like, metal, metallic, cream
---

# Materials and colours (Blender 2.79, Blender Render engine)

Measured on the default 1350x681 client window (normal five-editor layout,
0-1000 grid). The helper reports `PROPERTIES TAB: <tab>`, `MAXIMIZED AREA`,
editor rects and the active object's `materials=[...]` / `material_info`.
Treat those helper facts as authoritative over guesses.

## Restore first if the layout is maximized
If the helper prints `MAXIMIZED AREA` or `LAYOUT WARNING`, the fixed narrow
positions below do not apply. Restore the normal layout FIRST: click the
"Back to Previous" button at the top-left of the maximized editor (or, with
the pointer over the big editor, `key space` -> "Maximize Area" toggles it
back) and `look`. Do NOT maximize Properties as a way to reach Material.

## Open the Material tab (normal layout)
1. In the narrow Properties editor (grid roughly x 867-1000) find the tab
   icon row just under the Outliner (about grid y 210 on the default layout).
   If the sphere **Material** icon is not visible, put the pointer over the
   row at about (930,210) and `scroll` with `dy:-2` two or three times.
2. `click` the **Material** sphere icon where the screenshot shows it
   (default 1350x681 layout: grid about **(920, 213)**; the icon row is around
   y 200-220 and x 860-980; helper must then show PROPERTIES TAB: MATERIAL.
   Do NOT use image pixel coordinates like 1210,140 — the grid is 0..1000). `look`.
3. Objective check: helper shows `PROPERTIES TAB: MATERIAL`. If it shows
   another tab (e.g. RENDER), the click missed: do not click the same spot
   again — find the sphere icon in the screenshot, or scroll once more.
   After two identical clicks with no helper fact change, the feedback names
   the exact open tab and the missing controls; adapt instead of repeating.
4. Only now use the narrow-panel positions below.

## Give a new object a material
0. FIRST read the helper `ACTIVE:` line. Objects created from Add menus
   (Add Cube, Add Circle, ...) have `materials=[]` and need **New**. The
   startup Cube ALREADY has `materials=[Material]` (`#E7E7E7`): do NOT click
   New for it — that button is the unlink "X" and removes the material. Go
   straight to step 2 to recolour its existing material.
1. Empty material slot: `click` **New** at about (934,412) -> `wait_until_changed`.
   Blender creates "Material" (or "Material.001") with the Blender Render
   layout: slots, Preview, **Diffuse**, Specular, ...
2. `click` the **Diffuse** colour bar at about (900,772) (light rectangle
   below the Preview sphere) -> `wait_until_changed`. A colour picker opens.
3. `click` **Hex** at about (896,620) -> the slider row becomes a field
   `Hex: E7E7E7`.
4. `click` the hex field at about (881,674), `hotkey ["control","a"]`, `type`
   the six hex digits WITHOUT `#` (e.g. `8B3A2E`), `key return`.
5. **Confirm** by left-clicking the Properties label spot at about (897,846)
   (just below the popup, next to the Specular row). Verified in 2.79: this
   closes the popup and keeps the colour. Never click an empty viewport spot
   here (left click places the 3D cursor) and never press `escape` while the
   picker is open (escape cancels the change).
6. `look`: the swatch shows the colour and the helper's `ACTIVE:` line shows
   `material_info=[Material=#8B3A2E]` (or the object's material name).
7. Optional rename: `double_click` the material name in the slot list (about
   930,326), `hotkey ["control","a"]`, `type` the new name, `key return`.

Popups need a moment: put `wait_until_changed` (timeout 3000) after clicking
Material, New and Diffuse, or split into two turns:
turn A = [scroll/click Material tab, wait, (click New, wait,) click Diffuse
bar, wait, click Hex, wait, look]; turn B = [click hex field, Ctrl+A, type
hex, return, click Properties label (897,846), look].

## Show the colours in the 3D viewport
- Tapping `z` toggles Wireframe <-> Solid directly (helper
  `VIEW3D: shading=`); Solid shows grey geometry, not materials.
- With the pointer over the viewport, `hotkey ["shift","z"]` = Toggle
  Rendered Shading (helper shows `VIEW3D: shading=RENDERED`). In 2.79 the
  default Blender Render preview shows the real diffuse colours and scene
  lights; a small scene refreshes in under ~2 s. Press Shift+Z again to
  return. If a frame is still rendering, `wait_until_changed` or `look`.

## Existing materials and checks
- The helper lists each selected/active object's materials and colours, e.g.
  `material_info=[RoofRed=#8B3A2E]`, and `SCENE:` names every object. Check
  what is already coloured before doing work.
- A duplicated object (Shift+D) keeps its material. `+` in the slot list adds
  another slot when one object needs several materials.
- The material is assigned to the ACTIVE object. Wrong active object or wrong
  helper `ACTIVE:` line: select the right object or ask; do not keep clicking.
- Wrong clicks in Properties can collapse the Preview panel or change other
  settings; after a wrong click, `look` and adapt positions to the screenshot.
- "Use Nodes" is not needed for diffuse colours in Blender Render; leave it
  off unless the user explicitly asks for Cycles shading.
- Never use operator search for materials: "material" there means "Create
  Freestyle Stroke Material" / "Move Material", which are not what you want.
