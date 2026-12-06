"use client";
/**
 * KPI readouts. "Now" values come from the run's 5-minute timeseries bin and
 * the bay-occupancy intervals at the playhead; "whole day" values come from
 * kpis.json. Nothing is computed beyond unit conversion.
 */
import { useReplay } from "@/lib/replay/ReplayProvider";
import { clock } from "@/lib/time";
import { SkeletonRows } from "@/components/states/Skeleton";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { CountUp } from "./CountUp";
import { KpiCards } from "./KpiCards";
import { cn } from "@/lib/utils";

const f0 = (n: number) => Math.round(n).toLocaleString("en-IN");
const f1 = (n: number) => n.toFixed(1);
const pct = (n: number) => `${(n * 100).toFixed(0)}`;

type Tone = "ink" | "flow" | "stress" | "block" | "ok";
const TONE_TEXT: Record<Tone, string> = {
  ink: "text-ink",
  flow: "text-flow",
  stress: "text-stress",
  block: "text-ink",
  ok: "text-ok",
};
/** Semantic marker: carries the map colour so meaning never relies on text colour alone. */
const TONE_MARK: Partial<Record<Tone, string>> = { stress: "bg-stress", block: "bg-block", ok: "bg-ok" };

function Readout({
  label,
  value,
  format,
  unit,
  tone = "ink",
  hint,
  compact,
}: {
  label: string;
  value: number | null;
  format: (n: number) => string;
  unit?: string;
  tone?: Tone;
  hint?: string;
  compact?: boolean;
}) {
  const mark = TONE_MARK[tone];
  return (
    <div
      className={cn(compact ? "flex flex-col gap-0.5 py-1.5" : "flex items-baseline justify-between gap-3 py-1.5")}
      title={hint}
    >
      <dt className={cn("text-ink-2", compact && "text-micro")}>{label}</dt>
      <dd className="flex items-baseline gap-1 whitespace-nowrap">
        {mark ? <span aria-hidden className={cn("mr-1 inline-block size-2 self-center rounded-full", mark)} /> : null}
        {value === null ? (
          <span className="num text-ink-2" aria-label="no value">—</span>
        ) : (
          <CountUp value={value} format={format} className={`num text-[15px] font-medium ${TONE_TEXT[tone]}`} />
        )}
        {unit ? <span className="text-micro text-ink-2">{unit}</span> : null}
      </dd>
    </div>
  );
}

export function KpiContent({ compact = false }: { compact?: boolean }) {
  const { run, runId, runLoading, runError, outputsLoading, outputsError, retryRun, timeseries } = useReplay();
  if (runId === null) {
    return <p className="px-4 pb-4 text-ink-2">Load a run to see its results.</p>;
  }
  if (runError || outputsError) {
    return <ErrorPanel compact title="Couldn't load this run" error={runError ?? outputsError} onRetry={retryRun} />;
  }
  if (runLoading || outputsLoading || !run?.kpis) {
    return <SkeletonRows rows={6} label={runLoading ? "Simulating" : "Loading results"} />;
  }
  const k = run.kpis;
  const lastBin = timeseries?.bins.at(-1);
  const dayEnd = lastBin ? lastBin.bin_start_s + (timeseries?.bin_s ?? 0) : null;
  return (
    <div data-testid="kpis">
      <KpiCards compact={compact} />
      <section aria-labelledby="kpi-day" className="border-t border-line px-4 pt-3 pb-4">
        <h3 id="kpi-day" className="mb-1 text-micro text-ink-2">
          Whole day, seed {run.seeds.join(", ")}
        </h3>
        <dl className={cn(compact && "grid grid-cols-2 gap-x-4")}>
          <Readout
            compact={compact}
            label="Deliveries completed"
            value={k.n_vehicles_served}
            format={f0}
            unit={`of ${f0(k.n_vehicles_in_window ?? k.n_vehicles_scheduled)}`}
            hint={
              k.n_vehicles_in_window != null
                ? `Vehicles that parked and left before ${dayEnd !== null ? clock(dayEnd) : "the end of the day"}, out of those dispatched in the simulated day. The rest were still en route or parked at close.`
                : "Older run: denominator is all scheduled deliveries, including any outside the simulated window."
            }
          />
          <Readout compact={compact} label="Parked legally" value={k.compliance_rate} format={pct} unit="%" tone="ok" />
          <Readout compact={compact} label="Double-parking" value={k.dp_minutes_total} format={f0} unit="veh-min" tone={k.dp_minutes_total > 0 ? "block" : "ink"} />
          <Readout compact={compact} label="Mean delay" value={k.mean_delay_s} format={f0} unit="s / veh" tone="stress" />
          <Readout compact={compact} label="Vehicle-hours lost" value={k.veh_hours_lost} format={f1} unit="h" />
          <Readout compact={compact} label="CO₂" value={k.co2_kg} format={f1} unit="kg" />
          <Readout compact={compact} label="Fines issued" value={k.fines_inr} format={f0} unit="₹" />
        </dl>
      </section>
    </div>
  );
}
