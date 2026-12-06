"use client";
/**
 * B − A for headline KPIs. With multi-seed runs the API returns a paired (or
 * Welch) 95% CI; a difference whose CI spans zero is labelled "no clear
 * difference" instead of better/worse.
 */
import { useCompare } from "@/lib/api/hooks";
import type { CompareKpi } from "@/lib/api/types";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { cn } from "@/lib/utils";

interface Spec {
  key: string;
  label: string;
  unit: string;
  better: "lower" | "higher" | "neutral";
  fmt: (n: number) => string;
}

const SPECS: Spec[] = [
  { key: "dp_minutes_total", label: "Double-parking", unit: "veh-min", better: "lower", fmt: (n) => n.toFixed(1) },
  { key: "compliance_rate", label: "Parked legally", unit: "pp", better: "higher", fmt: (n) => (n * 100).toFixed(1) },
  { key: "mean_delay_s", label: "Mean delay", unit: "s / veh", better: "lower", fmt: (n) => n.toFixed(2) },
  { key: "veh_hours_lost", label: "Vehicle-hours lost", unit: "h", better: "lower", fmt: (n) => n.toFixed(2) },
  { key: "co2_kg", label: "CO₂", unit: "kg", better: "lower", fmt: (n) => n.toFixed(1) },
  { key: "fines_inr", label: "Fines issued", unit: "₹", better: "neutral", fmt: (n) => Math.round(n).toLocaleString("en-IN") },
  { key: "n_vehicles_served", label: "Deliveries completed", unit: "", better: "higher", fmt: (n) => n.toFixed(1) },
];

function verdict(s: Spec, k: CompareKpi): { text: string; mark: string } {
  const sig = k.ci95 != null ? Math.abs(k.diff) > k.ci95 : null;
  if (k.diff === 0) return { text: "no change", mark: "bg-ink-3" };
  if (sig === false) return { text: "no clear difference", mark: "bg-ink-3" };
  if (s.better === "neutral") return { text: k.diff > 0 ? "higher" : "lower", mark: "bg-ink-2" };
  const good = s.better === "lower" ? k.diff < 0 : k.diff > 0;
  return { text: `${good ? "better" : "worse"}${sig === null ? " (single seed)" : ""}`, mark: good ? "bg-ok" : "bg-stress" };
}

const sign = (n: number, f: (n: number) => string) => (n > 0 ? "+" : n < 0 ? "−" : "") + f(Math.abs(n));

export function DeltaCards({ a, b }: { a: string | null; b: string | null }) {
  const cmp = useCompare(a, b);
  if (!a || !b) return <p className="text-ink-2">Choose two runs.</p>;
  if (a === b) return <p className="text-ink-2">Choose two different runs.</p>;
  if (cmp.isError) return <ErrorPanel compact title="Couldn't compare these runs" error={cmp.error} onRetry={() => void cmp.refetch()} />;
  if (!cmp.data) return <div className="grid grid-cols-2 gap-2">{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton h-[74px]" aria-hidden />)}</div>;
  const anyKpi = Object.values(cmp.data.kpis)[0];
  const method = anyKpi?.method === "paired" ? `paired over ${anyKpi.n} common seeds` : anyKpi?.method === "welch" ? "Welch t, unpaired seeds" : "single seed: no interval";
  return (
    <section aria-labelledby="delta-h" data-testid="delta-cards">
      <h2 id="delta-h" className="font-semibold text-ink">Difference, B − A</h2>
      <p className="mb-2 text-micro text-ink-2">Means with 95% confidence interval, {method}.</p>
      <ul className="grid grid-cols-2 gap-2 xl:grid-cols-2">
        {SPECS.filter((s) => cmp.data.kpis[s.key]).map((s) => {
          const k = cmp.data.kpis[s.key];
          const v = verdict(s, k);
          const scale = s.key === "compliance_rate" ? (n: number) => s.fmt(n) : s.fmt;
          return (
            <li key={s.key} className="rounded-[10px] border border-line bg-white/[0.025] px-2.5 py-2" data-testid={`delta-${s.key}`}>
              <div className="text-micro text-ink-2">{s.label}</div>
              <div className="flex items-baseline gap-1">
                <span className="num text-[17px] font-medium text-ink">{sign(k.diff, scale)}</span>
                {k.ci95 != null ? <span className="num text-micro text-ink-2">± {scale(k.ci95)}</span> : null}
                <span className="text-micro text-ink-2">{s.unit}</span>
              </div>
              <div className="mt-0.5 flex items-center gap-1.5 text-[10.5px] text-ink-2">
                <span aria-hidden className={cn("inline-block size-1.5 rounded-full", v.mark)} />
                {v.text}
                {k.p_value != null ? <span className="num ml-auto">p {k.p_value < 0.001 ? "< 0.001" : `= ${k.p_value.toFixed(3)}`}</span> : null}
              </div>
              <div className="num mt-0.5 text-[10.5px] text-ink-2">
                A {scale(k.a_mean)} → B {scale(k.b_mean)}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
