# Checkpoint 1 — BlendVoice base, Blender control and voice

_Status of Phase 1 (Base) and Phase 2 (Control) gates for the BlendVoice agent.
Labels: **real Blender** = verified by injecting real input into Blender 2.79
and reading the read-only helper + screenshots; **scripted planner** = the
agent loop ran for real but the vision "model" replies were a fixed test
script (FakeAdapter), so model reasoning & vision were not exercised; **not
tested** = not exercised.

---

## 1. What was built and what is verified

**Product:** a voice-and-screen agent that drives Blender 2.79 through visible
mouse/keyboard input only (`src/blendvoice/`), forked from Freefall (MIT,
pinned `67d375713405aab12cea4bc5eadab121d822af71`). Launch via OS is allowed;
every edit is mouse/keyboard.

Verified in **real Blender 2.79** with the **scripted planner** (loop,
safety gate and real input are full-fidelity; the "model" is scripted):

- **Add a cube** via Space operator search — done (run `...174035`).
- **3D house** — done (run `...184040`, 33 turns, 94 s): cream walls
  4.8×3.6×2.6 `#F2E3C6`, pyramid roof 5.374×4.243×1.7 `#8B3A2E` (5 verts, 4
  polys), door `#6B3E26`, two windows `#7EC8E3`, chimney `#7B3F2A`, ground
  `#4F8A5B`. Every hex verified via the helper's `material_info` and the
  rendered Shift+Z screenshot.
- **Island map** — done (run `...202848`, 21 turns, 59 s): water plane
  `#2E86C1`, raised green island `#5C9E5A`, rock mountain `#7A6A58`, blue
  river `#2E86C1`.
- **Gold star** — done (run `...201100`, 15 turns, 20 s): 10-vertex
  alternating star, 20 verts / 30 edges / 12 polys, thickness 0.3, `#D4A017`.
- **Stop gate (Phase 1)** — done (runs `...203533`, `...203537`): Stop during
  a long mouse drag → state `stopped` in ~30 ms, stop event recorded, held
  mouse button released, queued replies cleared (no `done` executed). Stop
  during an unfinished grab → tagged Escape cancels the operation and Blender
  accepts clean input afterwards (cube location edits verified after).

**Unit tests** — 47 pass (`pytest tests/test_blendvoice.py`): coordinates,
pricing/peak/budget ledger, action parsing/validation, safety gate (incl. the
new Ctrl+N-in-Edit-Mode rule), skill selection against the real `skills/`,
helper-status parsing incl. `material_info`, DeepSeek adapter payloads and key
routing.

**Not tested:** live DeepSeek vision calls, real speech→model→Blender
end-to-end, and live confirmation dialogs — no `DEEPSEEK_API_KEY` was
available on the machine, so model-driven runs are `not tested`. faster-whisper
model download and real-mic ASR are `not tested` yet.

## 2. How the agent drives Blender 2.79 (protocol + skills)

- Coordinates are a 0–1000 grid over the captured Blender window, converted to
  physical pixels (DPI-aware). Actions: `launch_blender, focus, move, click,
  double_click, right_click, drag, scroll, key, hotkey (modifiers: control,
  shift, option), type, sequence, wait_until_changed, look, say, ask, done`.
  Batches are 1–12 actions; every batch must end with `look`/`ask`/`done`.
- Priority: typed numeric shortcuts → operator search (Space, not F3) → menus
  → clicks → freehand drag. Confirmations/cancellations of unfinished
  grab/rotate/scale happen before any other shortcut.
- `skills/*.md` (16 files) are loaded only when relevant by keyword scoring;
  the verified house, map and star/materials recipes live there with exact grid
  coordinates for this 1350×681 window.
- The optional read-only helper reports mode, active object, materials
  (diffuse hex), selection, editor rects, shading and 3D cursor; the agent
  works without it via screenshots.
- `sequence` runs a keyboard batch that Stop can interrupt between keys.

## 3. Failures found and fixed (all real Blender)

