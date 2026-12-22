"use client";

import * as React from "react";
import { DictationDune } from "@/components/ui/dictation-dune";

/** Plays a sample dictation by itself; press the mic to talk to it yourself. */
export default function DictationDuneDemo() {
  return (
    <main className="relative flex h-screen min-h-[340px] w-full items-center justify-center overflow-hidden" style={{ backgroundColor: "#0f0f0f" }}>
      <DictationDune demo look="glyphs" style={{ width: "100%", height: "100%" }} />
    </main>
  );
}
