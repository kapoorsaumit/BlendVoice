---
name: chapel-props
summary: Step recipes for White Chapel-style low-poly props (lantern, candles, bucket, broom, watering can, cupboard, chalkboard, book, metal box, jar, paper, pencil, chalk, ruler) at real-world metre scale in Blender 2.79.
when: chapel, white chapel, gothic, lantern, candle, votive, pillar candle, wall lantern, bucket, broom, watering can, trowel, cupboard, cabinet, chalkboard, blackboard, chalk, hymnal, book, registry, note, paper, receipt, metal box, latch, jar, pot, pencil, ruler, lollipop, cloth, rag, prop, props, asset
---

# White Chapel prop recipes (Blender 2.79, real-world metres, low poly)

Sizes and poly budgets come from inspecting the White Chapel prop pack
(`E:\blender\chapel\Props`, 34 FBX files, read-only). Read `prop-modeling.md`
first for the primitive sizes, scale formulas, the colour flow and the palette.
Every part below is its own object, shaped with typed Object-Mode transforms
right after `Add ...`, then coloured immediately (it is the active object):

- colour turn A: `click` New (934,412) → wait → `click` Diffuse (900,772) → wait
  → `click` Hex (896,620) → wait → `look`
- colour turn B: `click` hex field (881,674) → `ctrl+a` → `type` hex → `return`
  → `click` Properties label (897,846) → `look`
- Materials must already be on the Material tab: if not, use the short normal-layout
  `materials.md` flow (scroll the narrow Properties tab row, click the sphere icon
  where the screenshot shows it, check helper `PROPERTIES TAB: MATERIAL`). Never
  maximize Properties.
- `shift+d`, `escape`, `g <axis> <n> return` duplicates a finished, coloured part.

## 08_Lantern — target 0.19 × 0.17 × 0.42 (iron + amber glass + candle)
1. Base slab: Add Cube → `s x 0.07`, `s y 0.07`, `s z 0.01`, `g z 0.01` → iron `2A2A2E`.
2. Glass body: Add Cube → `s x 0.05`, `s y 0.05`, `s z 0.10`, `g z 0.13` → amber glass `E0A32E`.
3. Corner post: Add Cube → `s x 0.008`, `s y 0.008`, `s z 0.105`, `g x 0.062`, `g y 0.062`, `g z 0.13` → iron `2A2A2E`.
   Duplicate three times: `shift+d escape g x -0.124 return`;
   `shift+d escape g y -0.124 return`; `shift+d escape g x 0.124 return`.
4. Cap (pyramid-ish): Add Cone → `s x 0.10`, `s y 0.10`, `s z 0.05`, `g z 0.285` → iron `2A2A2E`.
5. Finial ring: Add Torus → `s 0.022`, `g z 0.36` → brass `C9A24B`.
6. Candle: Add Cylinder → `s x 0.022`, `s y 0.022`, `s z 0.04`, `g z 0.085` → wax `F2E6C9`.
7. Flame: Add Cone → `s x 0.012`, `s y 0.012`, `s z 0.018`, `g z 0.145` → flame `FFC93D`.
Result ≈ 0.20 × 0.20 × 0.39 (posts centred ±0.062, glass inside them).

## 08_Pillar_Candle (0.07 × 0.08 × 0.17) and 08_Votive_Candle (0.05 × 0.06 × 0.07)
- Pillar: Cylinder `s x 0.035 s y 0.04 s z 0.075 g z 0.075` wax `F2E6C9` (then
  `space` "Shade Smooth"); wick Cube `s x 0.0025 s y 0.0025 s z 0.008 g z 0.155`
  charcoal `141414`; flame Cone `s x 0.012 s y 0.012 s z 0.017 g z 0.18` `FFC93D`.
- Votive: same three parts scaled down ×0.45: wax Cylinder `s x 0.026 s y 0.03
  s z 0.03 g z 0.03`; wick Cube `s x 0.002 s y 0.002 s z 0.005 g z 0.062`; flame
  Cone `s x 0.008 s y 0.008 s z 0.012 g z 0.076`.

