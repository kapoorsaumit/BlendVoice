import { useState } from "react"
import GlyphMoundVoiceInput from "@/components/ui/glyph-mound-voice-input"

/**
 * BlendVoice input bar.
 *
 * GlyphMoundVoiceInput is the voice/typed input bar for BlendVoice: tap the mic,
 * the glyph mound rises, the recognised words fly out and land as text, then
 * `onTranscript` fires with the full sentence (ready to hand to the agent).
 */
export default function App() {
  const [transcript, setTranscript] = useState("")
  const [history, setHistory] = useState<string[]>([])

  const handleTranscript = (text: string) => {
    const clean = text.trim()
    setTranscript(clean)
    if (clean) setHistory((prev) => [clean, ...prev].slice(0, 5))
  }

  return (
    <main className="relative min-h-svh w-full bg-background">
      <GlyphMoundVoiceInput variant="glyph" autoPlay={false} onTranscript={handleTranscript} />
      {(transcript || history.length > 0) && (
        <div className="pointer-events-none fixed inset-x-0 bottom-5 flex flex-col items-center gap-1 px-4 text-center text-xs text-muted-foreground">
          {transcript ? <p className="m-0 max-w-xl text-sm text-foreground/85">“{transcript}”</p> : null}
          <p className="m-0">Transcript is ready for the agent via onTranscript — hook it to your BlendVoice bridge.</p>
        </div>
      )}
    </main>
  )
}
