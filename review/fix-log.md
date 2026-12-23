# Offline fix log (branch `fix/pre-live`, base `27ab082`)

Tests: UNIT = fake-input unit tests in `tests/test_blendvoice.py`; BLENDER BG =
`blender.exe -b --factory-startup --python <disposable script>`; REPLAY = saved
run replies through new code with fake input; MODEL ONLY = saved facts only.
No live desktop input was sent during this pass. Labels: FIXED OFFLINE (proved
by UNIT/REPLAY/BLENDER BG, not a live pass), NEEDS LIVE CHECK, NOT REPRODUCED,
NOT DONE.

| ID | Cause | Change | Test | Label | Commit |
|----|-------|--------|------|-------|--------|
| 1.1 | Helper had no Edit Mode mesh selection counts; prompts/skills recommended non-existent "Deselect All" search and fragile `a` after `tab`. | Added read-only `edit_selection` (bmesh `verts/edges/faces` selected+total) to helper; `helper_status.summarize` prints counts + count-based `a` rule; updated `prompt.py`, `selecting.md`, `stars-gears.md`, `edit-mode.md`, `extrude-inset-bevel.md`, `house.md`, `map-terrain.md`; short 10-vertex circle star recipe (Checker Deselect, scale 0.45, `a,a`, `f`, extrude 0.3); documented bundled Extra Objects "Simple Star" disabled at factory startup and `innter_radius` typo. | UNIT `test_summarize_edit_selection_counts_and_rule`, `test_prompt_and_skills_count_based_selection_and_star_recipe`; BLENDER BG: helper `_edit_selection` returned 10/10 -> a 0/10 -> a 10/10, checker 5/10, scale 5/10, a,a 10/10, extrude one object dims 1.902x1.809x0.3 20v/12p; Extra Objects off at factory startup, after enable 5-point Star 22v/30p dims 1.809x1.902x0.3 (`innter_radius` spelling required). | FIXED OFFLINE (live selection use still NEEDS LIVE CHECK) | see below |
