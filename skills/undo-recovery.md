---
name: undo-recovery
summary: Undo, redo and recover from a wrong or unfinished Blender 2.79 operation.
when: undo, redo, mistake, wrong, recover, revert, cancel, escape, fix, back, history, unfinished, stuck
---

# Undo and recovery (Blender 2.79)

## Undo / redo
- Undo the last step: `hotkey ["control", "z"]`.
- Redo: `hotkey ["control", "shift", "z"]` (Ctrl+Y also works in 2.79).
- Undo History: operator search "Undo History" (or Edit → Undo History) lists
  the steps; click the one to return to (menu items are normal left clicks).
- Undo is per-scene and survives mode switches. Blender's default undo steps
  are limited (32 in 2.79); many tiny operations can push older steps out.

## Cancel an unfinished operation
- Grab/Rotate/Scale, Extrude, Inset, Bevel, Loop Cut, Knife: press `escape`
  (or right click) to cancel. Do this before any other shortcut — otherwise the
  next click or key confirms the operation.
- If an operator popup (F9 "Last Operation" panel) is open, move the pointer
  back over the viewport without clicking, or press `escape` to close it. Do not
  left-click an empty viewport spot: that places the 3D cursor.

## Check state before acting
The helper line reports `mode=`, `operation_active=`, the active object's
mesh vertex/edge/face counts, dimensions and materials. A dims value of 0 on
Z for a "solid" means it is still flat. `look` after a fix before saying done.

## When the viewport or UI is in an unknown state
1. `escape` once or twice (closes menus, popups, cancels the active tool).
2. If the pointer might be outside the viewport, move it to the viewport
   centre (use the helper's VIEW_3D editor rect).
3. Check the helper; if the helper is not running, take a `look` and read the
   editor layout (Outliner top-right, Properties right, Timeline bottom) from
   the screenshot.
4. Do not press Ctrl+Z blindly: it only helps when BlendVoice made the last
   change and the user has not taken over the mouse or keyboard since.
