"use client";
import { Loader2, PlayCircle } from "lucide-react";
import { useDemo } from "@/lib/api/hooks";
import { useUi } from "@/lib/store/ui";
import { Glass } from "@/components/panels/Glass";
import { ErrorPanel } from "./ErrorPanel";

/** Shown over the map when no run is loaded. The one action: load the demo bundle. */
export function EmptyState() {
  const demo = useDemo();
  const loadRun = useUi((s) => s.loadRun);
  const scenario = useUi((s) => s.scenario);

  const load = () => {
    const d = demo.data;
    if (!d?.available || !d.default_run_id) return;
    const r = d.runs?.find((x) => x.run_id === d.default_run_id);
    loadRun(d.default_run_id, r?.scenario_name ?? "baseline");
  };

  return (
    <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center p-6">
      <Glass from="bottom" className="glass-strong w-full max-w-sm" data-testid="empty-state">
        {demo.isError ? (
          <ErrorPanel title="Couldn't check for the demo bundle" error={demo.error} onRetry={() => void demo.refetch()} />
        ) : (
          <div className="p-5">
            <h2 className="text-base font-semibold tracking-tight text-ink">
              {scenario ? `No completed run for “${scenario}” yet` : "Replay a simulated delivery day"}
            </h2>
            <p className="mt-1.5 text-ink-2">
              {scenario
                ? "Press Run in the top bar to simulate it, or load the precomputed demo runs."
                : "The demo bundle holds six kerb policies, each simulated for one 06:00–18:00 day on Commercial Street."}
            </p>
            {demo.data && !demo.data.available ? (
              <p className="mt-3 rounded-control border border-stress/40 bg-stress/10 p-2.5 text-micro text-ink">
                No demo bundle on the API server. Run <code className="num">make demo</code> in the repository, then try
                again.
              </p>
            ) : null}
            <button
              type="button"
              onClick={load}
              disabled={!demo.data?.available}
              className="mt-4 inline-flex h-10 w-full items-center justify-center gap-2 rounded-control bg-flow font-semibold text-[#04201c] transition-[filter] hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {demo.isPending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <PlayCircle className="size-4" aria-hidden />}
              Load demo bundle
            </button>
          </div>
        )}
      </Glass>
    </div>
  );
}
