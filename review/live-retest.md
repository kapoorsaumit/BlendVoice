# Next live session (test PC)

Old results at commit `27ab082` (7/16 valid runs, 1920x1080 @125%, Windows 11,
Python 3.14.7, portable Blender 2.79b) stay as the **baseline**. Do not mix
commits or PCs in one pass rate. Start every item in a fresh disposable scene /
factory startup; never open your own `.blend` files; leave Blender closed on
your own work. Record every run, including failures.

## Pull and start the exact commit
The offline branch is local until published; after it is pushed:

```powershell
git fetch origin
git checkout fix/pre-live
git pull --ff-only
git log -1 --oneline
```

The final code commit is **`79e3822`** (Token Harbor default endpoint). Set your Token Harbor key yourself: `$env:BLENDVOICE_API_KEY = "thk_..."` before running the UI/bridge (base URL defaults to `https://tokenharbor.ai`; official DeepSeek requires `$env:BLENDVOICE_BASE_URL="https://api.deepseek.com"`). (the review-docs commit on top changes no
`src/`, `helper/` or `skills/` files; verify `git diff 79e3822 -- src helper skills`
is empty). Then:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/test_blendvoice.py -p no:anyio -q
# expect 105 passed
.\.venv\Scripts\python.exe -m blendvoice --check
```

Do not use the inherited full `pytest tests/` as a BlendVoice gate (it is the
upstream Freefall suite; `requirements-dev.txt` documents its dependencies).

## Local bridge (B17, opt-in)
It is **off by default**. Start it only for this test:

```powershell
$env:BLENDVOICE_BRIDGE = "1"
$env:BLENDVOICE_BRIDGE_PORT = "8765"
.\.venv\Scripts\python.exe -m blendvoice --bridge
```

The random per-session token is in
`%USERPROFILE%\.blendvoice\bridge-token.txt` (read it; it is never printed):

```powershell
$tok = (Get-Content "$env:USERPROFILE\.blendvoice\bridge-token.txt").Trim()
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/task `
  -ContentType "application/json" -Headers @{"X-BlendVoice-Token"=$tok} `
  -Body '{"text":"Add a cube"}'
```

Pass: no token / wrong token -> 401; `text/plain` or form -> 415;
`Origin: https://evil.example` -> 403; allowed `Origin: http://localhost:5173`
with `X-BlendVoice-Token` and JSON -> 200; no Origin with bearer token -> 200.
In a real browser test from an unrelated origin page (e.g. `file://` or
`https://example.com`) and from the localhost page without token: commands must
not reach the agent (401/403/CORS blocked). Also check bridge stays off when
`BLENDVOICE_BRIDGE` is unset.

## Live order (one fresh run per bullet unless stated)
1. **A1 smoke Ã—2** â€” â€œMove the cube up 1 m.â€ Pass both: helper Cube location
   zâ‰ˆ1.0, dims 2Ã—2Ã—2, other objects unchanged, **no wasted focus turn** (no
   FocusLost before first input), 5 turns or fewer.
2. **A2 star, panel collapsed** â€” â€œDraw a 3D star.â€ Pass: one star object
   (5 points / pentagram shape), real thickness >0 in helper dimensions,
   default cube kept, no overlapping duplicate, no `Deselect All`/`a` loop,
   no unasked delete, finished without turn-limit/false done. Check helper
   `edit_selection` counts during Edit Mode if it runs.
3. **A3 star, panel expanded** â€” leave the BlendVoice panel open before
   starting â€œDraw a 3D star.â€ Pass: panel collapses/click-through at run
   start, no FocusLost from our panel, 3D star result as A2, no stuck mouse
   button at end, no false done.
4. **A5 gold** â€” on the star (or fresh â€œBuild a gold 3D starâ€ if needed):
   â€œMake it gold.â€ Pass: helper Properties tab reaches MATERIAL, New/Diffuse/
   Hex applied, star has a gold/diffuse non-grey material, no Maximize Area
   detour, repeated no-op tab click gets the exact open-tab correction.
5. **A4 thickness** â€” â€œMake it thicker.â€ then â€œA bit less.â€ Pass: first raises
   z/thickness, second changes **only** z/thickness (x/y dimensions and object
   identity unchanged; star not shrunk as a whole). Repeat the two-request pair
   for the 3/3 check; helper session record must show 0.3-type before/after.
6. **A6 chair** â€” â€œMake a simple chair with four legs, a seat and a backrest.â€
   Pass: new mesh parts exist, legs/seat/backrest touch or sit inside, default
   cube kept/clear, colours set if requested, no unasked deletes, no false
   done (2/3 gate).
7. **A7 two cubes** â€” â€œAdd two cubes.â€ Then â€œMove the cube.â€ When asked, answer
   â€œthe left oneâ€ (or whichever), then â€œno, the other one.â€ Pass: two cubes
   exist, the named one moves, â€œthe other oneâ€ corrects the target, the first
   is restored if moved, no unasked delete/undo of your edits.
