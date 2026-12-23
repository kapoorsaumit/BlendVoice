---
name: prop-modeling
summary: Build low-poly, real-world-scale props (like the White Chapel prop pack) in Blender 2.79 from primitives, with colour per part and 2-6 materials per object.
when: prop, props, game asset, asset, object, small object, lantern, candle, bucket, broom, cupboard, chalkboard, book, paper, note, jar, jar, watering can, trowel, pencil, ruler, chapel, gothic, white chapel, fbx, level asset, scale model
---

# Low-poly prop modeling (Blender 2.79, White Chapel prop-pack level)

Reference: the White Chapel prop pack (75 FBX props in `E:\blender\chapel\Props`,
`Cleaning Supplies`, `Library and Classroom`, `main hall`, `Priest's Office`,
`Courtyard`, inspected read-only on 2026-12-23 in Blender 2.79). Those props are:

- **Real-world metres**: lantern 0.19 × 0.17 × 0.42; pillar candle 0.07 × 0.08 × 0.17;
  bucket 0.32 × 0.31 × 0.39; broom 0.34 × 0.07 × 1.40; watering can 0.60 × 0.24 × 0.34;
  cupboard 1.16 × 0.60 × 1.88; chalkboard 0.32 × 0.23 × 0.02; book 0.16 × 0.23 × 0.03;
  cloth 0.46 × 0.31 × 0.03; metal box 0.41 × 0.28 × 0.25; jar 0.16 × 0.16 × 0.24.
- **Low poly**: chalk 24 verts; pencil 104; chalkboard 272; candles 456; bucket 766;
  watering can 850; lantern 1,012 verts / 758 polys; cloth 2,378; cupboard 2,984
  across **3 objects** (body, left door, right door); metal box 3 objects
  (box, lid, swing hasp). Budget: tiny props < 200 verts, small 300–800,
  medium 800–1,500, large 1,500–3,000.
- **2–6 materials per prop** (wood, iron, brass, glass, wax, paper, cloth,
  slate, leather...), flat colours — no texture nodes, no UV unwrapping needed.
- **Multiple parts stay separate objects** (doors, lids, hasps). Do not depend
  on joining or renaming — they were NOT working via operator search / keys in
  the 2.79 probe: `Add Bevel Modifier`, `Add Subdivision Surface Modifier`,
  `F2` rename and Ctrl+J join did nothing there. Build each part as its own
  object; the Outliner/SCENE list shows Cube.001, Cylinder.002, ...

## Verified building blocks (real Blender 2.79, factory startup)

Create primitives with operator search (pointer over the 3D viewport: `space` →
type → `return`). Default sizes at the 3D cursor (keep the cursor at the origin —
never left-click the viewport):

| Primitive | Search text | Default size / mesh | Notes |
|:--|:--|:--|:--|
| Cube | `Add Cube` | 2 × 2 × 2, 8 verts | slabs, boxes, posts |
| Cylinder | `Add Cylinder` | 2 × 2 × 2, 64 verts / 34 polys | radius 1, height 2, 32 sides |
| Cone | `Add Cone` | 2 × 2 × 2, 33 verts / 33 polys | base radius 1 at z=-1, tip z=+1 |
| Torus | `Add Torus` | 2.5 × 2.5 × 0.5, 576 polys | rings/handles; heavy, use sparingly |
| UV Sphere | `Add UV Sphere` | 2 × 2 × 2, 482 verts | big; use for knobs only (scale tiny) |
| Plane | `Add Plane` | 2 × 2 flat | sheets of paper |
| Circle | `Add Circle` | 2 × 2 ring of edges, 32 verts | polygons (F9 Vertices) |

A new primitive is **active and selected**, so shape and colour it immediately
before adding the next part. Scale/rotate/move it in Object Mode with typed
sequences (dims = size × scale):

- Cube part: `s x <sx> return`, `s y <sy> return`, `s z <sz> return`,
  `g x/y/z <n> return` (negative numbers use `-`).
