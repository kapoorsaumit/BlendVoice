---
name: navigation-views
summary: Move the 3D view (front/top/right, frame, zoom, orbit) in Blender 2.79 without a numpad.
when: view, views, camera, perspective, ortho, orthographic, front, top, right, side, frame, zoom, orbit, pan, rotate view, navigate, angle, look at, closer, far away
---

# Views and navigation (Blender 2.79)

BlendVoice's keyboard backend has no numpad keys. Use operator search or the
mouse instead of Numpad shortcuts.

1. Put the pointer over the 3D Viewport first (middle of the viewport, clear of
   objects). Keyboard shortcuts only work in the editor under the pointer.
2. Operator search: `key space`, type the view command, `key return`:
   - "View Front", "View Back", "View Right", "View Left", "View Top", "View Bottom"
   - "View Camera" (camera view), "View Perspective/Ortho"
   - "Frame Selected" (needs a selected object), "Frame All"
   - "Orbit Left", "Orbit Right", "Orbit Up", "Orbit Down", "Zoom In", "Zoom Out"
3. Mouse: scroll wheel zooms at the pointer. Drag with the middle button
   (`drag` with `"button": "middle"`) to orbit.
4. After a view change the viewport animates for a moment; use `wait_until_changed`
   or `look` before judging it.

For modelling, Front view is best for roofs/height, Top view for floor plans
and maps. Return to a 3/4 orbit view (e.g. "View Front", then two "Orbit Left"
steps and one "Orbit Up") for the final check so depth is visible.

If the view looks wrong, search "View All" alternatives: "Frame All" always
works in 2.79. Never type view commands while a transform (G/R/S) is active;
press `escape` first.
