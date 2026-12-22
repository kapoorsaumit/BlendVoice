import { useState } from "react"
import GlyphMoundVoiceInput from "@/components/ui/glyph-mound-voice-input"

const BRIDGE_URL = "http://127.0.0.1:8765/task"

/**
 * BlendVoice input bar.
 *
 * GlyphMoundVoiceInput is the voice/typed input bar: tap the mic, the glyph
 * mound rises, the words fly out and land as text, then `onTranscript` fires
 * with the full sentence, which is POSTed to the local BlendVoice agent bridge
 * (started automatically by `start.ps1`, 127.0.0.1:8765).
 */
export default function App() {
  const [transcript, setTranscript] = useState("")
  const [status, setStatus] = useState("")

  const handleTranscript = async (text: string) => {
    const clean = text.trim()
    setTranscript(clean)
    if (!clean) return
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
  }

  return (
    <main className="relative min-h-svh w-full bg-background">
      <GlyphMoundVoiceInput variant="glyph" autoPlay={false} onTranscript={handleTranscript} />
      {(transcript || status) && (
        <div className="pointer-events-none fixed inset-x-0 bottom-5 flex flex-col items-center gap-1 px-4 text-center text-xs text-muted-foreground">
          {transcript ? <p className="m-0 max-w-xl text-sm text-foreground/85">“{transcript}”</p> : null}
          {status ? <p className="m-0">{status}</p> : null}
        </div>
      )}
    </main>
  )
}
