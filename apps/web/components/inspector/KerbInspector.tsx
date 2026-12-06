"use client";
/**
 * Kerb Inspector drawer: one bay across the simulated days of the loaded run
 * (its 20-seed demo batch when there is one). Esc or the close button closes
 * it; focus moves to its heading when it opens.
 */
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { SkeletonRows } from "@/components/states/Skeleton";
import { api } from "@/lib/api/client";
import { useRuns } from "@/lib/api/hooks";
import type { BayProfileResponse, ScenarioDoc } from "@/lib/api/types";
import { panelSpring } from "@/lib/motion";
import { useReplay } from "@/lib/replay/ReplayProvider";
import { useLab } from "@/lib/store/lab";
import { useUi } from "@/lib/store/ui";
import { ClassDonut, HourDayHeatmap, OccupancyTimeline } from "./InspectorCharts";

/** Prefer the 20-seed demo batch of the replayed scenario for across-day statistics. */
export function useProfileRun(): string | null {
  const { runId, run } = useReplay();
  const runs = useRuns();
  if (!runId) return null;
  if (runId.startsWith("demo_") && !runId.startsWith("demo_batch_") && run) {
    const batch = `demo_batch_${run.scenario_name}`;
    if (runs.data?.some((r) => r.run_id === batch && r.status === "completed")) return batch;
  }
  return runId;
}

function Stat({ label, value, unit }: { label: string; value: string; unit: string }) {
  return (
    <div className="rounded-[10px] border border-line bg-white/[0.025] px-2.5 py-2">
      <div className="text-micro text-ink-2">{label}</div>
      <div className="flex items-baseline gap-1"><span className="num text-[17px] font-medium text-ink">{value}</span><span className="text-micro text-ink-2">{unit}</span></div>
    </div>
  );
}

