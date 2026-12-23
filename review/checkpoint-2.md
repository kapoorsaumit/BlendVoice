# Checkpoint 2 — Voice, live model and the overlay (Phase 3 gate)

_Labels: **real Blender** = real input into Blender 2.79 + helper facts;
**scripted planner** = full agent loop but fixed test replies (no model call);
**live model** = Token Harbor `deepseek-v4.1-flash:free` via the real adapter;
**not tested** = not exercised. Everything here is on the test machine
(Windows 11, 1366×768, 100 % scaling, Blender 2.79)._

---

## 1. What is verified now

- **Live model loop (real Blender + real vision screenshots) — verified**:
  - `say hello` run: 3 turns, 19.8 s, `say: "Hello! Nice to meet you."`, then
    `done` after a fresh verification screenshot; scene untouched. Cost $0.00
    (free tier). Recording `runs/20261222-212857`.
  - `say ready` run: done in 2 turns, 11.9 s (`runs/20261223-002432`).
  - Token Harbor free model `deepseek-v4.1-flash:free`, thinking disabled.
- **Live model limits found & handled**: the free tier is a rolling weekly
  allowance; once used up it returns HTTP 429 (resets 29 Dec 14:28 UTC) and the
  paid ids return 402 (no balance/plan on the account). The app now shows a
  short message with the reset date, does not retry uselessly, and (opt-in
  `BLENDVOICE_FALLBACK_MODEL`) switches model once automatically — verified
  live (`free → 429 → fallback deepseek-v4.1-flash → 402 friendly message`).
- **Live model geometry builds — NOT verified**: the only live attempts
  (`make cube red`, `make a house`) failed *before* the fixes below
  (Material-tab loops). After the fixes only the scripted house run was
  verified. A live vision-driven house is the first test when a key works.
- **Voice input (local STT)**: `faster-whisper 1.2.1`, model `base.en` (int8)
  loaded in 5.5 s and transcribed a SAPI-synthesised WAV
  “Build me a small 3D house with a red roof.” → exact text in 2.8 s.
  **Not tested:** real microphone capture through `Recorder`, and the full
  spoken-command → agent path. TTS (“Speak replies”) not tested.
- **Push-to-talk**: default combo **Alt+Space**. New `PttGuard` low-level
  keyboard hook swallows the main key while its modifier is held (so Windows
  does not open the system menu) and tracks the press itself; verified:
  `pressed=True` on Alt+Space down, `False` on release, hook removed on stop.
  Fallback `BLENDVOICE_PTT_KEY=F8` exists (not live-tested).
- **Tk overlay pill (smoke-tested via script)**: collapsed 392×68 top-centre
  pill, expands to 600×486 with chat feed, folds back; replies typed out in
  the subtitle and chat; `PROPERTIES TAB` etc. unaffected. Soft glow/halo are
  drawn from state (visual look not human-checked).
- **Web input bar** (`web/`, shadcn-structured Vite + React 19 + TS strict +
  Tailwind v4): component `glyph-mound-voice-input.tsx` + demo + `App.tsx`
  that POSTs the finished transcript to the local bridge; `tsc --noEmit` and
  `vite build` pass. The component animates a preset phrase — it is not a real
  microphone; the bridge endpoint `127.0.0.1:8765` (`/health`, `/task`) is
  started by the overlay and unit-tested.
- **Unicode typing**: `type` now pastes text containing characters the layout
  cannot produce via clipboard + Ctrl+V, restoring the old clipboard. Verified
  in real Blender: `Add Text` (operator search) → `tab` (mode `EDIT_TEXT`) →
  typed `café — 日本語 ✓` → helper body `Textcafé — 日本語 ✓` → `tab` back to
  `OBJECT`; `Add Cube` afterwards still works.

## 2. How the agent drives Blender (kept from checkpoint 1 + updates)

- Actions: `launch_blender, focus, move, click, double_click, right_click,
  drag, scroll, key, hotkey, type, sequence, wait_until_changed, look, say,
  ask, done`; 1–12 per batch, ending with `look`/`ask`/`done`.
- Operator search (Space), typed numeric shortcuts, menus, clicks, freehand
  drag last. Right-click selects in the viewport; left click places the 3D
  cursor; picker confirmation at the Properties label (897,846).
- **Material tab robust route (verified)**: pointer over Properties (930,500) →
  `space` → “Maximize Area” → `return`; click the sphere tab at (162,54);
  `space` → “Maximize Area” → `return` restores the layout with MATERIAL open.
  Ctrl+Space is swallowed by the Windows IME and is no longer recommended.
- Helper additionally reports **`PROPERTIES TAB: <RENDER|MODIFIER|MATERIAL|…>`**
  and the 3D cursor warning; its `material_info` lists diffuse hex per object.
- Overlay: top-centre pill with state/cost/last line; click to expand chat,
  typed input, Pause/Stop/Speak, Close; halo ring follows the cursor while
  listening/working (orange working, teal listening; drawn from state, not
  human-verified).
- Self-repair: repeated failures trigger recovery turns with a fresh
  screenshot; identical replies and alternating A/B loops are detected
  (9 unit-tested/loop-replay-verified turns instead of 40).

## 3. Failures found and fixed since checkpoint 1

1. **Empty model replies** — Token Harbor free model ran with hidden thinking
   and spent all 700 reply tokens, returning empty text (`finish=length`);
   three in a row stopped the run. Fixed: `thinking: {type: disabled}` on Token
   Harbor calls (verified 3/3 clean JSON, 134 tokens, 3.7 s), plus an automatic
   retry with double budget when a reply is still empty.
