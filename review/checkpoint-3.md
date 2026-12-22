# Checkpoint 3 — Range, hardening and remaining risks (Phase 4/5 gate)

_Labels: **real Blender** = injected input + helper/screenshot evidence in
Blender 2.79; **scripted planner** = real agent loop, fixed replies;
**live model** = Token Harbor `deepseek-v4.1-flash:free`; **not tested** = not
exercised. Machine: Windows 11, 1366×768, 100 % scaling._

---

## 1. Range — what the agent can build

- **3D house — real Blender, scripted planner, verified**
  (`runs/20261223-014106`, 39 turns, 117 s): walls 4.8×3.6×2.6 `#F2E3C6`,
  pyramid roof 5.374×4.243×1.7 `#8B3A2E`, door `#6B3E26`, two blue windows
  `#7EC8E3`, chimney `#7B3F2A`, ground `#4F8A5B`; rendered view; every value
  from the helper. Uses the Maximize-Area material route
  (Properties → “Maximize Area” → Material tab at (162,54) → “Maximize Area”).
- **Island map — real Blender, scripted planner, verified**
  (`runs/20261222-202848`, 21 turns, 59 s): water plane `#2E86C1`, raised
  island `#5C9E5A`, mountain `#7A6A58`, river `#2E86C1`.
- **Gold star — real Blender, scripted planner, verified**
  (`runs/20261222-201100`, 15 turns): 10-vertex alternating star, 20 verts /
  30 edges / 12 polys, 0.3 thick, `#D4A017`.
- **Text (real Blender)**: `Add Text` creates FONT object “Text”; `tab` →
  `EDIT_TEXT`; Unicode typing via clipboard paste appended
  `café — 日本語 ✓`; `tab` back to `OBJECT`; `Add Cube` afterwards still works.
- **Live model — verified for the dialogue loop only**: hello (19.8 s / 3
  turns) and ready (11.9 s / 2 turns) with real screenshots. **Not verified**:
  a live vision-driven house/map/star. The two live geometry attempts failed
  before the fixes (Material-tab loops, empty replies, correction crash);
  those causes are fixed and the route re-verified with the script, but the
  free allowance ran out (HTTP 429, reset 29 Dec 14:28 UTC; paid ids 402).
- **Untested recipes**: curves/tubes, modifiers stack, Displace relief
  terrain, arrows/diagrams, save/open/export dialogs, undo history, loop cut,
  knife, gear variants, map extras (second island, road, trees, title).

## 2. Hardening — what was added

- **Material context is objectively reported**: helper line
  `PROPERTIES TAB: MATERIAL` (or RENDER/MODIFIER/…) so the model and logs can
  verify what is open without relying on vision alone.
- **No-progress and loop protection**:
  - no-change detection compares the frame before a batch with the look frame
    after it (fraction threshold 0.12 %, ignoring hover highlights);
  - identical consecutive replies trigger a nudge, then stop at 3;
  - alternating A/B cycles (the real failure pattern: scroll ↔ click) trigger
    a recovery turn and stop after 3; replay test: stopped at turn 7.
- **Self-repair turns** (up to 4/run): on repeated failures the agent sends a
  fresh screenshot + issue description + helper facts back to the model and
  asks for a corrective batch; logged as `recovery_turn`, saved as
  `issue-NN-*.jpg`.
- **Graceful model errors**: Token Harbor 429 (free allowance, with reset
  date) and 402 (plan/wallet) become short actionable messages (no retry
  loop); optional `BLENDVOICE_FALLBACK_MODEL` switches model once (verified
  live: fallback attempted → clear 402 message).
- **Logs**: rotating `~/.blendvoice/blendvoice.log` (state, requests, replies,
  actions at DEBUG, failures, recovery turns, confirmations, costs, PTT,
  transcriptions; keys never logged); `--check` prints path, resolved model,
  price card, fallback, PTT.
- **Voice**: local STT verified with synthesized speech (base.en loads 5.5 s;
  3.5 s audio → 2.8 s, exact transcript). `PttGuard` hook verified for
  Alt+Space (swallow + press tracking). Real microphone capture and TTS not
  tested.
- **Overlay**: pill + click-to-expand chat/input/controls + typed replies +
  halo cursor; smoke test verified geometry, chat lines, typing, PTT guard and
  the local bridge (`/health` 200). Human visual/click-through not tested.
- **Web input bar** (`web/`): shadcn-structured Vite + React 19 + TS strict +
  Tailwind v4; `glyph-mound-voice-input.tsx`, `demo.tsx`, `App.tsx` POSTs
  transcripts to `127.0.0.1:8765/task`; `tsc --noEmit && vite build` pass. The
  component animates a preset phrase (no real mic in the browser).
- **Unicode typing** through clipboard paste (previous clipboard restored).
- **Start scripts**: `start.ps1` and `start.bat` both run `--check` correctly.
- **Tests**: 57 unit tests pass (coords, pricing, budget, actions, safety,
  skills, helper status, adapter payload/key routing, Token Harbor pricing and
  fallback, sanitizer, PTT combo, bridge, logs, PTY guard split).

## 3. Failures found and fixed (cumulative, since checkpoint 2)

1. Bridge server thread died when `daemon=True` was passed to
   `serve_forever` instead of the Thread → requests hung; fixed, test added.
2. `PttGuard` crashed with `NameError: sys` on first use → import added.
3. `friendly_http_error` initially echoed the whole 402 body → shortened.
4. Text typing appended after the default “Text” (skill said Edit-Mode-like
   on add) → text-curves skill corrected with the verified sequence.
5. Earlier: empty replies (thinking), DSML leakage, Material-tab loops,
   no-change detector disabled for look batches, correction crash, repeat
   breaker on verification, skill-selection tie loss.

## 4. Safety, privacy, spending

- Foreground lock before every input; safety gate (system shortcuts blocked,
  destructive/overwrite/unsaved confirms).
- No shell, no Python console, no add-on installs, no file-writing action.
- Audio stays local, zeroed after transcription; only the Blender screenshot
  goes to the provider (disclosed); keys only in env, redacted in errors/logs,
  never committed.
- Bridge binds 127.0.0.1 only, CORS restricted to localhost origins, rejects
  empty/oversized bodies; can be disabled with `BLENDVOICE_BRIDGE=0`.
- PttGuard swallows only the PTT main key while its modifier is held.
- Cost: free card $0; paid Token Harbor rates for fallback/custom models;
  daily cap $1; real paid spend never exercised.

## 5. Measurements, risks and next steps

- **Measured**: house 117 s / 39 turns (scripted, new route); map 59 s / 21;
  star 20 s / 15; live hello 19.8 s / 3; live model turn 3.7 s with thinking
  off; STT 2.8 s after 5.5 s load; stop ~30 ms.
- **Known limits**: calibrated for a 1350×681 Blender 2.79 window at 100 %
  scaling; other DPI/resolutions untested. Free tier is slow (≈4–6 s per turn)
  and allowance-limited; the paid `-fast`/`-ultrafast` variants need balance.
  Model vision on dense UI is weak without helper facts. `operation_active`
  in the helper is unreliable (stale operators list).
- **Next**: when the key works (top-up or 29 Dec reset) run one live
  vision-driven house with a 20-turn budget and the new skill text; then a real
  mic test (hold Alt+Space → STT → house), a human overlay click-through, the
  18-scenario acceptance table (10×/3×), and a 150 % scaling pass.
