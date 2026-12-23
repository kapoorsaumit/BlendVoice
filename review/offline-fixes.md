# BlendVoice offline fixes (branch `fix/pre-live`, base `27ab082`)

No desktop input, visible Blender, UI start, push or merge was performed in this pass. Nothing here is a live pass; full details/tests are in `review/fix-log.md`. Final code commit: `0052c21` (plus these review docs). `tests/test_blendvoice.py`: **105 passed**. `python -m blendvoice --check`: ran; Blender found; helper present; no API key present.

| ID | Status | Test / evidence | Commit |
|---|---|---|---|
| 1.1 | FIXED OFFLINE; live selection use NEEDS LIVE CHECK | UNIT + BLENDER BG (select_all 10/10→a 0/10→a 10/10; checker 5/10; extrude one object z 0.3; Extra Objects Simple Star 5 points 22v/30p) | `16682c4` |
| 1.2 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT retry/refuse/needs_focus/no turn spent | `960ed9b` |
| 1.3 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT helper tab/maximized facts, no Maximize route, repeated-click explanation | `4a012b3` |
| 1.4 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT click/drag/type/hotkey/sequence interrupt releases | `50f170e` |
| 1.5 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT 1366×768/1920×1080 at 100/125/150%, click-through policy, WindowFromPoint guard | `4c52753` |
| 1.6 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT trigger log/jitter/2 s idle auto-resume/manual pause waits/diff note | `eff0551` |
| 1.7 | FIXED OFFLINE; REPLAY/live NEEDS CHECK | UNIT flat disc/duplicate/grey-gold/spatial rejected; valid accepted | `75c7789` |
| 2.1 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT all delete routes ask, created objects allowed, Edit Mode, missing/stale helper, `S X 2` allowed, per-key sequence fresh facts | `873f57e` |
| 2.2 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT scene owner/depth, view ignored, takeover reset, waiting_input user edit blocks, sequence Ctrl+Z asks, post-undo check | `ca8edf3` |
| 2.3 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT timestamped backup/content/note, once per file, copy-failure asks | `d055529` |
| 2.4 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT button/typed/voice yes-no, close/Stop/timeout = no | `c4b9365` |
| 2.5 | FIXED OFFLINE; browser NEEDS LIVE CHECK | UNIT default off, JSON only, token file, Origin/token/preflight matrix | `ad6b1e9` |
| 2.6 | FIXED OFFLINE | UNIT Shift+F4/Alt+P/typed Console/Run Script blocked | `53c4ffc` |
| 3.1 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT stale-after-input timeout, label diffs; pixels only for view/UI | `11d9e3e` |
| 3.2 | FIXED OFFLINE | UNIT whole-batch key incl. typed text; reset on progress | `11d9e3e` |
| 3.3 | FIXED OFFLINE | UNIT repeated Add blocked only if sent AND created | `11d9e3e` |
| 3.4 | FIXED OFFLINE; relative edit NEEDS LIVE CHECK | UNIT thickness 0.3→0.9 record across tasks, rule in prompt, skills from record, clear new project/file | `2ebaa95` |
| 3.5 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT pinned task + all corrections survive 12 requests/tiny history; new project clears | `5cb4f26` |
| 3.6 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT unique run ids, independent events, old exits before new, stuck old refused | `01551b4` |
| 3.7 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT stop it/please/stop,stop/ruk jao accepted; “stop the bevel at 3” not | `63260f0` |
| 3.8 | FIXED OFFLINE; visible watcher NEEDS LIVE CHECK | BLENDER BG load_post survived open_mainfile; status updated to new file/objects | `8f0f358` |
| 4.1 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT entry focus holds, controller posts zero letters, no overlay refocus | `78fe6d5` |
| 4.2 | FIXED OFFLINE; NEEDS LIVE CHECK | UNIT PTT holds/releases keys, physical modifier probe, PttGuard injected/tagged ignored | `32952ad` |
| 4.3 | FIXED OFFLINE | UNIT parsed `--version` ranking (2.79 preferred, else newest), non-2.79 warning | `2d9a69a` |
| 4.4 | FIXED OFFLINE; real mic NEEDS LIVE CHECK | UNIT fake audio stream can take lock while stop runs; start lock-free | `403a280` |
| 4.5 | FIXED OFFLINE; voice NEEDS LIVE CHECK | UNIT one COM-init speech thread, purge on user talk | `403a280` |
| 4.6 | FIXED OFFLINE | UNIT one HTTP client across 2 streams, stable BASE_PROMPT first | `403a280` |
| 4.7 | FIXED OFFLINE; full suite NOT TESTED | `requirements-dev.txt` + README; source/doc unit check | `fa6c3eb` |

## Riskiest changes
- Delete/undo gates now depend on helper selection names, scene fingerprint ownership and fresh-after-input timestamps; a slow/stale helper makes delete/undo ask (safe, possibly more prompts).
- Per-key sequence checks and post-input fresh-status waits add latency (up to ~0.35 s/0.9 s when helper is slow/missing).
- Done verification uses heuristic task/summary parsing; unusual wording can over-ask or miss a check.
- Overlay click-through uses Windows extended styles and pointer WindowFromPoint checks; real Tk/DPI hit-testing needs live confirmation.
- Per-run isolation and rollback waits can refuse a new task while an old worker is still alive.
- PTT/release paths now actively release held keys/buttons and refuse injected keys while a physical modifier is down.

## Not done / limits
- LIVE DEV gates, SIMULATED USER, human voice/microphone, real UI clicks, browser B17 and real Stop timing were not run offline.
- REPLAY of the test PC A1–A5 runs was not possible: `%USERPROFILE%\blendvoice-livetest\` is absent on this PC and local runs contain no A1–A5 set.
- MODEL ONLY first-turn checks were not run: no `DEEPSEEK_API_KEY`/`BLENDVOICE_API_KEY` is present in this environment.
- Full inherited `pytest tests/` suite was not installed/run (dev requirements added only).
- README corrected for backup/bridge claims; no new features, still Blender 2.79.
