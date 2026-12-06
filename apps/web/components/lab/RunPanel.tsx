"use client";
/** Run the builder draft over 1, 5 or 20 seeds and follow its progress. */
import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Play } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api/client";
import { useRunProgress } from "@/lib/api/useRunProgress";
import { useLab } from "@/lib/store/lab";
import { useUi } from "@/lib/store/ui";
import { cn } from "@/lib/utils";
import { ProgressRing } from "./ProgressRing";

const SEED_OPTIONS = [1, 5, 20] as const;

export function RunPanel({ valid }: { valid: boolean }) {
  const draft = useLab((s) => s.draft);
  const markClean = useLab((s) => s.markClean);
  const loadRun = useUi((s) => s.loadRun);
  const router = useRouter();
  const qc = useQueryClient();
  const [seeds, setSeeds] = useState<(typeof SEED_OPTIONS)[number]>(5);
  const [runId, setRunId] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const progress = useRunProgress(runId, seeds);
  const busy = starting || (progress !== null && progress.status !== "completed" && progress.status !== "failed");

  const run = async () => {
    if (!draft) return;
    setStartError(null);
    setStarting(true);
    try {
      const r = await api.createRunFromScenario(draft, Array.from({ length: seeds }, (_, i) => i + 1));
      setRunId(r.run_id);
      markClean();
      void qc.invalidateQueries({ queryKey: ["runs"] });
    } catch (e) {
      setStartError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  return (
    <section aria-labelledby="run-h" className="glass p-4" data-testid="run-panel">
      <h2 id="run-h" className="font-semibold text-ink">Run</h2>
      <div className="mt-3 flex items-center gap-2" role="radiogroup" aria-label="Seeds">
        {SEED_OPTIONS.map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={seeds === n}
            onClick={() => setSeeds(n)}
            className={cn("h-8 rounded-control px-3 text-ui", seeds === n ? "bg-flow/20 text-ink shadow-[inset_0_0_0_1px_rgb(45_212_191_/_0.45)]" : "text-ink-2 hover:text-ink")}
          >
            {n} seed{n === 1 ? "" : "s"}
          </button>
        ))}
      </div>
      <p className="mt-1.5 text-micro text-ink-2">More seeds give confidence intervals in Compare (about 1 s per seed).</p>
      <button
        type="button"
        onClick={run}
        disabled={!valid || busy || !draft}
        data-testid="lab-run"
        title={!valid ? "Fix the highlighted fields first" : undefined}
        className="mt-3 inline-flex h-10 w-full items-center justify-center gap-2 rounded-control bg-flow font-semibold text-[#04201c] hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
      >
        {busy ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />}
        {busy ? "Simulating" : "Run scenario"}
      </button>
      {!valid && draft ? <p className="mt-1.5 text-micro text-ink-2">The builder has errors; fix them to run.</p> : null}
      {startError ? <p role="alert" className="mt-2 text-micro text-block-ink">{startError}</p> : null}
      {progress ? (
        <div className="mt-3 flex items-center gap-3" aria-live="polite">
          <ProgressRing done={progress.done} total={progress.total} status={progress.status} />
          <div className="min-w-0 text-micro">
            <p className="text-ink">{progress.status === "completed" ? "Done" : progress.status === "failed" ? "Failed" : "Simulating seeds…"}</p>
            {progress.error ? <p className="text-block-ink">{progress.error}</p> : <p className="num text-ink-2">{runId}</p>}
          </div>
        </div>
      ) : null}
      {progress?.status === "completed" && runId ? (
        <div className="mt-3 flex gap-2">
          <button type="button" onClick={() => { loadRun(runId, draft?.name ?? "custom"); router.push("/"); }} className="h-8 flex-1 rounded-control border border-line-strong text-ink hover:bg-white/5" data-testid="lab-replay">
            Replay
          </button>
          <button type="button" onClick={() => router.push(`/compare?a=demo_batch_baseline&b=${encodeURIComponent(runId)}`)} className="h-8 flex-1 rounded-control border border-line-strong text-ink hover:bg-white/5">
            Compare with baseline
          </button>
        </div>
      ) : null}
    </section>
  );
}
