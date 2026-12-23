# BlendVoice web input bar

A minimal **shadcn-structured** Vite + React + TypeScript + Tailwind CSS v4 app
that hosts the voice input bar.

- `src/components/ui/dictation-dune.tsx` — **Dictation Dune** (Louis Studios):
  the BlendVoice input bar. A grain mound rises with the voice level at the
  bottom edge; every recognised word is carried out of the mound by a stream of
  grains and sharpens from blur into text. React only, canvas-drawn, no extra
  dependencies (inline SVG mic icon).
- `src/components/ui/dictation-dune-demo.tsx` — the demo page component
  (`demo` look="glyphs").
- `src/components/ui/glyph-mound-voice-input.tsx` + `demo.tsx` — the previous
  Glyph Mound input bar, kept for reference.
- `src/App.tsx` — uses Dictation Dune as the BlendVoice input bar:
  **Microphone** mode (Web Speech API + getUserMedia level; stopping sends the
  transcript to the local bridge) and **Demo (auto-play)** mode (built-in
  sentence, nothing is sent).

## Run it

```bash
cd web
npm install
npm run dev      # http://localhost:5173
npm run build    # type-check (tsc --noEmit) + production build
```

One command for the whole input bar (also starts the agent bridge):

```powershell
.\web\start-web.ps1   # runs `python -m blendvoice --bridge` (127.0.0.1:8765) + Vite + opens the browser
```

`python -m blendvoice --bridge` alone runs the agent headless with only the
localhost bridge (no Tk overlay) – use it with `npm run dev` in another terminal.

The input bar posts each `onTranscript` result to the local BlendVoice bridge
that `start.ps1` opens automatically:

```
GET  http://127.0.0.1:8765/health
POST http://127.0.0.1:8765/task   {"text": "build me a house"}
```

Opt out with `BLENDVOICE_BRIDGE=0`, or change the port with
`BLENDVOICE_BRIDGE_PORT` (update `BRIDGE_URL` in `src/App.tsx` to match).

Note: in Microphone mode the level comes from `getUserMedia` and the transcript
from the browser's Web Speech API (Chrome/Edge — the browser vendor may process
that audio in the cloud). For fully local speech-to-text use the desktop
overlay (hold Alt+Space, local faster-whisper). Demo mode is purely visual.

## Dictation Dune props (most useful)

| Prop | Type | Default | Notes |
|:--|:--|:--|:--|
| `look` | `"glyphs" \| "dots"` | `"glyphs"` | Grain character of the mound |
| `value` / `defaultValue` / `words` | `string` / `string` / `string[]` | — | Controlled or uncontrolled transcript |
| `listening` / `defaultListening` / `processing` | `boolean` | `false` | Controlled or self-toggled states |
| `level` | `number` (0–1) | — | External voice level (e.g. AnalyserNode) |
| `microphone` | `boolean` | `false` | Built-in mic + Web Speech API |
| `demo` / `demoText` | `boolean` / `string` | `false` | Auto-play a simulated dictation |
| `clearOnStart` | `boolean` | `false` | Empty the transcript on each start |
| `onStart` / `onStop(text)` / `onTranscript(text)` / `onError(err)` | callbacks | — | `onStop` gets the final transcript |
| `placeholder` / `listeningLabel` / `processingLabel` | `string` | — | Copy shown in the pill |
| `color`, `muted`, `surface`, `border`, `buttonColor`, `background`, `font` | `string` | dark theme | Colours |
| `size` | `number` | auto-fit | Fixed scale (1 = 16 px type) |
| `onTranscript` | — | — | See above |
| `className` / `style` | | | Root element |
| `ref` → `DictationDuneHandle` | `{ start, stop, pushWord, clear }` | — | Imperative control |

## Layout (shadcn defaults)

| What | Where |
|:--|:--|
| Components | `web/src/components/` → alias `@/components` |
| **UI components** | `web/src/components/ui/` → alias `@/components/ui` |
| Styles / theme tokens | `web/src/index.css` (Tailwind v4, CSS variables) |
| `cn()` helper | `web/src/lib/utils.ts` |
| shadcn config | `web/components.json` |

### Why `/components/ui`?

The shadcn CLI (`npx shadcn@latest add …`) writes components into the `ui`
alias from `components.json` — by default `@/components/ui`, i.e.
`src/components/ui`. Registry components and snippets (like the demo here) import
from `@/components/ui/<name>`, and `components.json` must agree with the
TypeScript/Vite `@` alias so those imports resolve. Keeping that folder
structure means future `shadcn add` components and this one coexist without
rewriting imports.

## If you start a fresh project instead

```bash
# 1. Vite + React + TypeScript
npm create vite@latest web -- --template react-ts
cd web

# 2. Tailwind CSS v4 (Vite plugin) + the `@` alias
npm install tailwindcss @tailwindcss/vite
npm install -D @types/node
#   vite.config.ts: plugins: [react(), tailwindcss()], alias "@" -> ./src
#   tsconfig.json:  "paths": { "@/*": ["./src/*"] }
#   src/index.css:  @import "tailwindcss"; + :root tokens + @theme { ... }

# 3. shadcn CLI (components.json, lib/utils.ts, CSS variables)
npx shadcn@latest init
#   (or add components.json + src/lib/utils.ts by hand as in this folder)

# 4. Copy the component
#   src/components/ui/glyph-mound-voice-input.tsx
#   src/components/ui/demo.tsx
```

## Component props

| Prop | Type | Default | Notes |
|:--|:--|:--|:--|
| `variant` | `"glyph" \| "dots"` | `"glyph"` | Glyph characters or a dot matrix for the mound |
| `phrase` | `string` | built-in sentence | The words the input "hears" |
| `placeholder` | `string` | `"Tap the key and speak"` | Shown while empty |
| `listeningLabel` | `string` | `"Listening…"` | Shown from tap until the first word lands |
| `autoPlay` | `boolean` | `true` | Loop the whole take without interaction |
| `height` | `string \| number` | `"100svh"` | Stage height |
| `className` | `string` | `""` | Extra classes on the stage |
| `onTranscript` | `(text: string) => void` | — | Fires once per finished take with the full transcript |

Dependencies: React only at runtime (the icons are inline SVG from the
component); `lucide-react`, `clsx` and `tailwind-merge` are installed for
standard shadcn components you may add later.

Note: the pasted component had a line-broken regex in
`phrase.trim().split(...)`; it was fixed to `/[\s]+/`-equivalent
`/[ \t\r\n]+/` so the file compiles.