1. **`wait_until_changed` killed runs.** A click on an already-active tab
   timed out repeatedly; each timeout was counted as a failure level 3, stopping
   runs (run `...181000`). Fixed: timeouts are now a passive `wait_timeout`
   event, not a failure.
2. **Ctrl+N treated as New File.** The scripted roof cleanup uses Ctrl+N in
   Edit Mode (= Recalculate Outside in 2.79); the gate asked the user, the CLI
   denied, and runs derailed (run `...181150`). Fixed: Ctrl+N is allowed when
   the helper confirms `EDIT_MESH`; otherwise still confirms.
3. **Alt+A is NOT deselect — it is Play Animation.** Assumed "safe select
   all" (`option+a`, `a`) started timeline playback. Fixed in prompt + skills:
   search operator **"Deselect All"** (the 2.79 name; "Select None" is a 2.8+
   name that silently does nothing) then `a`.
4. **Left click in the viewport moves the 3D cursor, it does not select.**
   Closing the colour picker by clicking empty viewport moved the cursor, so
   all later Add-primitives were born off-origin (run `...182252`). Fixed:
   right click selects in the viewport; the picker is closed by clicking the
   Properties label (897,846) — verified that the hex sticks and the cursor
   stays put; left clicks that land in the viewport are followed by
   "Snap Cursor to Center".
5. **First keys after launch were swallowed.** Blender ignores injected keys
   for ~1 s of startup (run `...182252`). Fixed: wait for helper-ready + 2 s
   settle before the first batch.
6. **Extrude axis quirk (verified).** `e z 0.5` on a filled face moved along
   **X** here; `e y` along Y; only `e 0.5` (no axis) went up. On an unfilled
   edge ring `e z 1.7` did go up (house roof). Fixed in skills/prompt: fill
   the loop with `f` first, then extrude without an axis letter.
7. Colour flow tightened: Material tab row must be scrolled (930,207); New is
   clicked only when the object has `materials=[]` (the startup Cube already
   has a material; New there is the unlink X).

## 4. Safety, privacy and spending

- Gate before every action: blocks Windows key / Alt+Tab / Ctrl+Alt+Del;
  confirms quit, Ctrl+O/N with unsaved changes, Ctrl+S overwrite, deleting
  everything, and unknown-helper deletes. Nothing is sent unless Blender is
  foreground; a user's mouse/keyboard in Blender pauses the session.
- Typed text cannot address a shell, add-ons, factory reset or other apps;
  there is no file-writing action by construction.
- The helper is read-only (no edit operators, no exec/eval, no network) and
  optional.
- Network: the DeepSeek key is sent only to `api.deepseek.com`; a custom base
  URL requires a separate `BLENDVOICE_API_KEY`. Audio stays local and is
  deleted after transcription; screenshots go to the provider once.
- Spending: default daily cap $1 (`DailyBudget` persisted at
  `~/.blendvoice/budget.json`); per-request cost shown from streamed usage;
  `estimate_upper_bound` preflight rejects requests that would exceed the cap.
  Scripted runs record `simulated` costs (FakeAdapter usage) so the ledger was
  not charged during tests.

## 5. Measurements, recordings and next steps

- Runs recorded under `~/.blendvoice/runs/` (screenshots, `events.jsonl`,
  final verification). Scripted-planner timings (cold Blender start included):
  cube ~45 s / 6 turns; star ~20 s / 15 turns; house ~95 s / 33 turns; map
  ~59 s / 21 turns. Stop-to-`stopped` ~30 ms.
- Open items before Phase 3 (Voice): provide a `DEEPSEEK_API_KEY` and run a
  live vision-driven house/map; download the `base.en` STT model and test the
  mic; run the UI smoke test (bar opens, no-key message, typed input, Stop);
  re-run the 18 acceptance test scenarios (10× and 3×) and publish the table;
  then push the `blendvoice` branch to the public repo (currently local only).

_All results above are labelled honestly; every failure is reported in
section 3 with its recording id._