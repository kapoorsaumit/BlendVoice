import { useCallback, useState } from "react"
import { DictationDune } from "@/components/ui/dictation-dune"

const BRIDGE_URL = "http://127.0.0.1:8765/task"

/**
 * BlendVoice input bar — Dictation Dune.
 *
 * - Microphone mode: the browser asks for the mic when you press the button;
 *   getUserMedia drives the grain mound's level and the Web Speech API fills
 *   the transcript. Pressing stop sends the finished sentence to the local
 *   BlendVoice bridge (started by start.ps1 on 127.0.0.1:8765), which hands it
 *   to the agent as a task / correction.
 * - Demo mode: Dictation Dune dictates its built-in sentence in a loop, nothing
 *   is sent anywhere.
 */
export default function App() {
  const [demoMode, setDemoMode] = useState(false)
  const [status, setStatus] = useState("")
  const [lastSent, setLastSent] = useState("")

  const sendToBridge = useCallback(async (text: string) => {
    const clean = text.trim()
    if (!clean) {
      setStatus("Nothing was recognised — try again.")
      return
    }
    setLastSent(clean)
    setStatus("Sending to BlendVoice…")
    try {
      const res = await fetch(BRIDGE_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: clean }),
      })
      const data = await res.json().catch(() => ({}))
      setStatus(res.ok ? `Sent to BlendVoice (${data.state || "ok"})` : `BlendVoice said: ${data.error || res.status}`)
    } catch {
      setStatus("Bridge not reachable — run start.ps1 so BlendVoice listens on 127.0.0.1:8765.")
    }
  }, [])

  return (
    <main className="relative flex h-svh min-h-[420px] w-full flex-col items-center justify-center overflow-hidden bg-[#0f0f0f] text-neutral-200">
      <div className="flex w-full flex-1 items-center justify-center">
        <DictationDune
          key={demoMode ? "demo" : "mic"}
          look="glyphs"
          style={{ width: "100%", height: "100%" }}
          demo={demoMode}
          microphone={!demoMode}
          clearOnStart
          placeholder="Press the mic and say: build me a small 3D house"
          listeningLabel="Go ahead..."
          processingLabel="sending"
          ariaLabel="BlendVoice dictation"
          onStop={demoMode ? undefined : (text) => void sendToBridge(text)}
          onError={(err) => setStatus(err.message)}
        />
      </div>

      <div className="pointer-events-none absolute inset-x-0 bottom-5 flex flex-col items-center gap-2 px-4 text-center text-xs text-neutral-500">
        {lastSent ? <p className="m-0 max-w-xl text-sm text-neutral-200">“{lastSent}”</p> : null}
        {status ? <p className="m-0">{status}</p> : null}
        <div className="pointer-events-auto flex items-center gap-1 rounded-full border border-neutral-800 bg-neutral-900/80 p-1 text-[11px]">
          <button
            type="button"
            onClick={() => {
              setDemoMode(false)
              setStatus("")
            }}
            className={`rounded-full px-3 py-1 transition-colors ${demoMode ? "text-neutral-400 hover:text-neutral-200" : "bg-neutral-700 text-neutral-100"}`}
          >
            Microphone
          </button>
          <button
            type="button"
            onClick={() => {
              setDemoMode(true)
              setStatus("")
            }}
            className={`rounded-full px-3 py-1 transition-colors ${demoMode ? "bg-neutral-700 text-neutral-100" : "text-neutral-400 hover:text-neutral-200"}`}
          >
            Demo (auto-play)
          </button>
        </div>
      </div>
    </main>
  )
}
