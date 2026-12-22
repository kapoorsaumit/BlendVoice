---
name: materials
summary: Create materials, set diffuse colours by hex and show them in the viewport in Blender 2.79 (verified pointer flow for the default 1350x681 window).
when: material, materials, color, colour, paint, gold, shiny, texture, diffuse, hex, shade, shading, red, blue, green, brown, yellow, appear, look like, metal, metallic, cream
---

# Materials and colours (Blender 2.79, Blender Render engine)

Verified in real Blender 2.79 with the factory-startup window (1350x681, 0-1000
grid over the Blender window). The Properties editor is narrow (grid x 867..1000),
so its tab row only shows the first few tabs until you scroll it.

## Open the Material tab of the active object (Object Mode)
1. Move the pointer to the Properties tab row (≈ 930,207) and `scroll` with
   `dy=-2` two or three times. The tab row scrolls left; the **Material** tab
   (sphere icon, ≈ 937,205) becomes visible between Object Data and Textures.
   Scrolling further stops at the end; it does not hide the tab again.
2. `click` the Material tab (≈ 937,205).
3. Objective check: the helper's `ACTIVE:` line shows `materials=[...]` /
   `material_info=[Name=#RRGGBB]`.

## Give a new object a material
0. FIRST check the helper's `ACTIVE:` line. Objects created from Add menu
   (Add Cube, Add Circle, ...) have `materials=[]` and need **New**. The default
   startup Cube ALREADY has `materials=[Material]` (`#E7E7E7`): do NOT click
   New for it — that button is then the unlink "X" and removes the material.
   Go straight to step 2 and recolour the existing material.
1. Open the Material tab (above). An object without material shows an empty
   slot and a **New** button at ≈ (934,412). Click it → Blender creates a
   material named "Material" (or "Material.001") with the Principled-free
   Blender Render layout: slots, Preview, **Diffuse**, Specular, Shading...
2. Click the **Diffuse** colour bar at ≈ (900,772) (a light rectangle under
   the Preview sphere). A colour-picker popup opens to the left of it.
3. In the picker click **Hex** at ≈ (896,620) (next to RGB and HSV). The
   slider row turns into a field reading `Hex: E7E7E7`.
4. Click that hex field at ≈ (881,674), `hotkey ["control","a"]`, `type` the
   six hex digits WITHOUT `#` (e.g. `8B3A2E`), press `return`.
5. **Confirm** the colour by left-clicking the Properties label spot at
   ≈ (897,846) (just below the picker popup, next to the Specular row). Verified
   in real 2.79: this closes the popup, keeps the hex colour, and does NOT move
   the 3D cursor. Do NOT click an empty viewport spot (that places the 3D
   cursor and later objects spawn there) and do NOT press `escape` while the
   picker is open (escape cancels the colour change back to the old value).
6. `look`: the Diffuse swatch now shows the colour (e.g. dark red) and after
   the next helper write `ACTIVE: ... material_info=[Material=#8B3A2E]`.
7. Optional rename: `double_click` the material name in the slot list
   (≈ 930,326), `hotkey ["control","a"]`, `type` the new name, `return`.
8. Popups need a moment: put a `wait_until_changed` (timeout 3000) after
   clicking the Material tab, after New and after the Diffuse bar, or end the
   batch with `look` and continue in the next turn. A good two-turn split is:
   turn A = [click Material tab, wait, (click New, wait,) click Diffuse bar,
   wait, click Hex, wait, look]; turn B = [click hex field, Ctrl+A, type hex,
   return, click Properties label (897,846), look].

## Show the colours in the 3D viewport
- In this 2.79 build, tapping `z` toggles **Wireframe ↔ Solid** directly
  (helper `VIEW3D: shading=`); Solid shows only grey geometry, not materials.
- Press `hotkey ["shift","z"]` with the pointer over the viewport = operator
  "Toggle Rendered Shading" (helper shows `VIEW3D: shading=RENDERED`). The
  default Blender Render engine previews the real diffuse colours and scene
  lights; a small scene refreshes in under ~2 s. Press Shift+Z again to return.
- If a preview frame is still rendering, `wait_until_changed` or `look` again.

## Existing materials
- The helper lists each selected/active object's materials and colours, e.g.
  `material_info=[roofred=#8B3A2E]`, and `SCENE:` names every object. Use it to
  check what is already coloured before doing work.
- A duplicated object (Shift+D) keeps its material. `+` (the plus button in
  the slot list) adds another slot when one object needs several materials.

## Rules
- The material is assigned to the ACTIVE object. If a click went to the wrong
  editor or the wrong object is active, stop, check the helper's `ACTIVE:`
  line, reselect the object and look again.
- Avalanche warning: clicking random positions in the Material context can
  collapse the Preview panel or change other settings. After a wrong click,
  `look` and adapt positions to the new screenshot instead of repeating blindly.
- "Use Nodes" is not needed for diffuse colours in Blender Render; leave it
  off unless the user explicitly asks for Cycles shading.
- Never use operator search for materials: "material" there means "Create
  Freestyle Stroke Material" / "Move Material", which are not what you want.
