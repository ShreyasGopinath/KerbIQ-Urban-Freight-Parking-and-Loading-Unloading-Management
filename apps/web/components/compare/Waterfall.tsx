"use client";
/**
 * Waterfall of each policy component's contribution to a KPI, by exact
 * Shapley values over all component subsets (precomputed ablation, 20 seeds
 * each). Baseline → contributions → full package; one axis; bars coloured by
 * whether the change is an improvement, always with a text label too.
 */
import { useMemo, useState } from "react";
import { useAblation } from "@/lib/api/hooks";
import { cn } from "@/lib/utils";

const KPI: Record<string, { label: string; unit: string; better: "lower" | "higher"; scale: number; digits: number }> = {
  dp_minutes_total: { label: "Double-parking", unit: "veh-min", better: "lower", scale: 1, digits: 1 },
  compliance_rate: { label: "Parked legally", unit: "%", better: "higher", scale: 100, digits: 1 },
  mean_delay_s: { label: "Mean delay", unit: "s", better: "lower", scale: 1, digits: 2 },
  co2_kg: { label: "CO₂", unit: "kg", better: "lower", scale: 1, digits: 1 },
  veh_hours_lost: { label: "Vehicle-hours lost", unit: "h", better: "lower", scale: 1, digits: 2 },
};
const NAME: Record<string, string> = { static_zones: "Static zones", dynamic_pricing: "Dynamic pricing", offpeak: "Off-peak", enforcement: "Enforcement", flex_zones: "Flex zones", reservation: "Reservation", micro_hub: "Micro-hub" };

const W = 520;
const H = 190;
const PAD = { l: 44, r: 8, t: 10, b: 34 };