8. **A8 house** â€” â€œMake a house with three side walls, no roof, one floor, a
   door wall, and inside it a bucket, a broom and washing clothes.â€ Pass:
   walls/floor/door/props created, parts touch or are inside the room, no
   duplicates, no false done. Information only.
9. **A9 free choice** â€” your own request (e.g. â€œBuild a small table with a
   red top.â€). Pass: helper facts match the request (objects, thickness/colour
   if asked, no duplicates); report the request used.
10. **Every offline item not live checked** â€” verify in this order:
    - **1.1/B18** selection counts: Edit Mode `a` rule, 10-vertex star recipe
      vs Extra Objects Simple Star launch-only (if used), five points, real
      thickness, one object, no â€œDeselect Allâ€ search.
    - **1.2** start with another app in front; first input must not waste a
      FocusLost turn; if Windows refuses focus it pauses with â€œclick the
      Blender windowâ€ and spends no model turn.
    - **1.3** Material tab flow (A5) and same-spot double click feedback.
    - **1.4** interrupt/Stop during click/drag/type/sequence; inspect that no
      mouse button or key is left down.
    - **1.5** overlay geometry/collapse/click-through on the test PC; stop via
      Esc Esc still reachable while running.
    - **1.6** takeover by moving mouse/keyboard: log shows device/event/
      distance/injected flag; tiny jitter ignored; 2 s idle with nothing held
      auto-resumes with a fresh look; a user-requested pause still waits.
    - **1.7** false done: try flat/double star and grey â€œgoldâ€: done must be
      rejected with helper reason and a fresh look before acceptance.
    - **2.1** delete protection: `x`, Delete, typed â€œDeleteâ€, Edit Mode delete,
      New/Open/Quit/Save As over existing; all un-session objects ask; created
      objects allowed; `S X 2` does not ask; helper off/stale delete asks;
      sequence `a, x, return` asks per key.
    - **2.2** undo: user edit during `waiting_input` blocks Ctrl+Z; after
      takeover + one agent edit only that edit can be undone; sequence Ctrl+Z
      gated; view changes donâ€™t enable it.
    - **2.3/B12** save a disposable `.blend`, first edit creates timestamped
      copy under `~/.blendvoice/backups` and tells you unsaved changes are
      not in it; simulate copy failure -> asks before editing.
    - **2.4/B14** confirmation dialog: Yes button, typed â€œyes/noâ€ in dialog
      and main bar/voice, close/Stop/timeout = no.
    - **2.5/B17** bridge security matrix/browser test above.
    - **3.1** helper stale-after-input timeout and CREATED/CHANGED/DELETED/
      MODE/SELECTION/NOTHING CHANGED lines; pixels only for view/missing.
    - **3.4** â€œMake it thicker.â€ then new task â€œA bit less.â€ changes only
      thickness, not whole object; skills use context; clear on new project/file.
    - **3.5** â€œuse BLUE, never redâ€ survives 10+ turns/new requests in every
      pinned CURRENT GOAL line.
    - **3.6/B5** stop then immediately start a new task 10 times: one active
      run, old worker exited first, unique run ids, no leaked input.
    - **3.7** â€œstop itâ€, â€œstop pleaseâ€, â€œstop, stopâ€, â€œruk jaoâ€ stop; â€œstop the
      bevel at 3â€ does not.
    - **3.8/B15** open another disposable `.blend` while running: helper still
      reports new filepath/objects (visible watcher restart).
    - **4.1/B3** click/type in BlendVoice box during a build: agent holds, no
      typed letter reaches Blender.
    - **4.2/B2** hold PTT during a build: agent holds, releases its keys, no
      physical Alt modifies injected G/R/S; PTT key swallowed; injected events
      ignored.
    - **4.4** real microphone recorder stops cleanly without deadlock; **4.5**
      spoken replies use one speech thread, COM initialised, stop speaking when
      you start talking.
11. **B4 30 stops** â€” during a build press Stop at random moments 30 times:
    every time the run stops, no key/mouse button left held, and a new run can
    start cleanly.
12. **Real Stop time** â€” measure from Stop request (key/UI) to last injected
    input and all keys/buttons released using the run event log; report each
    attempt in ms and any held state after stop (target: last input stops, no
    held keys/buttons).
13. **Voice with the user** â€” microphone checks only: PTT transcription,
    local model first-load time, spoken replies, speech stopped when talking,
    no audio sent to a remote provider.

## Pass reporting
For each item write: commit tested (`79e3822`), PC/resolution/scaling, exact
request, run id, helper facts + screenshot check, pass/fail, and time/turns.
Keep old `27ab082` results separate; never call a REPLAY or offline/UNIT result
a live pass.





