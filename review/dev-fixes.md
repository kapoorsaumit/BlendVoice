# BlendVoice fix status (branch `fix/pre-live`, base `27ab082`)

Final code commit: **`8b740c0`** (plus review docs). `tests/test_blendvoice.py`: **107 passed**. `python -m blendvoice --check` resolved `deepseek-v4.1-flash:free`, thinking off, `https://tokenharbor.ai`; key never logged/committed. Local branch only (no push/merge). Live runs: dev PC 1366×768, Windows 11, Blender 2.79b, normal UI + real model; kept separate from old 27ab082 test-PC baseline.

## Items
| ID | Status / evidence | Commits |
|---|---|---|
| 1.1 | FIXED OFFLINE; live star eventually **PASS 1/3** after coordinate/F9 fixes; selection/star loop failures in first 2 attempts | `16682c4`, `df23024`, `8b740c0` |
| 1.2 | FIXED OFFLINE; no focus turn lost in live cube | `960ed9b` |
| 1.3 | FIXED OFFLINE; live gold **PASS 1/1** after material coordinates/out-of-grid fix | `4a012b3`, `540feb4`, `df23024`, `8b740c0` |
| 1.4 | FIXED OFFLINE; no stuck button in short live runs | `50f170e` |
| 1.5 | FIXED OFFLINE; panel collapsed at run start; no panel FocusLost | `4c52753` |
| 1.6 | FIXED OFFLINE; live takeover/resume not tested | `eff0551` |
| 1.7 | FIXED OFFLINE; live false-done rejection not exercised | `75c7789` |
| 2.1 | FIXED OFFLINE; live delete asks worked (star/chair/house); default cube preserved | `873f57e` |
| 2.2 | FIXED OFFLINE; live undo cases not tested | `ca8edf3` |
| 2.3 | FIXED OFFLINE; live backup not tested | `d055529` |
| 2.4 | FIXED OFFLINE; live dialog shown; closing it = no worked; button/voice answers not tested | `c4b9365` |
| 2.5 | FIXED OFFLINE; live browser bridge not tested | `ad6b1e9` |
| 2.6 | FIXED OFFLINE | `53c4ffc` |
| 3.1 | FIXED OFFLINE; live helper diffs appeared | `11d9e3e` |
| 3.2 | FIXED OFFLINE; live look-only nochange bug fixed | `11d9e3e`, `8b740c0` |
| 3.3 | FIXED OFFLINE | `11d9e3e` |
| 3.4 | FIXED OFFLINE; live skill-context lock-in fixed | `2ebaa95`, `e0c702d` |
| 3.5 | FIXED OFFLINE; live persistence not tested | `5cb4f26` |
| 3.6 | FIXED OFFLINE; live stop/new-task 10× not run | `01551b4` |
| 3.7 | FIXED OFFLINE; live variants not tested | `63260f0` |
| 3.8 | FIXED OFFLINE (BG load_post); live UI reload not tested | `8f0f358` |
| 4.1 | FIXED OFFLINE; live typing-hold not tested | `78fe6d5` |
| 4.2 | FIXED OFFLINE; live PTT not tested | `32952ad` |
| 4.3 | FIXED OFFLINE | `2d9a69a` |
| 4.4 | FIXED OFFLINE; live mic not tested | `403a280` |
| 4.5 | FIXED OFFLINE; live voice not tested | `403a280` |
| 4.6 | FIXED OFFLINE | `403a280` |
| 4.7 | FIXED OFFLINE; full upstream suite not installed | `fa6c3eb` |

## Live dev attempts (all recorded in `~/.blendvoice/runs`)
- **A1 cube**, run `20261224-023108-01`, “Move the cube up 1 m.”: **PASS**, Cube z=1, dims 2×2×2, done ~20 s.
- **Star/A2**, runs `20261224-023301-02` (wrong skills from old context, duplicate circles, delete confirm denied/timeout, killed), `20261224-023944-01` (correct skills but F9 field missed → 32-vertex circle, killed turn 24), `20261224-030932-01` (**PASS**, 24 turns, done; Circle dims `1.902×1.809×0.3`, gold `#D4A017`, default Cube kept). Fixes during live: `e0c702d` skill selection, `df23024` reject pixel coords + exact F9/vertices grid, `8b740c0` look-only nochange.
- **Gold/A5**, run `20261224-024459-01` “Make the cube gold.” failed (model used pixel x=1210 clamped to 1000; old coords); after `df23024`/`8b740c0`, run `20261224-030800-01`: **PASS**, 8 turns, done; Cube `#FFD700`.
- **Chair/A6**, run `20261224-024631-01` failed (delete-all plan denied, no chair); rerun `20261224-031346-01`: **PASS**, 22 turns, done; Cube.001 seat 1×1×0.1, Cube.002–005 legs 0.1×0.1×0.5, Cube.006 backrest 1×0.1×0.8; default Cube kept.
- **House/A8**, runs `20261224-024954-01` failed (stale Maximize route, nochange click; fixed `540feb4`), `20261224-031649-01` failed: Reached 40-turn limit; only Cube 4.8×3.6×2.6 + Cube.001 2.4×0.119×2.6; no roof/bucket/broom/clothes; safety blocked Edit Mode delete of Cube geometry twice. **FAIL 0/2**.

## Gates / final checks
- **Gate 1 NOT PASSED:** cube 1/1, star 1/3, gold 1/1, chair 1/1 (needs 2/3), house failed (info); 30 random stops/B4, takeover auto-resume 5/5, no-false-done not completed. All live passes are single attempts, not the full required 3/3.
- Gates 2–4 live checks not completed: delete prompt and close=no observed; undo, backup, typed/voice confirm, browser bridge, stale timeout live, stop/new-task 10×, stop words, reload watcher, typing hold, PTT, Stop timing, microphone/voice not run live.
- REPLAY unavailable (test-PC evidence folder absent); MODEL ONLY not run; real Stop time not measured; full upstream pytest not installed/run.
- **Still failing live:** complex house build and consistency of star/selection (2 failures before 1 pass); gates not met. Do not claim live pass for the suite.

## Riskiest changes
Out-of-grid/out-of-1000 coordinate rejection can drop malformed actions (model gets correction message); delete/undo depend on helper freshness/selection names; per-key waits add latency; done heuristics can over/under-reject; click-through/pointer checks need real DPI confirmation; per-run join can refuse while old run alive; PTT/input holds refuse keys while physical modifiers are down.
