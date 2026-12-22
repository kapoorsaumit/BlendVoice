# BlendVoice web input bar

A minimal **shadcn-structured** Vite + React + TypeScript + Tailwind CSS v4 app
that hosts the voice input bar component:

- `src/components/ui/glyph-mound-voice-input.tsx` — the input bar (canvas glyph
  mound + word particles + mic button).
- `src/components/ui/demo.tsx` — the auto-playing demo wrapper.
- `src/App.tsx` — uses the component as the BlendVoice input bar and wires
  `onTranscript`.

## Run it

```bash
cd web
npm install
npm run dev      # http://localhost:5173
npm run build    # type-check (tsc --noEmit) + production build
```

The input bar posts each `onTranscript` result to the local BlendVoice bridge
that `start.ps1` opens automatically:

```
GET  http://127.0.0.1:8765/health
POST http://127.0.0.1:8765/task   {"text": "build me a house"}
```

Opt out with `BLENDVOICE_BRIDGE=0`, or change the port with
`BLENDVOICE_BRIDGE_PORT` (update `BRIDGE_URL` in `src/App.tsx` to match).

Note: the component animates the `phrase` prop — it does not capture a real
microphone. For real dictation, feed text from the local Whisper transcriber
(Tk overlay, hold Alt+Space) or pass your own STT result to `onTranscript`.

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
