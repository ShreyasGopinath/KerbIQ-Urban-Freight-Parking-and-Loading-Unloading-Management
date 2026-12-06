"use client";
/** Demo Mode start screen. ?autostart=1 starts immediately (kiosk / tests). */
import { Play } from "lucide-react";
import { useEffect, useState } from "react";
import { TopBar } from "@/components/shell/TopBar";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { loadScript, type DemoScript } from "@/lib/demo/script";
import { useDemo } from "@/lib/demo/store";

export function DemoStart() {
  const start = useDemo((s) => s.start);
  const [script, setScript] = useState<DemoScript | null>(null);
  const [err, setErr] = useState<unknown>(null);
  useEffect(() => {
    loadScript().then(setScript, setErr);
  }, []);
  useEffect(() => {
    if (script && new URLSearchParams(window.location.search).get("autostart") === "1") start(script);
  }, [script, start]);
  return (
    <main id="main" tabIndex={-1} className="relative grid h-dvh place-items-center overflow-y-auto bg-ground bg-[radial-gradient(70%_60%_at_50%_30%,rgb(45_212_191_/_0.08),transparent)] p-6" data-testid="demo-start">
      <TopBar />
      <div className="glass-strong w-full max-w-xl rounded-[var(--radius-panel)] p-6">
        <h1 className="text-xl font-semibold tracking-tight text-ink">{script?.title ?? "Demo mode"}</h1>
        <p className="mt-2 text-ink-2">A guided tour, about a minute and a half: peak-hour chaos, the cost of doing nothing, a policy package, the side-by-side result, the optimiser&apos;s best policies and a preview of the Copilot.</p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-micro text-ink-2">
          <li>Esc exits at any time, Space pauses, the arrow keys change step.</li>
          <li>Every number shown is read from the simulation outputs.</li>
          <li>Works offline from the bundled demo data and study-area basemap.</li>
        </ul>
        {err ? <ErrorPanel compact title="Couldn't load the demo script" error={err} /> : null}
        <button type="button" disabled={!script} onClick={() => script && start(script)} className="mt-5 inline-flex h-11 w-full items-center justify-center gap-2 rounded-control bg-flow font-semibold text-[#04201c] hover:brightness-110 disabled:opacity-45" data-testid="demo-play">
          <Play className="size-4" /> Start the demo
        </button>
      </div>
    </main>
  );
}