export function Waterfall({ scenario }: { scenario: string | null }) {
  const ab = useAblation();
  const [kpi, setKpi] = useState("dp_minutes_total");
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const spec = KPI[kpi];

  const bars = useMemo(() => {
    if (!ab.data) return [];
    const d = ab.data;
    const s = spec.scale;
    const out: { name: string; from: number; to: number; kind: "total" | "step" }[] = [{ name: "Baseline", from: 0, to: d.baseline[kpi] * s, kind: "total" }];
    let run = d.baseline[kpi] * s;
    for (const c of d.components) {
      const v = (d.shapley[kpi]?.[c] ?? 0) * s;
      out.push({ name: NAME[c] ?? c, from: run, to: run + v, kind: "step" });
      run += v;
    }
    out.push({ name: "Full package", from: 0, to: d.full[kpi] * s, kind: "total" });
    return out;
  }, [ab.data, kpi, spec.scale]);

  if (ab.isError) return <p className="text-micro text-ink-2">No ablation in the demo bundle. Run <code className="num">make demo-full</code> to compute it.</p>;
  if (!ab.data) return <div className="skeleton h-48" role="status" aria-label="Loading contributions" />;
  if (scenario !== ab.data.scenario)
    return (
      <p className="text-micro text-ink-2" data-testid="waterfall-na">
        Component contributions are precomputed for the composite <span className="text-ink">{ab.data.scenario.replaceAll("_", " ")}</span> scenario. Choose it as run B to see them.
      </p>
    );

  const vals = bars.flatMap((b) => [b.from, b.to]);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(...vals) * 1.08 || 1;
  const y = (v: number) => PAD.t + (H - PAD.t - PAD.b) * (1 - (v - lo) / (hi - lo));
  const bw = (W - PAD.l - PAD.r) / bars.length;
  const ticks = [lo, lo + (hi - lo) / 2, hi].map((t) => Number(t.toPrecision(2)));
  const fmt = (n: number) => n.toFixed(spec.digits);
  const good = (d: number) => (spec.better === "lower" ? d < 0 : d > 0);

  return (
    <section aria-labelledby="wf-h" data-testid="waterfall">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="wf-h" className="font-semibold text-ink">
          What each component contributes: {spec.label} ({spec.unit})
        </h2>
        <div className="flex items-center gap-2">
          <select aria-label="KPI" value={kpi} onChange={(e) => setKpi(e.target.value)} className="h-7 rounded-control border border-line bg-white/[0.04] px-1.5 text-micro text-ink" data-testid="waterfall-kpi">
            {Object.entries(KPI).map(([k, v]) => (
              <option key={k} value={k} className="bg-ground-2">{v.label}</option>
            ))}
          </select>
          <button type="button" onClick={() => setTable(!table)} className="h-7 rounded-control border border-line px-2 text-micro text-ink-2 hover:text-ink">
            {table ? "Chart" : "Table"}
          </button>
        </div>
      </div>
      <p className="text-micro text-ink-2">Exact Shapley values over all {ab.data.subsets.length} component combinations, {ab.data.seeds.length} seeds each. Contributions sum to the full package minus baseline.</p>
      {table ? (
        <table className="num mt-2 w-full text-micro">
          <thead><tr className="text-ink-2"><th className="text-left font-normal">Step</th><th className="text-right font-normal">Change</th><th className="text-right font-normal">Running total</th></tr></thead>
          <tbody>
            {bars.map((b) => (
              <tr key={b.name} className="text-ink"><td>{b.name}</td><td className="text-right">{b.kind === "step" ? (b.to - b.from >= 0 ? "+" : "") + fmt(b.to - b.from) : ""}</td><td className="text-right">{fmt(b.to)}</td></tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="relative mt-1">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Waterfall of ${spec.label}: baseline ${fmt(bars[0].to)}, full package ${fmt(bars[bars.length - 1].to)} ${spec.unit}`}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="rgb(148 226 236 / 0.12)" />
                <text x={PAD.l - 6} y={y(t)} dy="0.32em" textAnchor="end" className="num" fill="#a3bcc2" fontSize="10">{t}</text>
              </g>
            ))}
            {bars.map((b, i) => {
              const top = y(Math.max(b.from, b.to));
              const h = Math.max(1.5, Math.abs(y(b.from) - y(b.to)));
              const d = b.to - b.from;
              const fill = b.kind === "total" ? "#5b6f76" : Math.abs(d) < 1e-9 ? "#5b6f76" : good(d) ? "var(--color-ok)" : "var(--color-stress)";
              return (
                <g key={b.name} onPointerEnter={() => setHover(i)} onPointerLeave={() => setHover(null)}>
                  <rect x={PAD.l + i * bw} y={PAD.t} width={bw} height={H - PAD.t - PAD.b} fill="transparent" />
                  <rect x={PAD.l + i * bw + bw * 0.18} y={top} width={bw * 0.64} height={h} rx={3} fill={fill} opacity={hover === null || hover === i ? 1 : 0.55} />
                  {i < bars.length - 1 ? <line x1={PAD.l + i * bw + bw * 0.82} x2={PAD.l + (i + 1) * bw + bw * 0.18} y1={y(b.to)} y2={y(b.to)} stroke="#a3bcc2" strokeDasharray="2 2" /> : null}
                  <text x={PAD.l + i * bw + bw / 2} y={H - PAD.b + 14} textAnchor="middle" fill="#a3bcc2" fontSize="10">{b.name}</text>
                  <text x={PAD.l + i * bw + bw / 2} y={top - 4} textAnchor="middle" className="num" fill="#e6f1f3" fontSize="10">
                    {b.kind === "total" ? fmt(b.to) : (d >= 0 ? "+" : "") + fmt(d)}
                  </text>
                </g>
              );
            })}
          </svg>
          {hover !== null ? (
            <div role="tooltip" className="glass-strong pointer-events-none absolute top-1 right-1 rounded-[8px] px-2 py-1 text-micro">
              <span className="text-ink">{bars[hover].name}</span>{" "}
              <span className="num text-ink-2">
                {bars[hover].kind === "total" ? `${fmt(bars[hover].to)} ${spec.unit}` : `${bars[hover].to - bars[hover].from >= 0 ? "+" : ""}${fmt(bars[hover].to - bars[hover].from)} ${spec.unit} (${good(bars[hover].to - bars[hover].from) ? "improvement" : Math.abs(bars[hover].to - bars[hover].from) < 1e-9 ? "no effect" : "worse"})`}
              </span>
            </div>
          ) : null}
          <ul className="mt-1 flex gap-3 text-[10.5px] text-ink-2" aria-label="Legend">
            <li className="flex items-center gap-1"><span className={cn("inline-block size-2 rounded-[2px] bg-ok")} /> improvement</li>
            <li className="flex items-center gap-1"><span className="inline-block size-2 rounded-[2px] bg-stress" /> worse</li>
            <li className="flex items-center gap-1"><span className="inline-block size-2 rounded-[2px] bg-kerb-none" /> totals / no effect</li>
          </ul>
        </div>
      )}
    </section>
  );
}
