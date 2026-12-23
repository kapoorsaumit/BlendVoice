---
name: materials
summary: Create materials, set diffuse colours by hex and show them in the viewport in Blender 2.79 (verified pointer flow for the default 1350x681 window).
when: material, materials, color, colour, paint, gold, shiny, texture, diffuse, hex, shade, shading, red, blue, green, brown, yellow, appear, look like, metal, metallic, cream
---

# Materials and colours (Blender 2.79, Blender Render engine)

Verified in real Blender 2.79 with the factory-startup window (1350x681, 0-1000
grid over the Blender window). The Properties editor is narrow (grid x 867..1000),
so its tab row only shows the first few tabs until you scroll it.

## READ THE SCREEN FIRST
All numbers below are hints for the DEFAULT layout (normal five editors,
Properties narrow). Before every click, find the control in the screenshot
(the Diffuse row is the colour swatch next to the text "Diffuse"). If the
Properties editor fills the window - a "Back to Previous" button at the
top-left, no 3D viewport visible - the layout is MAXIMIZED: restore it first
(pointer over that editor -> `space` -> "Maximize Area" -> `return`, or click
"Back to Previous") and `look`. The helper also prints `LAYOUT WARNING` when
an editor is maximized. NEVER run the New/Diffuse/Hex steps while the layout
is maximized: those fixed positions only exist in the restored narrow panel.

## Open the Material tab of the active object (Object Mode) — VERIFIED ROBUST ROUTE
Ctrl+Space does NOT reach Blender on Windows (the IME swallows it), and
scrolling the narrow tab row is easy to get wrong. Use **Maximize Area**
instead (verified in real Blender 2.79):
1. Move the pointer over the Properties editor (e.g. 930,500).
2. `key space` → type "Maximize Area" → `key return`. The Properties editor now
   fills the window (only the Info bar stays at the top).
3. In the maximized Properties the tab row is at grid y≈54; the **Material**
   tab (sphere icon) is at ≈ (162,54). `click` it → `look`. Objective check:
   the helper line `PROPERTIES TAB: MATERIAL` appears.
4. Restore the layout IMMEDIATELY: pointer over the Properties area → `key space` → type
   "Maximize Area" → `key return` → `look`. The five editors must be back
   (helper EDITORS shows VIEW_3D/PROPERTIES/OUTLINER/TIMELINE and no LAYOUT
   WARNING) and `PROPERTIES TAB: MATERIAL` stays. Only now continue.
5. Continue with the verified narrow-panel positions below (New ≈ 934,412,
   Diffuse bar ≈ 900,772, Hex tab ≈ 896,620, hex field ≈ 881,674, confirm at
   ≈ 897,846).
6. Objective check: the helper's `ACTIVE:` line shows `materials=[...]` /
   `material_info=[Name=#RRGGBB]` and `PROPERTIES TAB: MATERIAL`.

Legacy scroll route (only from the fresh startup Render context): scroll at
(930,207) with dy=-2 exactly 2–3 times in total, then click (937,205). Every
extra scroll shifts the icons, so do not mix many scrolls and clicks; prefer the
Maximize Area route above.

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
