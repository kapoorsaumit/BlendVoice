# BlendVoice for Blender 4.5 LTS and 2.79

Give BlendVoice a brief such as “Make a scene with a boy standing with his
mother, a cottage and trees.” A separate Blender window shows scripted construction
in perspective as each group is built. Drag the middle mouse button to orbit.
Say “Blender, slow down” or “Blender, speed up” to switch the interval
between stages from 0.16 to 1.8 seconds and back. Individual operations can
take longer. Pause and stop take effect between stages. Interrupted windows
stay open. Keep manual edits for after the save.

Try “Make a pirate ship”. Alongside the editable scene, ship.glb contains
a static, single-mesh ship with vertex colors, without ocean or lights.
The export uses local dimensions and needs a vertex-color material in the
destination engine. It has no collision shapes, animation or LODs.

Live builds check the object groups in memory and save the file.
Use --no-open to build in the background, render a preview, check contrast
and reopen the saved file for verification.

**New builds** switches between Automatic, Blender 4.5 and Blender 2.79.
Automatic uses the portable 4.5 installation when available. Modern builds
use Cycles on the CPU and local [Poly Haven](https://polyhaven.com) CC0
assets. Look in credits.json for the materials and models used in each
modern project. The verified starter pack has 24 texture sets, 5 HDRIs
and 7 models. Try a pirate ship, a cottage with pines and a lamp, a castle, a windmill
or a wooded island. A large tree can add hundreds of MB to a saved file.

**Use last scene** selects the latest verified editable file in the local
SQLite history. **Show output** opens the output folder. After a build,
try “make the roof blue”, “move the house left 1” or “add a lamp on the
right”. These commands open the last saved file in a new window and edit
a copy. Save any manual work first. Movement requires a unique named group.
Edits inherit the file's original Blender version. Files created before
group tracking was available are outside this history.

## First build

On this PC, double-click **start.bat**, click the bar and type your brief.
Select **Hands-free** to listen for “Blender, build an island map.” Say
“Blender, add a house and trees” during the build to restart with the
correction. In-progress corrections and unsupported revisions rebuild from the brief. They
do not merge hand edits. Say “Blender, stop listening” to turn the mic
off. **Esc twice** stops the task. Hold **Alt+Space** for push-to-talk.

To skip “Blender”, enable **Allow commands without wake word**. The local
filter checks the phrasing and uses Qwen for ambiguous new requests.
Speech can be misclassified. Keep the wake word on in shared rooms. Up to two more phrases are queued during transcription. Use the buttons for confirmations.

**Model key** takes a Token Harbor key for this session only. The default
planner is DeepSeek Flash on Token Harbor. A build normally needs one
structured reply. A failed request or invalid reply may use one retry.
A configured fallback model can incur charges. Failed planning falls back
to available local presets. The local examples work without an API key.

### Spoken image selection on Windows

1. Say “Blender, search Google Images for Pirates of Caribbean ship model”.
2. Wait for the images to load. Say “Blender, open the fourth image”.
3. Watch the builder in a new Blender window with the reference in the Image Editor.
   Use “Blender, slow down”, “Blender, pause” and “Blender, resume” during the build.

Typed requests and push-to-talk also work without the wake word. The search opens
Chrome or falls back to Brave. Keep the English Google Images results tab active
in its window and avoid scrolling while the thumbnail is being read. Selection
counts fully visible large images in reading order, excluding small icons and
partially visible rows. Browser zoom, ads and accessibility support can change
the count. Google receives the search text. The browser window is captured
locally on selection and only the chosen thumbnail is saved and packed in the
project. Browser selections stay local even if an earlier file was shared.
The tool leaves the results page in place and does not simulate a mouse drag.
Ship references adapt sail and hull colors and mast heights on a three-mast
template. Other browser images use the supported outdoor layout detector.
This is approximate modeling from one view.

**Reference image** attaches a PNG, JPEG or WebP until you click **Clear
reference**. Local builds use SegFormer detection and approximate editable
placement of houses, trees, mountains, palms and bridges. Explicitly ask
for a relief for a textured depth surface with no hidden sides. With a key you can explicitly opt to
share a resized copy for an approximate object layout. The local reference
copy and depth map are saved in the output folder. Remove the reference
before switching to a different task.

Open **scene-output** for each build's scene.blend, plan.json,
verified.json and build.log. Live runs also write steps.txt. Background runs write preview.png. An interrupted folder can contain partial files.
To save without opening another Blender window, run these commands in PowerShell.

```powershell
.\start.bat --no-open --text "Build a forest village"
.\start.bat --no-open --reference "C:\images\coast.jpg" --text "Create a relief"
```

On a Windows x64 PC with Python 3.10+ on PATH, extract the setup archive and
run **setup.bat**. It installs Python dependencies under .venv, downloads
portable Blender, llama.cpp, models and the outdoor pack. Internet access
is required for setup. Blender 2.79 is optional for the older manual workflow.
Allow at least 6 GB free plus space for outputs. Alternatively install manually.

```powershell
python -m pip install -r requirements.txt
python scripts/install_scene_models.py
python scripts/install_portable.py
python scripts/install_outdoors.py
.\start.bat --check
```

The compact local [Qwen 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)
classifies uncertain voice commands and suggests a primary subject when local
presets cannot parse the brief. It runs in llama.cpp with a closed grammar.
[SegFormer](https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512)
estimates outdoor regions. The additional CLIP and depth models total about 183 MB from
[Xenova CLIP ViT-B/32](https://huggingface.co/Xenova/clip-vit-base-patch32)
and [Depth Anything V2 Small](https://huggingface.co/onnx-community/depth-anything-v2-small).
Speech recognition uses faster-whisper base.en, downloaded separately on first use.
CLIP matches categories and compares text. It does not generate an open-ended plan.
Local presets cover cottages, woodland, islands and stylized family scenes.
The fixed Blender script contains reusable geometry and procedural materials.
The cloud planner can combine those assets and primitive shapes in new layouts.
The renderer does not run Python returned by a model.

## Editing the active Blender window

For visible mouse and keyboard editing, use a short instruction such as
“move it up two” with a single object selected. The read-only helper must
be active for these shortcuts. Start Blender through BlendVoice to load it.
Use **--manual** for the older screen-driven workflow on build requests.
Manual mode has no default total step limit. Ten steps without verified progress stop the task. An explicit **--max-turns** stays fixed. Repeated failures, a stale
scene, the spending cap or a stop command can still halt work.
The examples and historical measurements below refer to this older workflow.

## 🎙 Say something

Pick a sentence to see what the agent is designed to do with it.

<details>
<summary><b>"Build me a 3D house."</b></summary>
<br>

| It presses | You see |
|:--|:--|
| <kbd>Tab</kbd>, <kbd>S</kbd> <kbd>X</kbd> <kbd>2.4</kbd> <kbd>Enter</kbd> … | Walls stretch to 4.8 × 3.6 × 2.6 |
| <kbd>Space</kbd> → Add Circle → <kbd>F9</kbd> → 4 vertices | The roof ring appears |
| <kbd>E</kbd> <kbd>Z</kbd> <kbd>1.7</kbd> <kbd>Enter</kbd>, <kbd>S</kbd> <kbd>0</kbd> | It collapses into a pyramid roof |
| Material tab → Hex → <kbd>8B3A2E</kbd> | The roof turns red |
| Add Cube, typed scale + move | Door, windows, chimney, ground |
| <kbd>Shift</kbd> <kbd>Z</kbd> | Rendered view shows cream / red / brown / blue |

💬 *"Done. Cream walls, red pyramid roof, brown door, two blue windows, brick chimney, green ground."*

This exact recipe (including the colour picker positions) is verified end-to-end in real Blender 2.79; the
helper reports every object's diffuse colour by hex after the build.

</details>

<details>
<summary><b>"Make me a small island map."</b></summary>
<br>

<kbd>Space</kbd> → Add Plane → scale → blue material … an island from a scaled,
filled circle extruded up, a cone mountain, a river, all with materials.
Verified end-to-end in real Blender 2.79 (water, island, mountain and river all
report their hex colours in the helper).

</details>

<details>
<summary><b>"Draw a 3D star."</b></summary>
<br>

| It presses | You see |
|:--|:--|
| <kbd>Space</kbd> → Add Circle, 10 vertices | A ring appears |
| <kbd>Tab</kbd>, then Search → Checker Deselect | Every other point stays lit |
| <kbd>S</kbd> <kbd>0.45</kbd> <kbd>Enter</kbd> | The ring snaps into five points |
| Search → Deselect All → <kbd>A</kbd> <kbd>F</kbd>, <kbd>E</kbd> <kbd>0.3</kbd> <kbd>Enter</kbd> | A face, then thickness |
| Material tab → Hex → <kbd>D4A017</kbd>, <kbd>Shift</kbd> <kbd>Z</kbd> | A gold star (20 verts, 12 polys) |

💬 *"Done. Five points, 0.3 thick, gold."*

</details>

<details>
<summary><b>"Move the cube."</b> &nbsp;(there are two cubes)</summary>
<br>

💬 *"The left one or the right one?"*

It asks one short question, then moves.

</details>

<details>
<summary><b>"No, the other one."</b></summary>
<br>

<kbd>Ctrl</kbd> <kbd>Z</kbd> → look again → select the other cube → repeat the move.
It only undoes its own work, never yours.

</details>

<details>
<summary><b>"STOP."</b></summary>
<br>

<kbd>Esc</kbd> <kbd>Esc</kbd> works too. Queued actions are cleared, held keys and
mouse buttons are released, and an unfinished grab/rotate/scale is cancelled with
a real <kbd>Esc</kbd>. "Stop" is recognised on your machine, so it never waits
for the model. Measured: state switches to stopped in ~30 ms.

</details>

<details>
<summary><b><i>*you grab the mouse*</i></b></summary>
<br>

You're in control immediately. When you finish, it looks at the screen again
before continuing.

</details>

<details>
<summary><b>"Delete everything."</b></summary>
<br>

💬 *"Everything? Are you sure?"*

It is quick to act, except when the action could cost you your work.

</details>

## ⭐ Go on, grab it

This is a real 3D model living inside the README. **Drag to rotate it and scroll to zoom.**

```stl
solid star
facet normal -0.568 0.236 0.788
outer loop
vertex 0 0 3
vertex 0 10 0
vertex -2.645 3.641 0
endloop
endfacet
facet normal -0.049 0.614 0.788
outer loop
vertex 0 0 3
vertex -2.645 3.641 0
vertex -9.511 3.090 0
endloop
endfacet
facet normal -0.400 -0.467 0.788
outer loop
vertex 0 0 3
vertex -9.511 3.090 0
vertex -4.280 -1.391 0
endloop
endfacet
facet normal -0.599 0.143 0.788
outer loop
vertex 0 0 3
vertex -4.280 -1.391 0
vertex -5.878 -8.090 0
endloop
endfacet
facet normal 0.321 -0.525 0.788
outer loop
vertex 0 0 3
vertex -5.878 -8.090 0
vertex 0 -4.5 0
endloop
endfacet
facet normal -0.321 -0.525 0.788
outer loop
vertex 0 0 3
vertex 0 -4.5 0
vertex 5.878 -8.090 0
endloop
endfacet
facet normal 0.599 0.143 0.788
outer loop
vertex 0 0 3
vertex 5.878 -8.090 0
vertex 4.280 -1.391 0
endloop
endfacet
facet normal 0.400 -0.467 0.788
outer loop
vertex 0 0 3
vertex 4.280 -1.391 0
vertex 9.511 3.090 0
endloop
endfacet
facet normal 0.049 0.614 0.788
outer loop
vertex 0 0 3
vertex 9.511 3.090 0
vertex 2.645 3.641 0
endloop
endfacet
facet normal 0.568 0.236 0.788
outer loop
vertex 0 0 3
vertex 2.645 3.641 0
vertex 0 10 0
endloop
endfacet
facet normal -0.568 0.236 -0.788
outer loop
vertex 0 0 -3
vertex -2.645 3.641 0
vertex 0 10 0
endloop
endfacet
facet normal -0.049 0.614 -0.788
outer loop
vertex 0 0 -3
vertex -9.511 3.090 0
vertex -2.645 3.641 0
endloop
endfacet
facet normal -0.400 -0.467 -0.788
outer loop
vertex 0 0 -3
vertex -4.280 -1.391 0
vertex -9.511 3.090 0
endloop
endfacet
facet normal -0.599 0.143 -0.788
outer loop
vertex 0 0 -3
vertex -5.878 -8.090 0
vertex -4.280 -1.391 0
endloop
endfacet
facet normal 0.321 -0.525 -0.788
outer loop
vertex 0 0 -3
vertex 0 -4.5 0
vertex -5.878 -8.090 0
endloop
endfacet
facet normal -0.321 -0.525 -0.788
outer loop
vertex 0 0 -3
vertex 5.878 -8.090 0
vertex 0 -4.5 0
endloop
endfacet
facet normal 0.599 0.143 -0.788
outer loop
vertex 0 0 -3
vertex 4.280 -1.391 0
vertex 5.878 -8.090 0
endloop
endfacet
facet normal 0.400 -0.467 -0.788
outer loop
vertex 0 0 -3
vertex 9.511 3.090 0
vertex 4.280 -1.391 0
endloop
endfacet
facet normal 0.049 0.614 -0.788
outer loop
vertex 0 0 -3
vertex 2.645 3.641 0
vertex 9.511 3.090 0
endloop
endfacet
facet normal 0.568 0.236 -0.788
outer loop
vertex 0 0 -3
vertex 0 10 0
vertex 2.645 3.641 0
endloop
endfacet
endsolid star
```

You just moved it by hand. BlendVoice lets you do it by asking.

## How manual mode works

```mermaid
flowchart LR
    V([🎙 Your voice]) --> T[Local speech<br>to text]
    T --> M{{Vision model}}
    S[Blender<br>window image] --> M
    M --> G[🛡 Safety gate]
    G --> H[🖱 Real mouse<br>and keyboard]
    H --> B[(Blender 2.79)]
    B -- looks again --> S

    classDef hot fill:#ff8a1f,stroke:#ff8a1f,color:#12151c
    classDef cool fill:#12151c,stroke:#35d6c3,color:#e8ebf2
    class V,H hot
    class T,M,S,G,B cool
```

**Look. Act. Look again.** It works in short batches (1–12 actions) and checks the
screen between them. Input goes through a safety gate, then a foreground check,
then real `SendInput` mouse/keyboard events. An optional read-only Blender helper
(it is never required) reports mode, selection, dimensions and material colours
as plain text facts for verification.

## 🛡 Designed to be trusted

| Promise | How it is kept |
|:--|:--|
| **Your voice stays home** | Speech is transcribed locally (faster-whisper), then the audio is deleted |
| **It types only in Blender** | The foreground window is verified before every input |
| **Your work is protected** | Existing files are backed up before the first edit; destructive actions ask first |
| **No surprise bills** | A daily spending cap (default $1) and a per-request cost line; check the configured base URL before setting any environment key |
| **You always win** | Touch the mouse or keyboard and it yields |

**What leaves your machine in manual cloud mode** includes instructions and images of the Blender window sent to the vision
model's provider (DeepSeek V4.1 Flash) during the run.
**What never leaves:** your audio, and anything you type outside Blender (there is
no path for it — BlendVoice cannot type into other apps).

## 🎯 The bar

Measured on this machine (Windows 11, 1366×768, Blender 2.79), **real Blender
input** — geometry rows with the *scripted planner* (no model call), the live
rows end-to-end with Token Harbor's **free** `deepseek-v4.1-flash:free` (real
Blender + real vision screenshots, cost $0.00).

| Moment | Target | Measured |
|:--|--:|:--:|
| Stops when told | < 200 ms | ~30 ms (state) |
| Simple cube (launch + add) | < 8 s | ~45 s incl. Blender cold start; ~6 turns |
| Full 3D star (10-point, gold) | < 40 s | ~20 s, 15 turns |
| Bucket prop (scripted planner) | — | body, 2 bands, handle + hex colours set (helper-verified); captured view was not zoomed onto the 0.36 m prop |
| 3D house (walls/roof/door/windows/chimney) | — | ~117 s, 39 turns (scripted) |
| Island map (water/island/mountain/river) | — | ~59 s, 21 turns (scripted) |
| Live model turn (vision reply, free tier) | < 3 s | ~4–6 s; "say hello" 3 turns / 19.8 s |
| **Live model: house task** (3 walls, floor, door wall, bucket, broom, clothes) | — | **40 turns / 320 s / $0.00**, verified `done`; 21 objects, rough props, no colours |

- **Live model house task** (run `20261223-144030`, recording kept under the
  run's `runs/` folder; copy in `review/checkpoint-4.md`): the model built the
  floor slab, three side walls, a fourth wall with a door frame + panels, a
  bucket cylinder on the floor and broom/cloth pieces, then claimed done; a
  fresh-screenshot verification turn confirmed it and the run finished `done`.
  It is honest but rough: some props ended up outside the walls, nothing was
  coloured with materials, the rendered view shows dark lamp-shadow patches,
  and the model spent several turns orbiting/zooming. The polished house, room
  and bucket demos are the scripted-planner runs.
- **Voice end-to-end** (mic → STT → model → Blender) still awaits a real
  microphone test; the typed path above is fully live.

## 🗺 Roadmap

- [x] **Base:** fork Freefall (MIT, pinned), audit, open Blender, add a cube, stop mid-action
- [x] **Control:** shortcuts, typed numbers, operators, materials, Numpad view keys (`numpad1/3/7/5`, registered through the same input path) — star verified in real 2.79
- [ ] **Voice:** push-to-talk, corrections, pause, takeover *(local STT verified with synthesized speech and the Alt+Space guard hook is verified; real-microphone capture and TTS still pending; typed live end-to-end verified via the free Token Harbor tier)*
- [x] **Range:** house, island map, star/gear recipes with materials + text/Unicode typing
- [x] **Hardening:** 69 unit tests, stop-mid-action gate, loop/cycle protection (identical creating batches are blocked so they cannot stack duplicate geometry), self-repair turns, logs, fallback model, localhost bridge for the web input bar, one-command start

**Not promised:** detailed sculpting, characters and rigging. It will try, and it
will warn you first.

## 🚀 Install

Windows 10/11, Python 3.10+ and **Blender 2.79** are required. Local commands work without a model key.

```bash
git clone https://github.com/kapoorsaumit/BlendVoice.git
cd BlendVoice
python -m pip install -r requirements.txt
```

**BlendVoice uses Token Harbor by default** (`https://tokenharbor.ai`).
Set your own key in the environment; it is never stored in the repo:

```powershell
$env:BLENDVOICE_API_KEY = "thk_..."     # your Token Harbor key
python -m blendvoice
```

The default model name `deepseek-flash` maps to `deepseek-v4.1-flash:free`
(free allowance). To use paid Token Harbor variants set
`$env:BLENDVOICE_MODEL = "deepseek-v4.1-flash-1214"` (needs wallet balance), or
set `$env:BLENDVOICE_FALLBACK_MODEL = "deepseek-v4.1-flash-1214"` to continue
when the free allowance returns HTTP 429. The daily cap defaults to $1.

For official DeepSeek or another OpenAI-compatible gateway, set the base URL
explicitly as well:

```powershell
$env:DEEPSEEK_API_KEY = "sk-..."
$env:BLENDVOICE_BASE_URL = "https://api.deepseek.com"
python -m blendvoice
```

When the gateway returns **429** (the weekly free allowance is used up) or
**402** (no plan / wallet balance), BlendVoice shows a short message with the
reset time instead of retrying uselessly; with `BLENDVOICE_FALLBACK_MODEL` set
it automatically continues on that model (billed with the paid rate card).

On Token Harbor the default `:free` variant runs against the account's **free
allowance** (billed $0). To use the paid, lower-latency variants instead, set
`BLENDVOICE_MODEL` explicitly to e.g. `deepseek-v4.1-flash-1214` or
`deepseek-v4.1-flash-1214-fast` (requires wallet balance).
The key is used only for the configured host, is never stored in the repo, and
is redacted from error messages. Official DeepSeek and Token Harbor use their
matching rate cards (or the $0 free card). Blender 2.79 discovery follows:

```powershell
$env:BLENDVOICE_BLENDER_EXE = "C:\path\to\blender-2.79-windows64\blender.exe"
```

**One-command start (GUI):**

```powershell
.\start.ps1
```

or double-click `start.bat`. The launcher
opens a **small always-on-top pill** at the top-centre of the screen: state dot
+ word, today's spend, and a one-line subtitle where BlendVoice types its
replies out on screen. The pill **glows softly** while listening (red), working
(blue) or done (green). **Click the pill** to expand the chat feed, typed input
and Pause/Stop/Speak; click again to fold it back. A small ring **halo follows
the cursor** while BlendVoice is driving Blender so you can always tell it is
active. Hold **Alt+Space** to talk (release to send) and press
<kbd>Esc</kbd><kbd>Esc</kbd> to stop.

Speed: model calls run with DeepSeek thinking disabled (the free model otherwise
burns the whole reply budget on hidden reasoning), the prompt is compact
(BASE_PROMPT ~6.4k chars instead of 15k; history 6k chars; newest 2 screenshots
by default), and identical replies / alternating loops stop the run quickly
instead of spinning. Live latency is dominated by the gateway's queue for the
free model (~4–6 s per turn); `--fast` (or `BLENDVOICE_FAST=1`) sends 1
screenshot + 1 skill + 3k history for the shortest prompts, and a paid faster
model id (`BLENDVOICE_MODEL=deepseek-v4.1-flash-1214-fast`) removes the queue
wait. The agent also reads the screen first: fixed skill coordinates are only
hints for the default layout, and the helper prints `LAYOUT WARNING` when an
editor is maximized (restore it before clicking fixed positions).

Headless one-shot (good for a first check without the mic):

```bash
python -m blendvoice --text "Build me a small 3D house." --record
python -m blendvoice --check   # environment diagnostics
```

### Prop modeling at White Chapel level

`skills/prop-modeling.md` and `skills/chapel-props.md` teach the agent to build
**White Chapel–style low-poly props** (real-world metres, 100–3,000 verts,
2–6 flat materials per prop, separate objects per part). The target sizes, poly
budgets and part counts were measured read-only from the 75 FBX props in
`E:\blender\chapel` (lantern 0.19×0.17×0.42, pillar candle 0.07×0.08×0.17,
bucket 0.32×0.31×0.39, broom 0.34×0.07×1.4, cupboard 1.16×0.6×1.88 in 3 parts,
chalkboard 0.32×0.23, hymnal 0.16×0.23×0.03, metal box 0.41×0.28×0.25, …).
Recipes cover lantern, candles, bucket, broom, watering can, cupboard,
chalkboard, hymnal/book, metal box + hasp, jar, paper notes, pencil, chalk,
ruler, lollipop and trowel, plus the verified primitive sizes and the
colour-per-part flow.

### Web input bar (optional)

`web/` is a small **shadcn-structured** Vite + React + TypeScript + Tailwind v4
app that hosts the **Dictation Dune** voice input bar (Louis Studios): a grain
mound that rises with the voice level, with every recognised word carried out
of the mound by a stream of grains that sharpens into text. `App.tsx` uses it
as BlendVoice's web input bar:

- `web/src/components/ui/dictation-dune.tsx` — the input bar component
- `web/src/components/ui/dictation-dune-demo.tsx` — its auto-playing demo
- `web/src/components/ui/glyph-mound-voice-input.tsx` + `demo.tsx` — previous
  Glyph Mound input bar, kept for reference
- `web/src/App.tsx` — **Microphone** mode (Web Speech API + getUserMedia level)
  and **Demo (auto-play)** mode (built-in sentence, nothing sent). The local
  agent bridge is **off by default**.

Note: Microphone mode uses the browser's Web Speech API (Chrome/Edge — the
vendor may process audio remotely); the Tk overlay (hold Alt+Space) keeps
speech-to-text fully local.

```bash
cd web && npm install && npm run dev    # http://localhost:5173
```

### Enabling the local bridge (opt-in, token-protected)

The bridge is off unless `BLENDVOICE_BRIDGE=1`. Start it headless (or set the
same variable before the normal UI):

```powershell
$env:BLENDVOICE_BRIDGE = "1"
$env:BLENDVOICE_BRIDGE_PORT = "8765"
python -m blendvoice --bridge
```

A random per-session token is written to
`%USERPROFILE%\.blendvoice\bridge-token.txt` (override the path with
`BLENDVOICE_BRIDGE_TOKEN_FILE`; the token is never printed or logged). Every
`POST /task` or `POST /text` must send `Content-Type: application/json` and
the token in `X-BlendVoice-Token: <token>` (or `Authorization: Bearer <token>`).
Browser requests with an `Origin` are accepted only from localhost origins
(`http://localhost:*`, `http://127.0.0.1:*`, `https://localhost:*`); requests
with no `Origin` are accepted only with the token. Example for a test harness:

```powershell
$tok = (Get-Content "$env:USERPROFILE\.blendvoice\bridge-token.txt").Trim()
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/task `
  -ContentType "application/json" -Headers @{ "X-BlendVoice-Token" = $tok } `
  -Body '{"text":"Add a cube"}'
```

`web/start-web.ps1` now launches the bridge only when you set
`BLENDVOICE_BRIDGE=1` and its browser client must send the token header.

See [`web/README.md`](web/README.md) for the folder layout, props, why
`components/ui` matters to the shadcn CLI, and fresh-project setup steps.

A run keeps a recording under `~/.blendvoice/runs/`: the screenshot before/after
every action, the events JSONL and the final verification image.

### Tests

Install the runtime plus test dependencies in a virtual environment:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest tests/test_blendvoice.py tests/test_scene_builder.py -p no:anyio -q
```

`requirements.txt` contains only BlendVoice's runtime packages. `requirements-dev.txt`
adds pytest and the inherited Freefall dependencies (`websockets`, `mcp`,
`pydantic`, ...) needed if you run the full `pytest tests/` suite; those full-suite
tests also target the upstream Freefall project, so `tests/test_blendvoice.py` is
the BlendVoice test file.

### Logs & self-repair

- **Logs:** every run appends to a rotating local log at
  `~/.blendvoice/blendvoice.log` — state changes, model requests (model id,
  HTTP status, token usage), replies, actions, failures, recovery turns,
  confirmations and costs. `python -m blendvoice --check` prints the exact
  path. API keys are never written to it and nothing is uploaded.
  `BLENDVOICE_LOG_LEVEL=DEBUG` adds every action/result line;
  `BLENDVOICE_LOG_FILE=<path>` moves the file.
- **Self-repair turns:** when something goes wrong (a failure repeats, a reply
  can't be used, the same batch is sent twice, an input fails), BlendVoice
  captures a **fresh screenshot** and sends it back to the model with the issue
  description and helper facts, asking it to diagnose from the screen what
  happened and reply with a corrective JSON batch. Up to 4 recovery turns per
  run; each one is logged as `recovery_turn` and recorded as `issue-NN-*.jpg`.

## 💡 What would you ask it to make?

[**Open an issue with one sentence.**](https://github.com/kapoorsaumit/BlendVoice/issues/new?title=%22Make%20me%20a...%22) The best ones may become test cases.

---

<div align="center">

**Stop memorising shortcuts. Start describing things.**

<sub>BlendVoice is an independent project and is not affiliated with or endorsed by
the Blender Foundation or DeepSeek. It is a fork of
[Freefall](https://github.com/walidboulanouar/freefall) (MIT), pinned at commit
`67d3757` — see [NOTICE.md](NOTICE.md) and [docs/UPSTREAM_AUDIT.md](docs/UPSTREAM_AUDIT.md).</sub>

</div>