function Convert({ p, runId }: { p: BayProfileResponse; runId: string }) {
  const router = useRouter();
  const loadDraft = useLab((s) => s.load);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const go = async (o: { legal_flag?: 0 | 1; price_per_hour?: number }, what: string) => {
    setBusy(true);
    setErr(null);
    try {
      const det = await api.run(runId);
      const card = det.scenario_card as Record<string, unknown> | null;
      const base = (card?.scenario as ScenarioDoc | undefined) ?? (await api.scenario(det.scenario_name));
      const others = (base.bay_overrides ?? []).filter((x) => x.bay_id !== p.bay_id);
      loadDraft(
        { ...base, name: `${base.name}_bay_change`.slice(0, 64).replace(/[^A-Za-z0-9_-]/g, "_"), description: `${base.description ?? ""} + ${what} (bay ${p.bay_id})`.trim(), bay_overrides: [...others, { bay_id: p.bay_id, ...o }] },
        `${what}: bay ${p.bay_id}`,
      );
      router.push("/lab");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };
  return (
    <section aria-labelledby="conv-h" className="rounded-[12px] border border-line-strong p-3">
      <h3 id="conv-h" className="font-medium text-ink">What if I convert this bay?</h3>
      <p className="mt-0.5 text-micro text-ink-2">Creates a Policy Lab draft: this run&apos;s scenario plus a change to this bay only. Run it there and compare.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {p.legal ? (
          <>
            <button type="button" disabled={busy} onClick={() => void go({ legal_flag: 0 }, "No stopping")} className="h-8 rounded-control border border-line-strong px-3 text-ui text-ink hover:bg-white/5" data-testid="convert-no-stopping">Make it no-stopping</button>
            <button type="button" disabled={busy} onClick={() => void go({ price_per_hour: 20 }, "Priced ₹20/h")} className="h-8 rounded-control border border-line-strong px-3 text-ui text-ink hover:bg-white/5">Charge ₹20/h</button>
          </>
        ) : (
          <button type="button" disabled={busy} onClick={() => void go({ legal_flag: 1 }, "Loading bay")} className="h-8 rounded-control bg-flow px-3 text-ui font-semibold text-[#04201c] hover:brightness-110" data-testid="convert-loading">Make it a loading bay</button>
        )}
      </div>
      {err ? <p role="alert" className="mt-1.5 text-micro text-block-ink">{err}</p> : null}
    </section>
  );
}

export function KerbInspector() {
  const bay = useUi((s) => s.inspectBay);
  const inspect = useUi((s) => s.inspect);
  const runId = useProfileRun();
  const heading = useRef<HTMLHeadingElement>(null);
  const q = useQuery({ queryKey: ["bay-profile", runId, bay], queryFn: () => api.bayProfile(runId!, bay!), enabled: !!runId && !!bay, staleTime: Infinity });

  // Focus moves into the drawer on open and back to whatever opened it on close.
  useEffect(() => {
    if (!bay) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    heading.current?.focus();
    return () => {
      if (opener && document.contains(opener)) opener.focus();
    };
  }, [bay]);

  useEffect(() => {
    if (!bay) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && inspect(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [bay, inspect]);

  if (!bay) return null;
  const p = q.data;
  return (
    <motion.aside
      role="dialog"
      aria-modal="false"
      aria-labelledby="inspector-h"
      data-testid="kerb-inspector"
      initial={{ opacity: 0, x: 24 }}
      animate={{ opacity: 1, x: 0 }}
      transition={panelSpring}
      style={{ background: "rgb(9 26 34)" }}
      className="glass-strong pointer-events-auto absolute right-gutter bottom-gutter left-gutter z-40 max-h-[72vh] overflow-y-auto rounded-[var(--radius-panel)] md:top-[calc(var(--spacing-gutter)*2+var(--spacing-topbar))] md:bottom-auto md:left-auto md:max-h-[calc(100%-var(--spacing-topbar)-var(--spacing-dock)-var(--spacing-gutter)*4)] md:w-[26rem]"
    >
      <header className="sticky top-0 z-10 flex items-start justify-between gap-2 border-b border-line bg-[rgb(9_26_34_/_0.95)] px-4 py-3">
        <div className="min-w-0">
          <h2 id="inspector-h" ref={heading} tabIndex={-1} className="font-semibold text-ink outline-none">
            {p ? (p.legal ? "Loading bay" : "No-stopping kerb") : "Kerb bay"}
          </h2>
          <p className="num truncate text-micro text-ink-2" title={bay}>{bay}</p>
        </div>
        <button type="button" onClick={() => inspect(null)} aria-label="Close Kerb Inspector (Esc)" className="grid size-8 shrink-0 place-items-center rounded-control text-ink-2 hover:text-ink" data-testid="inspector-close">
          <X className="size-4" />
        </button>
      </header>
      <div className="space-y-4 p-4">
        {!runId ? (
          <p className="text-ink-2">Load a run to inspect how this bay was used.</p>
        ) : q.isError ? (
          <ErrorPanel compact title="Couldn't load this bay" error={q.error} onRetry={() => void q.refetch()} />
        ) : !p ? (
          <SkeletonRows rows={5} label="Loading bay profile" />
        ) : (
          <>
            <p className="text-micro text-ink-2">
              {p.length_m.toFixed(1)} m, holds up to {p.capacity} vehicle{p.capacity === 1 ? "" : "s"} at once. Statistics over <span className="text-ink">{p.seeds.length} simulated day{p.seeds.length === 1 ? "" : "s"}</span> ({runId}).
            </p>
            <div className="grid grid-cols-2 gap-2">
              <Stat label="Stops per day" value={Object.values(p.class_stops).reduce((a, b) => a + b, 0).toFixed(1)} unit="" />
              <Stat label="Kerb revenue" value={`₹${p.revenue_inr.toFixed(0)}`} unit="/ day" />
              <Stat label="Double-parked on this street" value={p.illegal_minutes.double.toFixed(1)} unit="min / day" />
              <Stat label="Footpath parking on this street" value={p.illegal_minutes.footpath.toFixed(1)} unit="min / day" />
            </div>
            <OccupancyTimeline p={p} />
            <ClassDonut p={p} />
            {p.seeds.length > 1 ? <HourDayHeatmap p={p} /> : <p className="text-micro text-ink-2">The day-by-hour heatmap needs a multi-seed run.</p>}
            <Convert p={p} runId={runId} />
            <p className="text-[10.5px] text-ink-2">Illegal minutes count vehicles whose destination is on this bay&apos;s street link; the model does not tie illegal stops to a bay.</p>
          </>
        )}
      </div>
    </motion.aside>
  );
}
