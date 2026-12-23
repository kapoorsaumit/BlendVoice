# BlendVoice fix status (branch `fix/pre-live`, base `27ab082`)

Final code commit: `540feb4` (plus review docs). `tests/test_blendvoice.py`: **105 passed**. `python -m blendvoice --check` resolved `deepseek-v4.1-flash:free`, thinking off, `https://tokenharbor.ai`. No push/merge (offline rule: local branch only).

## Items
| ID | Status | Evidence | Commit |
|---|---|---|---|
| 1.1 | FIXED OFFLINE; live star still FAILED | UNIT + BLEND BG selection/star recipe; live selection loops still occurred (below) | `16682c4` |
| 1.2 | FIXED OFFLINE; no FocusLost in live cube run | UNIT focus retry/pause/no turn spent | `960ed9b` |
| 1.3 | FIXED OFFLINE; live gold/house still FAILED | UNIT tab/maximized/repeat feedback; materials skill rewritten; remaining Maximize routes in house/chapel-props/prop-modeling removed after live failure | `4a012b3`, `540feb4` |
| 1.4 | FIXED OFFLINE; no stuck button seen in short live runs | UNIT interrupt releases | `50f170e` |
| 1.5 | FIXED OFFLINE; live panel collapsed on run start, no panel FocusLost | UNIT geometry 1366×768/1920×1080 at 100/125/150%, click-through, WindowFromPoint | `4c52753` |
| 1.6 | FIXED OFFLINE; live takeover/resume not tested | UNIT trigger log/jitter/2 s auto-resume/manual wait | `eff0551` |
| 1.7 | FIXED OFFLINE; live false-done rejection not reached | UNIT flat disc/duplicates/grey gold/spatial rejected | `75c7789` |
| 2.1 | FIXED OFFLINE; live delete block worked (gold/star/chair) | UNIT all delete routes ask; live star/chair `x` asked before deleting Cube/Lamp/Camera; default cube preserved | `873f57e` |
| 2.2 | FIXED OFFLINE; live undo cases not tested | UNIT scene owner/depth, waiting_input, sequence Ctrl+Z | `ca8edf3` |
| 2.3 | FIXED OFFLINE; live backup not tested | UNIT timestamped backup/failure asks | `d055529` |
| 2.4 | FIXED OFFLINE; live dialog appeared and timed out to no; button/voice answers not tested | UNIT button/typed/voice/close/timeout/Stop | `c4b9365` |
| 2.5 | FIXED OFFLINE; live browser test not run | UNIT off by default/JSON/token/Origin matrix | `ad6b1e9` |
| 2.6 | FIXED OFFLINE | UNIT Shift+F4/Alt+P/typed console/scripts blocked | `53c4ffc` |
| 3.1 | FIXED OFFLINE; live helper diffs appeared | UNIT stale-after-input timeout/labels | `11d9e3e` |
| 3.2 | FIXED OFFLINE | UNIT whole-batch failure key; reset on progress | `11d9e3e` |
| 3.3 | FIXED OFFLINE | UNIT repeated Add only if sent+created | `11d9e3e` |
| 3.4 | FIXED OFFLINE; live skill-context bug found and fixed | UNIT record across tasks/relative rule; live star initially got wrong skills from old context; fixed `e0c702d` so current request dominates context | `2ebaa95`, `e0c702d` |
| 3.5 | FIXED OFFLINE; live correction persistence not tested | UNIT pinned goal survives 12 requests/tiny history | `5cb4f26` |
| 3.6 | FIXED OFFLINE; live stop/new-task 10× not run | UNIT run ids, independent events, wait for old exit | `01551b4` |
| 3.7 | FIXED OFFLINE; live stop-word variants not tested | UNIT stop it/please/stop,stop/ruk jao; not “stop the bevel at 3” | `63260f0` |
| 3.8 | FIXED OFFLINE (BG load_post); live UI reload not tested | BLEND BG handler survived open_mainfile and updated status | `8f0f358` |
| 4.1 | FIXED OFFLINE; live typing-hold not tested | UNIT entry focus pauses/blocks input, no overlay refocus | `78fe6d5` |
| 4.2 | FIXED OFFLINE; live PTT not tested | UNIT PTT release/block modifier/PttGuard injected ignored | `32952ad` |
| 4.3 | FIXED OFFLINE | UNIT parsed `--version` ranking, 2.79 preference/warning | `2d9a69a` |
| 4.4 | FIXED OFFLINE; live mic not tested | UNIT stop outside recorder lock | `403a280` |
| 4.5 | FIXED OFFLINE; live voice not tested | UNIT one COM speech thread, purge on talk | `403a280` |
| 4.6 | FIXED OFFLINE | UNIT one HTTP client across turns, stable prompt first | `403a280` |
| 4.7 | FIXED OFFLINE; full upstream suite not installed/run | `requirements-dev.txt` + README | `fa6c3eb` |

## Live dev attempts (PC 1366×768, Windows 11 10.0.26300, Blender 2.79b, normal UI + real model, free endpoint; kept separate from old 27ab082 baseline)
- **A1 cube** — run `20261224-023108-01`, “Move the cube up 1 m.”: **PASS**, ~20 s, helper Cube location `(0,0,1)`, dims unchanged 2×2×2, done. Turn 1 was not wasted by focus.
- **A2/A3 star** — attempt 1 `20261224-023301-02`: failed before completion; wrong skills from prior session context (`add-transform`/`navigation-views` instead of `stars-gears`), duplicate flat circles, tried `X` on default objects (confirm asked, timed out/no, objects preserved); stopped on turn limit/kill. Fixed skill-context bug `e0c702d`, restarted UI. Attempt 2 `20261224-023944-01`: `stars-gears` selected, but model looped on `Checker Deselect`/re-adding circles, left `Circle` dims `1.962×1.962×0.3` (no star points); killed at turn 24. **FAIL 0/2**.
- **A5 gold** — run `20261224-024459-01`, “Make the cube gold.”: `materials` skill selected, model clicked `(1000,140)` repeatedly, no fact change, stopped after 3×; Cube still `#E7E7E7`. **FAIL 0/1**.
- **A6 chair** — run `20261224-024631-01`, “Make a simple chair with four legs, a seat and a backrest.”: model tried to delete Cube/Lamp/Camera (safety asked; timed out/no, preserved), then repeated right-clicks/no-change; no chair created, killed at turn 16. **FAIL 0/1**.
- **A8 house** — run `20261224-024954-01`, “Make a simple house with walls, a roof, a door and a window.”: model resized default Cube to `4.8×3.6×2.6`, tried the stale Maximize-Area material route (fixed `540feb4`), then repeated no-change click; stopped after 3×. No walls/roof/door/window. **FAIL 0/1**.

## Gates / final checks
- Gate 1: only cube moved correctly; star 0/2, gold 0/1, chair 0/1, house 0/1; 30-stop/B4, takeover resume 5/5, no-false-done not completed. **Gate 1 NOT PASSED.**
- Gates 2–4 live checks not completed (unit/background only); REPLAY unavailable (test-PC folder absent); MODEL ONLY not run; real Stop time not measured; voice human check not run.
- **Still fails live:** star/selection workflow, gold/material workflow, chair, house. Code fixes are proven only offline/partially in live safety (delete gate) and cube; not a live pass for the failing items.

## Riskiest changes
Delete/undo depend on helper freshness/selection names; per-key waits add latency; done heuristics can over/under-reject; click-through/pointer checks need real DPI confirmation; per-run join can refuse while old run alive; PTT/input holds refuse keys while physical modifiers are down.
