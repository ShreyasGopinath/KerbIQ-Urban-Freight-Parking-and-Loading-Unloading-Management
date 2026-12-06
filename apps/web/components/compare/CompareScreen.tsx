"use client";
/**
 * Compare two runs: split-screen replay (shared camera, one clock), B − A
 * KPI deltas with CIs, the cost-of-inaction counter and, for the composite
 * demo scenario, the component waterfall. Run ids live in the URL (?a=&b=).
 */
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo } from "react";
import { MapCanvas } from "@/components/map/MapCanvas";
import { TopBar } from "@/components/shell/TopBar";
import { Clock } from "@/components/shell/Clock";
import { TimelineDock } from "@/components/timeline/TimelineDock";
import { useRuns } from "@/lib/api/hooks";
import { ReplayProvider } from "@/lib/replay/ReplayProvider";
import { CostOfInaction } from "./CostOfInaction";
import { DeltaCards } from "./DeltaCards";
import { RunPicker, runLabel } from "./RunPicker";
import { Waterfall } from "./Waterfall";

const DEFAULT_A = ["demo_batch_baseline", "demo_baseline"];
const DEFAULT_B = ["demo_batch_combined_example", "demo_combined_example"];

function Pane({ tag, label }: { tag: "A" | "B"; label: string }) {
  return (
    <div className="compare-pane relative h-full min-h-[34vh] overflow-hidden rounded-[var(--radius-panel)] border border-line" data-testid={`pane-${tag}`}>
      <MapCanvas syncGroup="compare" label={`Map for run ${tag}: ${label}`} />
      <div className="glass pointer-events-none absolute top-2 left-2 z-10 flex items-center gap-2 px-2.5 py-1 text-micro">
        <span className="num grid size-5 place-items-center rounded-full bg-flow/25 font-semibold text-ink">{tag}</span>
        <span className="text-ink">{label}</span>
      </div>
    </div>
  );
}

export function CompareScreen() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const runs = useRuns();
  const ids = useMemo(() => new Set((runs.data ?? []).filter((r) => r.status === "completed").map((r) => r.run_id)), [runs.data]);
  const pick = (cands: string[]) => cands.find((c) => ids.has(c)) ?? null;
  const a = params.get("a") ?? pick(DEFAULT_A);
  const b = params.get("b") ?? pick(DEFAULT_B);
  const recA = runs.data?.find((r) => r.run_id === a);
  const recB = runs.data?.find((r) => r.run_id === b);
  const set = (k: "a" | "b", v: string) => {
    const q = new URLSearchParams(params.toString());
    if (a && !q.get("a")) q.set("a", a);
    if (b && !q.get("b")) q.set("b", b);
    q.set(k, v);
    router.replace(`${pathname}?${q.toString()}`);
  };
  const la = recA ? runLabel(recA) : a ?? "…";
  const lb = recB ? runLabel(recB) : b ?? "…";

  return (
    <main id="main" tabIndex={-1} className="relative h-dvh overflow-y-auto bg-ground" data-testid="compare">
      <TopBar right={<Clock className="hidden shrink-0 items-baseline sm:flex" />}>
        {a && b ? (
          <Link href={`/report?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`} className="inline-flex h-8 items-center rounded-control border border-line-strong px-3 text-ui text-ink hover:bg-white/5" data-testid="open-report">
            Impact report
          </Link>
        ) : null}
      </TopBar>
      <div className="mx-auto flex max-w-[1680px] flex-col gap-3 px-gutter pt-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2)] pb-8">
        <div className="glass grid gap-2 p-2.5 md:grid-cols-2">
          <RunPicker label="A (status quo)" value={a} onChange={(v) => set("a", v)} testId="pick-a" />
          <RunPicker label="B (policy)" value={b} onChange={(v) => set("b", v)} testId="pick-b" />
        </div>
        {!a || !b ? (
          <p className="glass p-4 text-ink-2">{runs.isPending ? "Loading runs…" : "No completed runs to compare yet. Load the demo bundle or run a scenario in the Policy Lab."}</p>
        ) : (
          <ReplayProvider runId={a}>
            <div className="grid h-[54vh] min-h-[320px] gap-3 md:grid-cols-2">
              <Pane tag="A" label={la} />
              <ReplayProvider runId={b} controlsWindow={false}>
                <Pane tag="B" label={lb} />
              </ReplayProvider>
            </div>
            <TimelineDock />
            <div className="grid gap-3 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,0.8fr)_minmax(0,1.25fr)]">
              <div className="glass p-3"><DeltaCards a={a} b={b} /></div>
              <CostOfInaction a={a} b={b} aLabel={la} bLabel={lb} />
              <div className="glass p-3"><Waterfall scenario={recB?.scenario_name ?? null} /></div>
            </div>
          </ReplayProvider>
        )}
      </div>
    </main>
  );
}