## 02_Bucket — target 0.32 × 0.31 × 0.39 (oak + iron)
1. Body: Cylinder → `s x 0.15 s y 0.15 s z 0.18 g z 0.18` oak `8B5A2B` (Shade Smooth).
2. Top band: Cylinder → `s x 0.158 s y 0.158 s z 0.015 g z 0.33` iron `2A2A2E`.
3. Bottom band: Cylinder → `s x 0.158 s y 0.158 s z 0.015 g z 0.07` iron `2A2A2E`.
4. Handle: Torus → `r x 90 return`, `s 0.13`, `g z 0.36` iron `2A2A2E`.

## 02_Broom — target 0.34 × 0.07 × 1.40 (oak + straw + binding)
1. Handle: Cylinder → `s x 0.015 s y 0.015 s z 0.56 g z 0.84` oak `8B5A2B` (z 0.28..1.40).
2. Bristles: Add Cone → `r x 180 return` (tip down), `s x 0.16 s y 0.035 s z 0.14 g z 0.14`
   straw `D9C9A3` (base up at z 0.28, tip at z 0).
3. Binding: Cylinder → `s x 0.035 s y 0.035 s z 0.02 g z 0.285` crimson `8C2F2F`.

## 04_Watering_Can — target 0.60 × 0.24 × 0.34 (iron/brass)
1. Body: Cylinder → `s x 0.12 s y 0.12 s z 0.125 g z 0.125` iron `2A2A2E` (Shade Smooth).
2. Spout: Cylinder → `s x 0.018 s y 0.018 s z 0.16 r y 55 return g x 0.24 g z 0.20` iron `2A2A2E`.
3. Rose (sprinkler): Cone → `s x 0.035 s y 0.035 s z 0.025 r y 55 return g x 0.39 g z 0.31` brass `C9A24B`.
4. Handle: Torus → `r x 90 return s 0.09 g x -0.13 g z 0.22` iron `2A2A2E`.

## 09_Cupboard — target 1.16 × 0.60 × 1.88 (3 objects: body + 2 doors)
1. Body: Add Cube → `s x 0.58 s y 0.30 s z 0.88 g z 0.94` walnut `4A2F1D`.
2. Plinth: Cube → `s x 0.60 s y 0.32 s z 0.04 g z 0.04` charcoal `141414`.
3. Cornice: Cube → `s x 0.62 s y 0.33 s z 0.04 g z 1.86` walnut `4A2F1D` (top at 1.90).
4. Left door: Cube → `s x 0.275 s y 0.02 s z 0.78 g x -0.285 g y -0.32 g z 0.98` oak `8B5A2B`.
5. Right door: `shift+d escape g x 0.57 return` (keeps oak).
6. Knobs: Add UV Sphere → `s 0.018 g x -0.045 g y -0.35 g z 1.0` brass `C9A24B`;
   duplicate `shift+d escape g x 0.57 return`.

## 14_Chalkboard — target 0.32 × 0.23 × 0.02 (slate + oak frame + chalk)
1. Slate: Cube → `s x 0.14 s y 0.006 s z 0.09` slate `2F3A3A`.
2. Top rail: Cube → `s x 0.16 s y 0.012 s z 0.012 g z 0.10` oak `8B5A2B`; duplicate
   `shift+d escape g z -0.20 return` (bottom rail).
3. Side rails: Cube → `s x 0.012 s y 0.012 s z 0.10 g x 0.148` oak `8B5A2B`; duplicate
   `shift+d escape g x -0.296 return`.
4. Chalk stick: Cube → `s x 0.015 s y 0.006 s z 0.006 g x 0.05 g y -0.02 g z -0.10` chalk `F4F4F0`.

## 06_Hymnal / 01_Registry — target 0.16 × 0.23 × 0.03 (leather + paper + gilt)
1. Cover: Cube → `s x 0.08 s y 0.115 s z 0.015 g z 0.015` leather `5B3A26`.
2. Pages: Cube → `s x 0.074 s y 0.108 s z 0.011 g x 0.008 g z 0.015` paper `E8DCC0` (fore-edge shows on +x).
3. Spine band: Cube → `s x 0.012 s y 0.118 s z 0.017 g x -0.075 g z 0.015` crimson `8C2F2F`.
4. Gilt cross: Cube → `s x 0.004 s y 0.03 s z 0.002 g z 0.032` brass `C9A24B`; add a
   second Cube → `s x 0.018 s y 0.005 s z 0.002 g z 0.032` brass `C9A24B`.
