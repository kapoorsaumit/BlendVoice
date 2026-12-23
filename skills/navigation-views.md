---
name: navigation-views
summary: Move the 3D view (front/top/right, frame, zoom, orbit) in Blender 2.79 with Numpad keys or verified operator-search names.
when: view, views, camera, perspective, ortho, orthographic, front, top, right, side, frame, zoom, orbit, pan, rotate view, navigate, angle, look at, closer, far away
---

# Views and navigation (Blender 2.79)

Put the pointer over the 3D Viewport first (e.g. `move` to 430,470): keyboard
keys only act in the editor under the pointer.

## Numpad keys — reliable, use these first
`key` with one of: `numpad1` Front, `numpad3` Right, `numpad7` Top, `numpad9`
Back (Ctrl+numpad1), `numpad5` toggle perspective/orthographic, `numpadperiod`
frame the selected object, `numpad0` camera view. (Blender treats Numpad1/3/7 as
orbit steps: pressing numpad7 from a tilted view gives Top view directly.)

## Operator search — only these names exist (measured in 2.79)
`key space` → `type` → `key return` with the pointer over the 3D viewport:
- "View All" — fit the whole scene in the view (the 2.8x name "Frame All"
  does NOT exist and shows an EMPTY list → no visible change)
- "View Selected" — frame the selected object (not "Frame Selected", which is
  Camera Fit Frame to Selected)
- "View Camera", "View Orbit", "Zoom View", "View Pan", "Center View to Cursor"

**Do NOT search "View Front", "View Top", "View Right", "Frame All" or "Frame
Selected"**: in 2.79 operator search those show an EMPTY result list and Enter
does nothing (the run stops with "No visible change after ... 'View Front'").
Use the Numpad keys above for Front/Top/Right.

## Mouse
- Scroll wheel zooms at the pointer: `scroll` x y dy.
- Middle-button drag orbits: `drag` with `"button":"middle"`.

## Workflow
- Front view (`numpad1`) is best for roofs/height; Top view (`numpad7`) for
  floor plans, room layouts and maps.
- After a view change the viewport may animate briefly; `look` once afterwards.
- Never send view keys while a transform (G/R/S/E) is active; `escape` first.
- For a 3/4 final check: `numpad1`, then `key numpad6` twice (orbit right) and
  `key numpad8` once (orbit up).