2. **Leaked tool markup** (`<｜DSML｜ …>`) in content → stripped.
3. **Stuck 36-turn scroll/click loop** on the Material tab → material skill
   replaced by the verified Maximize-Area route; no-change detector fixed
   (compare frame *before* batch with look frame *after*; was disabled for
   look-terminated batches); alternating A/B cycle detector added; replay test
   stops at turn 7.
4. **`CorrectionRequested` escaped** as “Stopped after an error” when a
   correction arrived during streaming/pause → now re-plans at the outer loop.
5. **Repeat breaker fired on the verification turn** (the same `done` reply is
   expected there) → verification turns are exempt.
6. **Skill selection dropped `stars-gears`** after `materials.md` grew: always
   keep the two best skills; ties prefer the skill whose name matches the task.
7. **Focus lock test**: when `ultraviewer_desktop.exe` held the
   foreground, the scripted run stopped after 3 refusals with nothing sent —
   correct safety behaviour; `focus` restored Blender and the retry passed.
8. **Own overlay stole focus → "NOT SENT: Blender is not the foreground window
   (foreground: python.exe)" ×3 → stopped** (seen live when clicking/typing in
   the Tk overlay). Fixed: `_refocus_if_own_overlay()` — when the foreground
   window belongs to BlendVoice's own process (same pid), Blender is brought
   back silently and the batch continues; only other apps cause `FocusLost`.
   Verified on the real desktop: a Tk window of the agent's process stole focus
   mid-run → 1 `refocus` event, 0 focus failures, `Cube.001` added, run done.
9. **Alt+Space paused the agent ("Paused: you used the mouse/keyboard in
   Blender (key_down)")**: low-level hooks report left Alt as `VK_LMENU (0xA4)`
   while the PTT set only held generic `VK_MENU (0x12)`. Fixed with key-family
   matching; plus single `mouse_move` jitter events no longer pause (3+ moves
   within 0.3 s are required). Verified with the real hooks: physical
   Alt+Space → 0 takeovers, tiny move ignored, real movement → takeover.
   Voice lines no longer appear twice ("You (voice): …" + "You: …").
10. **Maximized editor layout broke the fixed Material coordinates**: with the
   Properties editor full-width ("Back to Previous" visible), the Diffuse/Hex
   coordinates (900,772 / 896,620 / 881,674) miss, the model clicked a dead
   spot 3× and the no-change guard stopped the run ("Open blender and make a
   breakfast"). Fixed: the helper now prints `LAYOUT WARNING: an editor is
   maximized or hidden … restore it first (space → 'Maximize Area' / 'Back to
   Previous')` whenever the normal 5-editor layout is not intact, and the
   prompt says every fixed coordinate is valid only in the normal layout.
11. **Identical-reply breaker deadlocked the run (live, run 20261223-134708,
   "make a wall side by side room … bucket, broom, cleaning cloth")**: the free
   model built a floor slab plus wall cubes, then repeated "Maximize Area"
   (pointer at the viewport, so it toggled the viewport instead of the
   Properties panel). The repeat breaker *blocked* the identical batch and
   re-asked the model with the same screenshot; the deterministic model sent
   the identical "View Top" batch back 3 times and the run stopped with
   "Your last 3 replies were IDENTICAL and produced no pr…" without "View Top"
   ever being executed. Fixed: identical/alternating batches are now EXECUTED
   (first repeat executed once more, feedback tells the model to change method,
   max 3 identical executions, cycle A-B-A-B allowed twice before stopping) and
   the visible-change check does the stopping. This removes the block-and-
   re-ask deadlock. Verified: 66 unit tests pass; live re-run with the model
   still pending (needs the UI restarted to load the new code).
12. **One more mouse pause in the same live run**: at 13:48:26, mid-turn,
   the run paused with "Paused: you used the mouse/keyboard in Blender
   (mouse_move)" — a ~25-35 px hand nudge after launch. The travel threshold
   was raised from 24 px to 40 px (still: 3+ move events within 0.3 s AND
   ≥40 px); plus 1.2–1.8 s takeover grace after focus/launch. The final
   screenshot also showed a stale "Paused — click the pill…" line under a
   Stopped pill; terminal/idle states now clear that line.

## 4. Safety, privacy, spending

- No input unless Blender is foreground; every action goes through the gate
  (block Windows key/Alt+Tab/Ctrl+Alt+Del/Ctrl+Shift+Esc; confirm quit, open
  with unsaved changes, overwrite, delete-everything).
- Audio stays local and is zeroed after transcription; the model sees only the
  Blender-window screenshot; no key in the repo; keys redacted in errors and
  never logged.
- Logging: rotating `~/.blendvoice/blendvoice.log` (events, requests, replies,
  failures, recovery turns, PTT, transcription, costs); `BLENDVOICE_LOG_LEVEL`.
- Spending: free-tier card is $0; paid/fallback uses Token Harbor rates
  ($0.075/$0.30 off-peak, $0.15/$0.60 peak, cache $0.0015); daily cap $1.
- PTT guard swallows ONLY the PTT combo; every other key is untouched.

## 5. Measurements, recordings and what is still open

- Live: hello 19.8 s / 3 turns; ready 11.9 s / 2 turns; model latency 3.7 s
  for the real house prompt with thinking off. Scripted planner: house 117 s /
  39 turns (new route), star 20 s / 15 turns, map 59 s / 21 turns; STT 2.8 s
  for 3.5 s audio after a 5.5 s first load; stop-to-stopped ~30 ms.
- Tests: 57 unit tests pass; overlay smoke script; web build passes.
- **Open**: live vision-driven house/map/star (blocked by the 429 until the
  allowance resets or a funded key is used); real microphone capture; TTS;
  human click-through of the overlay; 150 %/other-resolution displays;
  acceptance table 1–18.