For the bigger Registry / Exercise Book scale x/y by 1.3–1.5 and use plain paper.

## 10_Metal_Box (0.41 × 0.28 × 0.25) + hasp
- Box: Cube → `s x 0.19 s y 0.13 s z 0.08 g z 0.09` iron `2A2A2E`.
- Lid: Cube → `s x 0.20 s y 0.14 s z 0.03 g z 0.20` iron `2A2A2E`.
- Hasp: Cube → `s x 0.02 s y 0.006 s z 0.035 g y -0.146 g z 0.19` brass `C9A24B`.

## 08_Ceramic_Jar — target 0.16 × 0.16 × 0.24 (terracotta)
1. Body: Cylinder → `s x 0.08 s y 0.08 s z 0.085 g z 0.085` terracotta `B5643C` (Shade Smooth).
2. Neck: Cylinder → `s x 0.05 s y 0.05 s z 0.025 g z 0.185` terracotta `B5643C`.
3. Rim: Cylinder → `s x 0.058 s y 0.058 s z 0.012 g z 0.215` oak-brown `8B5A2B`.
4. Lid: Cylinder → `s x 0.052 s y 0.052 s z 0.008 g z 0.235` iron `2A2A2E` (optional).

## Paper props — 05_Office_Memo (0.21 × 0.28), 06_Secret_Note (0.14 × 0.09)
- Sheet: Add Plane → `s x 0.105 s y 0.14 r z 8 return g z 0.002` parchment `E8DCC0`.
- Seal: Cube → `s x 0.03 s y 0.03 s z 0.0008 g x 0.05 g y -0.08 g z 0.004` wax red `7A2E2A`.
- A second smaller sheet on top (`g z 0.005`, cream `D9C9A3`) reads as a stack.

## Small classroom items
- **Pencil** (0.18 long): Eraser Cylinder `s x 0.005 s y 0.005 s z 0.006 g z 0.006` `D98C8C`;
  Body Cylinder `s x 0.005 s y 0.005 s z 0.075 g z 0.086` gold `D4A017`;
  Tip Cone `s x 0.005 s y 0.005 s z 0.01 g z 0.17` wood-pale `D9C9A3`;
  Graphite Cone `s x 0.0018 s y 0.0018 s z 0.004 g z 0.183` charcoal `141414`.
- **Chalk** (0.07 long): Cube → `s x 0.005 s y 0.005 s z 0.035 g z 0.035` chalk `F4F4F0`.
- **Ruler** (0.31 × 0.04): Cube → `s x 0.155 s y 0.02 s z 0.002 g z 0.002` pale wood `D9C9A3`;
  five tick marks Cube `s x 0.001 s y 0.008 s z 0.0006 g x -0.1/-0.05/0/0.05/0.1 g z 0.0042` charcoal `141414`.
- **Lollipop** (0.14 tall): Stick Cylinder `s x 0.003 s y 0.003 s z 0.045 g z 0.045` paper `F4F4F0`;
  Candy UV Sphere `s x 0.025 s y 0.008 s z 0.025 g z 0.115` crimson-pink `C94F6D`.
- **Trowel** (0.08 × 0.04 × 0.32): Handle Cylinder `s x 0.014 s y 0.014 s z 0.06 g z 0.26` oak `8B5A2B`;
  Blade Cone → `r x 180 return` `s x 0.04 s y 0.012 s z 0.10 g z 0.10` iron `2A2A2E`;
  Ferrule Cylinder `s x 0.012 s y 0.012 s z 0.012 g z 0.2` brass `C9A24B`.

## Rules for this quality level
- Everything lives above z = 0 and near the origin; keep parts separate objects.
- 5–15 parts; 2–6 colours; total under ~3,000 verts; Torus only for ring handles
  (it costs 576 polys); avoid UV Sphere except tiny knobs/candy.
- Verify with `hotkey ["shift","z"]` Rendered shading at the end and report the
  helper dims; if a part is off, select it with `right_click` in the viewport and
  check `ACTIVE:` before moving it (`g x/y/z <n> return`).
- These recipes are derived from the measured pack sizes; the primitive sizes and
  the colour flow are verified in real Blender 2.79, the full props are planned
  sequences to follow and check visually (`look` after each part).
