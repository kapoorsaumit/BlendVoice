# BlendVoice fix status (branch `fix/pre-live`, base `27ab082`)

Final code commit: **`79e3822`** (plus review docs). `tests/test_blendvoice.py`: **107 passed**. `python -m blendvoice --check` resolved `deepseek-v4.1-flash:free`, thinking off, `https://tokenharbor.ai`; key never logged/committed. Local branch only (no push/merge). Live runs: dev PC 1366Ã—768, Windows 11, Blender 2.79b, normal UI + real model; kept separate from old 27ab082 test-PC baseline.

## Items
| ID | Status / evidence | Commits |
|---|---|---|
| 1.1 | FIXED OFFLINE; live star **PASS 3/3** after fixes (`112648`, `112946`, `030932`; 112648 took 31 turns, others 23â€“24; Circle 1.902Ã—1.809Ã—0.3, gold #D4A017, default Cube kept); earlier 2 fails fixed by coords/skill | `16682c4`, `df23024`, `8b740c0` |
| 1.2 | FIXED OFFLINE; no focus turn lost in live cube | `960ed9b` |
| 1.3 | FIXED OFFLINE; live gold **PASS** (`030800` on 8b740c0, `114259` on 79e3822, #FFD700) and failed `113211`/`113805`; UI-fact diff + measured Material coordinate fixed | `4a012b3`, `540feb4`, `df23024`, `8b740c0`, `94fc297`, `79e3822` |
| 1.4 | FIXED OFFLINE; no stuck button in live runs | `50f170e` |
| 1.5 | FIXED OFFLINE; panel auto-collapsed at run start; no panel FocusLost | `4c52753` |
| 1.6 | FIXED OFFLINE; live takeover/resume not tested | `eff0551` |
| 1.7 | FIXED OFFLINE; live false-done rejection not exercised | `75c7789` |
| 2.1 | FIXED OFFLINE; live delete asks worked (star/chair/house); default Cube preserved | `873f57e` |
| 2.2 | FIXED OFFLINE; live undo cases not tested | `ca8edf3` |
| 2.3 | FIXED OFFLINE; live backup not tested | `d055529` |
| 2.4 | FIXED OFFLINE; live dialog shown; closing it = no worked; button/voice answers not tested | `c4b9365` |
| 2.5 | FIXED OFFLINE; live browser bridge not tested | `ad6b1e9` |
| 2.6 | FIXED OFFLINE | `53c4ffc` |
| 3.1 | FIXED OFFLINE; live helper diffs appeared; UI tab changes now included | `11d9e3e`, `94fc297` |
| 3.2 | FIXED OFFLINE; live look-only nochange bug fixed | `11d9e3e`, `8b740c0` |
| 3.3 | FIXED OFFLINE | `11d9e3e` |
| 3.4 | FIXED OFFLINE; live skill-context lock-in fixed | `2ebaa95`, `e0c702d` |
| 3.5 | FIXED OFFLINE; live persistence not tested | `5cb4f26` |
| 3.6 | FIXED OFFLINE; live stop/new-task 10Ã— not run | `01551b4` |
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
- **A1 cube:** `20261224-023108-01`, `112521-01`, `112608-02`: **3 PASS**; Cube z=1, dims 2Ã—2Ã—2, done (~20 s, 3â€“5 turns).
- **A4 thickness:** `20261224-120406-02` â€œMake it thicker.â€ **PASS** (Circle z 0.3â†’0.9, xy 1.902Ã—1.809 unchanged); `120447-03` â€œA bit less.â€ **PASS** (only z 0.9â†’0.54, xy unchanged); session context carried thickness across tasks.
- **A2/A3 star:** fails `023301-02` (old skill context; fixed `e0c702d`), `023944-01` (F9 missed; fixed coords `df23024`), then **PASS** `030932-01` (24 turns), `112648-03` (31 turns), `112946-04` (23 turns), `120106-01` (26 turns); each done, Circle dims 1.902Ã—1.809Ã—0.3, gold #D4A017, default Cube kept. Panel was expanded before submit and auto-collapsed at run start.
- **A5 gold:** fail `024459-01` (pixel coords clamped; fixed `df23024`/`8b740c0`), **PASS** `030800-01` (8 turns, #FFD700); fail `113211-05` (UI tab changes not in helper diff; fixed `94fc297`), fail `113805-01` (wrong tab coordinate; fixed `79e3822`), **PASS** `114259-01` (30 turns, #FFD700).
- **A6 chair:** fail `024631-01` (delete-all plan denied, no chair), **PASS** `031346-01` (22 turns, done; seat Cube.001 1Ã—1Ã—0.1, legs Cube.002â€“005 0.1Ã—0.1Ã—0.5, backrest Cube.006 1Ã—0.1Ã—0.8; default Cube kept).
- **A8 house (information):** `024954-01` fail (stale Maximize route fixed `540feb4`), `031649-01` fail: 40-turn limit; only Cube 4.8Ã—3.6Ã—2.6 + Cube.001 2.4Ã—0.119Ã—2.6; no bucket/broom/washing clothes; Edit Mode deletes of Cube blocked by safety twice.
- **Esc Esc stop:** run `20261224-120826-06` during house task: two injected Esc presses triggered `stop reason='Esc pressed twice'`, state stopped, run exited; event logged as injected keyboard key_down. Takeover mouse simulation at 12 s did not register a takeover (no takeover event in `120646-05`); live takeover/auto-resume still needs a real hand. Calibration measured Material tab grid (920,213); clicks at 894 hit CONSTRAINT tab.

## Gates / final checks
- **Gate 1:** cube 3/3; star 3/3 (single-path expanded-start/auto-collapse); gold pass 2 of 5 attempts on final fixes (3/3 gate NOT met); chair 1/1 (needs 2/3); house failed; 30 random stops/B4, takeover auto-resume 5/5 and no-false-done live checks NOT completed. **Gate 1 NOT fully passed.**
- Gates 2â€“4 live checks not completed: delete prompt and close=no observed; undo, backup, typed/voice confirm, browser bridge, stale timeout live, stop/new-task 10Ã—, stop words, reload watcher, typing hold, PTT, Stop timing, microphone/voice not run live.
- REPLAY unavailable (test-PC evidence folder absent); MODEL ONLY not run; real Stop time not measured; full upstream pytest not installed/run.
- **Still fails/flaky:** house build; gold material navigation unreliable (needed 2 fixes, 2/5 attempts passed); selection/star reliability poor (2 fails before 4 passes). Gates not met; do not claim live pass for the suite.

## Riskiest changes
Coordinate validation drops out-of-grid actions; UI helper diff now includes Properties tab/maximized area; delete/undo depend on helper freshness/selection names; per-key waits add latency; done heuristics can over/under-reject; click-through/pointer checks need real DPI confirmation; per-run join can refuse while old run alive; PTT/input holds refuse keys while physical modifiers are down.