- Cylinder of radius r and height h: `s x r return`, `s y r return`, `s z (h/2) return`.
- Cone of base radius r and height h: `s x r return`, `s y r return`, `s z (h/2) return`
  (tip is up). `r x 1 8 0 return` flips it (tip down).
- Torus ring of diameter d: `s <d/2.5> return`; rotate with `r x/y/z <deg> return`.
- Cone and torus are created around the cursor at origin: `g z <z> return` lifts
  them so their centre sits at z (cone centre is midway between base and tip).

Flat shading is the default; `space` → "Shade Smooth" works on cylinders/cones
when a rounded look is wanted (for wax, buckets, jars). Shade flat for wood,
iron and paper. Always end the batch with `look`.

## Build order (per prop)

1. **Plan the part list and numbers** from the target size table above: every
   part = primitive + scale + position + material name + hex.
2. For each part, in one batch: add primitive (search), type the S/R/G
   sequences, then colour it (below). Keep batches ≤ 12 actions; put the add
   primitive in its own batch when the numbers depend on the new object's name.
3. Start with the biggest mass (body/walls), then add secondary masses (lid,
   roof, spout, bristles), then thin details (bands, posts, handles, wick/flame).
4. Finish with `look` in Rendered shading (`hotkey ["shift","z"]`) to check
   cream/amber/wood colours, then report dimensions from the helper.

## Materials per part (verified narrow-panel flow)

The object just added is active and has no material. With the Properties editor
in the restored (narrow) layout:

- Positions like New (934,412), Diffuse (900,772), Hex (896,620), hex field
  (881,674) and the confirm spot (897,846) are for the NORMAL narrow layout
  only. If the screenshot or the helper's LAYOUT WARNING shows a maximized or
  different layout, restore it (operator search "Maximize Area" over the big
  editor, or "Back to Previous") or locate the controls in the screenshot.
- Turn A: `click` **New** (934,412) → `wait_until_changed` → `click` **Diffuse**
  bar (900,772) → `wait` → `click` **Hex** tab (896,620) → `wait` → `look`.
  (If the Properties tab is not on Material yet, first do the Maximize-Area
  route from `materials.md`: pointer over Properties 930,500 → `space` →
  "Maximize Area" → `return` → click sphere tab (162,54) → `space` →
  "Maximize Area" → `return`.)
- Turn B: `click` hex field (881,674) → `ctrl+a` → `type` the 6 hex digits →
  `return` → `click` the Properties label (897,846) → `look`.
- Parts that share a colour still need their own New + hex (each new object has
  no material). Keep one material per part; that matches the 2–6 material slots
  of the Chapel props.

Chapel palette (hex): dark walnut wood `4A2F1D`, oak `8B5A2B`, iron `2A2A2E`,
aged brass `C9A24B`, copper `B87333`, amber glass `E0A32E`, blue glass `6FA8DC`,
cream wax `F2E6C9`, candle flame `FFC93D`, parchment/paper `E8DCC0`, ink/seal
`7A2E2A`, slate chalkboard `2F3A3A`, chalk `F4F4F0`, crimson cloth `8C2F2F`,
cream cloth `D9C9A3`, leather `5B3A26`, brick `7B3F2A`, terracotta `B5643C`,
herb green `4F8A5B`, charcoal `141414`.

## Quality checklist (the "Chapel level" bar)

- Overall dimensions match the target size table (± 10 %).
- Every part is a separate, named-in-Outliner object (Cube.001, Cylinder.001...),
  coloured (helper `ACTIVE: ... material_info=[#hex]` after selecting it).
- 5–15 parts, 100–3,000 verts total, 2–6 distinct colours, no floating parts.
- Small gaps (0.002–0.01 m) between lid/body/door are fine and read as detail.
- Verify in Rendered shading; then save (`Ctrl+S`) if asked.
- Keep the pointer out of the viewport left-click (it moves the 3D cursor and
  new parts would be born there instead of at the origin).
