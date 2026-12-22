---
name: arrows-diagrams
summary: Build arrows, flow diagrams and labelled 3D diagrams from primitives, text and curves in Blender 2.79.
when: arrow, arrows, diagram, chart, flowchart, graph, label, labels, annotation, pointer, explain, schema, map, legend, box, connect, line, process
---

# Arrows and diagrams (Blender 2.79)

Everything is built from primitives via operator search (pointer over viewport,
`key space`, type, `return`). Work in Top view for flat diagrams or Front view
for upright boards. Place parts with typed G/R/S.

## Arrow lying flat (Top view)
- Shaft: "Add Cylinder" → Edit Mode (`tab`), scale across section and length:
  `s`, `0`, `.`, `0`, `5`, `return`; `s`, `z`, `2`, `return`; rotate to lie along
  Y: `r`, `x`, `9`, `0`, `return`; `tab`. Move it up 0.05 so it sits on the board:
  `g`, `z`, `0`, `.`, `0`, `5`, `return`.
- Head: "Add Cone" → `tab`, `s`, `0`, `.`, `1`, `2`, `return` (base radius),
  `s`, `z`, `1`, `.`, `5`, `return` (length), `r`, `x`, `minus` ... simpler:
  use search "Add Cone", leave default (points +Z). Rotate to +Y:
  `r`, `x`, `-`, `9`, `0`, `return`. Position at the shaft's end with G.
- Duplicate the arrow (`shift+d`, `escape`, then G) for repeated arrows.
- Colour arrows with a material (see materials skill).

## Arrow built from a curve
"Add Circle" (Bezier) in Top view → Curve tab → Geometry → Bevel Depth 0.06
makes a tube ring. For an arrow, a cylinder shaft plus cone head is faster.

## Boxes, labels and titles
- Box: "Add Cube" → Edit Mode → `s`, `x`, `1`, `return`; `s`, `y`, `0`, `.`, `6`,
  `return`; `s`, `z`, `0`, `.`, `0`, `5`, `return`; `tab`. Duplicate for steps.
- Label: "Add Text" → replace the text (see text-curves skill) → `r`, `x`, `9`, `0`,
  `return` to stand it up facing the camera → S to size → G to place just in
  front of the box (move slightly toward the camera along -Y).
- Title: larger text placed above the diagram.

## Layout discipline
1. Decide coordinates first (e.g. steps at x = -3, 0, +3, all y = 0, z = 0.05).
   Typed transforms hit exact positions; freehand dragging does not.
2. Build one arrow completely, check it with `look`, then duplicate.
3. Overlapping text and boxes are the usual failure: keep text a little in front
   of the surface (y - 0.02) and use the helper dimensions to check.
4. Switch to a 3/4 view at the end to prove the scene is truly 3D.
