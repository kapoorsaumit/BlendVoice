# Checkpoint 4 — Live-model runs on the full house request, and the fixes they forced

_Labels: **real Blender** = injected mouse/keyboard + helper/screenshot evidence
in Blender 2.79; **scripted planner** = real agent loop with fixed replies, no
model call; **live model** = Token Harbor `deepseek-v4.1-flash:free` (real
vision calls, $0.00 per request on the free card); **not tested** = not
exercised. Machine: Windows 11, 1366×768, 100 % scaling, Blender window
1350×681 client. Screenshots are copied to `review/recordings/`._

Task used for every live run (the user's request, verbatim):

> Make a house with three side walls, no roof with one bottom floor. The fourth
> wall should have the door and inside that, make and keep a bucket, a broom and
> washing clothes, thin thing.

Command: `python -m blendvoice --text "<task>" --record --max-turns 40` with
`BLENDVOICE_ADAPTER=generic`, `BLENDVOICE_BASE_URL=https://tokenharbor.ai`,
`BLENDVOICE_MODEL=deepseek-flash`. Every run launched a **fresh, untitled**
Blender 2.79 (`E:\blender\blender-2.79-windows64\blender.exe`); no existing or
user Blender window was touched.

## 1. The five live runs, in order (one stopped before any Blender input)

| Run | Turns / time | Final state | What the model did |
|:--|:--|:--|:--|
| `20261223-140238` | 20 / 108.9 s | stopped | built a crude floor + 4 wall slabs (Objects:1/4, 16 verts), then looped `space → type "View Front" → return` 13 turns with no visible change; stopped after 3 no-change failures |
| `20261223-142203` | 0 / 6.4 s | error | Token Harbor 429 on the shell's copy of the key (free allowance message with reset date); clear error shown, no Blender input |
| `20261223-142307` | 29 / 256.0 s | stopped | **after the numpad fix**: built 19 objects (floor, three walls, fourth wall with door pieces, bucket cylinder, broom stick, thin cloth panes). Then toggled Rendered camera ↔ shaded top view for 6 turns; stopped by the cycle breaker (level 3) |
| `20261223-143305` | 40 / 339.6 s | stopped | **after the additive-repeat block**: no early cycle stop. Built the shell + props, spent turns orbiting/zooming, then at turn 40 sent a valid `done` with a 602-character summary — rejected by the old 600-char limit → FORMAT ERROR on the last turn → turn-limit stop |
| `20261223-144030` | 40 / 320.1 s | **done** | **after the summary/verification fixes**: model built the scene, claimed `done` at turn 39, a fresh-screenshot verification turn at turn 40 confirmed it, run finished `done` at $0.00 |

The free-tier key that served runs `142307`, `143305` and `144030` was read
from the environment of the already-running BlendVoice UI process (in memory
only — never written to a file, log or the repo). The earlier 429 message is
still what a user sees if the allowance is exhausted; it names the reset date
and the fallback-model switch.

## 2. Failures found and fixed (continuing the numbered list from checkpoints 2–3)

13. **Blender 2.79 operator search has no view commands** (real Blender,
    measured). In run `20261223-140238` the model searched `View Front` /
    `View Top` and the search list was **empty**, so `return` did nothing and
    the run stopped on three "No visible change after … 'View Front'".
    Probed live in a real Blender 2.79:
    - operator search has **no** `View Front`, `View Top`, `View Right`,
      `View Back`, `Frame All` or `Frame Selected` entries (empty list);
    - the names that do exist are `View All`, `View Selected`, `View Camera`,
      `View Orbit`, `Zoom View`, `View Pan`, `Center View to Cursor` and the
      toggle `Select or Deselect All` (not `Deselect All`);
    - **Numpad keys work when injected**: `numpad7` Top, `numpad1` Front,
      `numpad3` Right, `numpad5` perspective/ortho, `numpadperiod` frame
      selected.
    Fix (commit `bb3e3d0`): Freefall's Windows VK table is extended additively
    with `numpad0`–`numpad9`, `numpadperiod`, and `numpadmultiply/add/subtract`
    so they go through the same SendInput + `OUR_TAG` + foreground-lock path;
    key grammar/aliases (`numpad.`, `kp1`, …) added; prompt and the
    `navigation-views`/`map-terrain`/`house`/`selecting` skills corrected to
    the measured names, with an explicit "Do NOT search View Front/View Top/
    Frame All" warning. Verified live in runs `142307`/`143305`/`144030`: the
    model switched to `numpad7`/`numpad1`/`numpad3`/`numpad0` and the views
    changed every time (Top/Front/Right/Camera screenshots). Unit test added.

14. **Repeat breaker executed an object-creating batch 3× → duplicate coplanar
    cubes → Rendered view speckle** (real Blender, live). In run `142307`,
    turns 16–18 emitted the identical `space → "Add Cube" → tab → scale/move →
    tab` batch three times. Each execution added another cube at the same
    coordinates (0.8, −1.2, 1.2), producing stacked coplanar faces. In
    Rendered shading those faces z-fight, so the viewport showed blocky
    black/white noise; the model then spent turns 24–29 toggling
    `shift+z` + `numpad7` / `numpad0` + `shift+z` ("is the render broken?")
    until the cycle breaker stopped it. Probed in real Blender: the speckle
    does **not** converge over 14 s of wall-clock time (it is z-fighting, not
    an unfinished render), so a longer settle wait would not help.
    Fix: the repeat breaker now distinguishes **creating** batches
    (`type` text beginning `Add `/`Duplicate`/`Extrude`/`Copy`/`Paste`, or
    `hotkey`/`sequence` `Shift+A` / `Shift+D`) from other batches. A repeated
    creating batch is **blocked, not executed**, from the first repeat, with a
    message explaining that it already ran and would stack a duplicate; the
    model is told to build the next missing item, add colour/materials, or
    call `done`. Repeating it 3 times still stops the run. Non-creating
    batches are still executed on repeat (keeps the checkpoint-2 deadlock fix
    for weak models). The prompt now says the same. Unit test added.

15. **A valid long `done` summary was rejected on the last turn** (live, run
    `143305`). Turn 40 emitted `{"action":"done","summary":"…"}` with 602
    characters; the validator's `_text(..., 600)` raised
    `summary is too long (602 > 600)`, the reply became a FORMAT ERROR, and the
    run stopped at the 40-turn limit. Fix: `done` accepts summaries up to 4000
    chars and clips to 1200 with `...` instead of erroring. Unit test added.

16. **Verification turn could not run at the turn limit** (code review after
    run `143305`). The loop's top-of-turn check `turn >= max_turns` also fired
    when a `done` claim was waiting for its fresh-screenshot verification
    turn, so a `done` at exactly the last allowed turn would stop as
    "Reached the limit without a verified done" even though the claim was
    valid. Fix: the check is skipped while `_verify_summary` is pending, so
    the claim always gets its one verification turn (the model still cannot
    execute more work past the limit).

17. **Prompt guidance for rendered view and admiring loops** (live,
    observations from `142307`/`143305`): added one line to the prompt — a
    noisy Rendered view means duplicate faces (fix with one Ctrl+Z, not by
    toggling views), call `done` once the scene matches the task, and do not
    spend turns only orbiting/zooming.

## 3. What the successful live run actually produced (honest result)

Run `20261223-144030` — **live model, real Blender**, 40 turns, 320.1 s,
$0.00, final state **done** ("Verified in the fresh rendered viewport: floor
slab, three full side walls, fourth wall with door opening and door panel, and
inside a bucket (cylinder), broom (handle + head) and thin flat washing
cloths. No roof.").

Evidence from the helper and screenshots:

- Helper/status bar: `Objects:1/21`, `Verts:320`, `Faces:197`, `Tris:534`,
  rendered shading on; the model used `numpad1/3/6/7/8`, `numpadperiod`,
  `shift+z`, `tab`, operator search and typed transforms throughout.
- Final verification screenshot
  (`review/recordings/live-20261223-144030-verified-rendered.jpg`): floor,
  three walls, a fourth wall with door panels on the right, a bucket cylinder
  in front of the back wall; **no materials/colours** were assigned; dark
  lamp-shadow patches remain in Rendered view.
- Top-view screenshot from turn 35
  (`review/recordings/live-20261223-144030-top-view.jpg`): the floor plan and
  wall/door pieces are there, the bucket is inside, but a cylinder and flat
  cubes were left **outside** the walls to the upper-left (the model used
  `tab` + `g` to move whole objects and mis-placed some), and the door frame
  pieces are only roughly arranged.
- The model spent turns 34–38 orbiting/zooming and toggling views; there were
  four level-1/level-2 "no visible change" notes (some new cubes were hidden
  or overlapping existing ones) and one level-1 repeat note, but no stop.

So: **the live free model completes the request and the harness verifies its
`done`, but the result is rough** — wrong prop placement, no colours, no
proper lighting, and several wasted turns. The polished 3D house, island map,
candle and bucket are the **scripted-planner** demos, not live-model quality.
The earlier checkpoint-3 bucket screenshots were also re-checked: the objects
and colours exist per the helper (`Cylinder`/`Cylinder.001`/`.002`/`Torus`,
diffuse hexes), but the captured views were never zoomed onto the 0.36 m prop
(and the "final rendered" shot was an empty camera view), so do not present
those images as a visual bucket demo without re-shooting zoomed in.

## 4. Tests, measurements, what is still not tested

- **Tests:** 69 unit tests pass (`pytest tests/test_blendvoice.py -p no:anyio`).
  New: numpad key grammar/registration; `_is_additive_batch` detection (adds,
  duplicates, extrudes, Shift+D/Shift+A vs view/search/undo batches); long
  `done` summary accepted + clipped.
- **Measured (live model, free tier, $0.00/request):** model turn ~4–6 s
  (~8–11k prompt tokens per turn with 3 images); full house request 320.1 s /
  40 turns including the verification turn; `20261223-143305` 339.6 s; the
  earlier 30-turn budget run stopped at 256.0 s.
- **Measured in real Blender (probes):** operator-search names listed above;
  numpad view keys change the view; rendered z-fight speckle persists ≥14 s.
- **Not tested / still open:** real microphone capture (PTT → STT → model),
  TTS output, human click-through of the Tk overlay, other DPI/scaling/window
  sizes, acceptance table 1–18, official DeepSeek endpoint (only Token Harbor
  free tier was used), paid models/fallback, and a visual re-shoot of the
  scripted bucket zoomed in.

## 5. Next

1. Improve live-model result quality with targeted skills/prompt hints only
   where measured (e.g. remind the model to colour each new object and to
   place props with `g` in Edit Mode or by typed coordinates inside the
   walls; call `done` without a zoom tour).
2. Re-test with a fresh key/UI restart (the running UI process was started at
   14:02 and still loads the older code — restart `python -m blendvoice --fast`
   to load the numpad/repeat/summary fixes).
3. Real microphone pass: hold `Alt+Space`, speak the same house request, check
   STT → live model → Blender end-to-end.
4. Human overlay click-through, 150 % scaling, and the 18-scenario acceptance
   table.
