"use client";
/**
 * "Now" KPI cards. Each reads the run's 5-minute timeseries at the playhead,
 * springs to the new value (framer-motion motion values, so no React render
 * per animation frame) and shows the whole day as a sparkline with a marker
 * at the current time. Hovering the sparkline shows the value at that bin.
 */
import { motion, useReducedMotion, useSpring, useTransform } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";
import type { TimeseriesBin } from "@/lib/api/types";
import { useBin } from "@/lib/replay/live";
import { useReplay } from "@/lib/replay/ReplayProvider";
import { playhead } from "@/lib/store/playhead";
import { clock } from "@/lib/time";
import { cn } from "@/lib/utils";

interface Metric {
  key: string;
  label: string;
  unit: string;
  get: (b: TimeseriesBin) => number;
  format: (n: number) => string;
  /** Stroke colour of the sparkline (semantic palette); text stays in ink. */
  stroke: string;
  /** Only shown when a bin has no observations (e.g. no departures). */
  emptyWhenZero?: boolean;
}

const METRICS: Metric[] = [
  { key: "dp", label: "Double-parked", unit: "veh, 5-min mean", get: (b) => b.dp_count_mean, format: (n) => n.toFixed(1), stroke: "var(--color-block)" },
  { key: "occ", label: "Loading-bay use", unit: "% of capacity", get: (b) => b.bay_util_mean * 100, format: (n) => n.toFixed(2), stroke: "var(--color-ok)" },
  { key: "trips", label: "Trips started", unit: "per 5 min", get: (b) => b.arrivals, format: (n) => Math.round(n).toString(), stroke: "#a3bcc2" },
  {
    key: "speed",
    label: "Corridor speed",
    unit: "km/h",
    get: (b) => b.corridor_speed_kmh,
    format: (n) => n.toFixed(1),
    stroke: "var(--color-flow)",
    emptyWhenZero: true,
  },
];

function SpringValue({ value, format }: { value: number; format: (n: number) => string }) {
  const reduced = useReducedMotion();
  const spring = useSpring(value, reduced ? { duration: 0 } : { stiffness: 140, damping: 22, mass: 0.6 });
  useEffect(() => {
    if (reduced) spring.jump(value);
    else spring.set(value);
  }, [value, spring, reduced]);
  const text = useTransform(spring, (v) => format(v));
  return <motion.span className="num text-readout font-medium text-ink">{text}</motion.span>;
}

const W = 100;
const SH = 26;

function Sparkline({ values, start, binS, metric }: { values: number[]; start: number; binS: number; metric: Metric }) {
  const marker = useRef<SVGLineElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const max = useMemo(() => Math.max(...values, 1e-9), [values]);
  // (min is 0: the y-axis starts at zero so heights compare honestly)
  const n = values.length;
  // Bins without observations (e.g. no departures for speed) are gaps, not zeros.
  const gap = metric.emptyWhenZero ?? false;
  const d = useMemo(() => {
    let out = "";
    let pen = false;
    values.forEach((v, i) => {
      if (gap && v === 0) {
        pen = false;
        return;
      }
      out += `${pen ? "L" : "M"}${((i + 0.5) / n) * W},${SH - 2 - (v / max) * (SH - 4)}`;
      pen = true;
    });
    return out;
  }, [values, max, n, gap]);
  useEffect(() => {
    const end = start + n * binS;
    const paint = () => {
      const x = ((playhead.getState().t - start) / (end - start)) * W;
      marker.current?.setAttribute("x1", String(x));
      marker.current?.setAttribute("x2", String(x));
    };
    paint();
    return playhead.subscribe(paint);
  }, [start, binS, n]);
  const hv = hover !== null ? values[hover] : null;
  return (
    <div className="relative mt-1.5">
      <svg
        viewBox={`0 0 ${W} ${SH}`}
        preserveAspectRatio="none"
        className="block h-[26px] w-full overflow-visible"
        role="img"
        aria-label={`${metric.label} across the day, ${metric.unit}; maximum ${metric.format(max)}`}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          setHover(Math.min(n - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * n))));
        }}
        onPointerLeave={() => setHover(null)}
      >
        <path d={d} fill="none" stroke={metric.stroke} strokeWidth={1.25} vectorEffect="non-scaling-stroke" strokeLinejoin="round" opacity={0.85} />
        <line ref={marker} y1={0} y2={SH} stroke="#e6f1f3" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        {hover !== null ? (
          <line x1={((hover + 0.5) / n) * W} x2={((hover + 0.5) / n) * W} y1={0} y2={SH} stroke="#a3bcc2" strokeDasharray="2 2" strokeWidth={1} vectorEffect="non-scaling-stroke" />
        ) : null}
      </svg>
      {hover !== null && hv !== null ? (
        <div role="tooltip" className="glass-strong pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 -translate-x-1/2 rounded-[8px] px-2 py-1 text-micro whitespace-nowrap">
          <span className="num text-ink-2">{clock(start + hover * binS)}</span>{" "}
          <span className="num text-ink">{metric.emptyWhenZero && hv === 0 ? "—" : metric.format(hv)}</span>{" "}
          <span className="text-ink-2">{metric.unit}</span>
        </div>
      ) : null}
    </div>
  );
}

export function KpiCards({ compact = false }: { compact?: boolean }) {
  const { timeseries } = useReplay();
  const bins = useMemo(() => timeseries?.bins ?? [], [timeseries]);
  const binS = timeseries?.bin_s ?? 300;
  const start = bins[0]?.bin_start_s ?? 0;
  const bin = useBin(start, binS, bins.length);
  const series = useMemo(() => METRICS.map((m) => bins.map(m.get)), [bins]);
  const b = bins[bin];
  if (!b) return null;
  return (
    <section aria-labelledby="kpi-now" className="px-4 pb-3" data-testid="kpi-cards">
      <h3 id="kpi-now" className="mb-1.5 text-micro text-ink-2">
        Now, <span className="num">{clock(b.bin_start_s)}–{clock(b.bin_start_s + binS)}</span>
      </h3>
      <div className={cn("grid gap-2", compact ? "grid-cols-2" : "grid-cols-2")}>
        {METRICS.map((m, i) => {
          const v = m.get(b);
          const empty = m.emptyWhenZero && v === 0;
          return (
            <div key={m.key} className="rounded-[10px] border border-line bg-white/[0.025] px-2.5 pt-2 pb-1.5" data-testid={`kpi-card-${m.key}`}>
              <div className="text-micro text-ink-2">{m.label}</div>
              <div className="leading-none">
                {empty ? <span className="num text-readout font-medium text-ink-2" aria-label="no departures in this bin">—</span> : <SpringValue value={v} format={m.format} />}
              </div>
              <div className="mt-0.5 text-[10px] leading-tight text-ink-2">{m.unit}</div>
              <Sparkline values={series[i]} start={start} binS={binS} metric={m} />
            </div>
          );
        })}
      </div>
    </section>
  );
}
