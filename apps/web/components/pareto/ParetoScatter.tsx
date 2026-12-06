"use client";
/**
 * Delay vs CO₂e scatter of optimiser trials. Size: kerb revenue (area ∝ ₹);
 * colour: dwell inequality (Gini, sequential); filled = Pareto-optimal,
 * outline = dominated. Drag on empty space to brush; click a point to select.
 */
import { brush as d3brush, scaleLinear, select, type D3BrushEvent } from "d3";
import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useMemo, useRef } from "react";
import type { ParetoTrial } from "@/lib/api/types";
import { giniColor, revenueRadius, type Filters } from "@/lib/pareto/model";

// Wide viewBox so 11-12 px labels stay ~13 px when the chart fills its column.
const W = 1000;
const H = 520;
const M = { l: 60, r: 16, t: 14, b: 46 };

export function ParetoScatter({
  all,
  shown,
  match,
  filters,
  onRect,
  hovered,
  onHover,
  selected,
  onSelect,
}: {
  all: ParetoTrial[];
  shown: ParetoTrial[];
  match: (t: ParetoTrial) => boolean;
  filters: Filters;
  onRect: (r: Filters["rect"]) => void;
  hovered: number | null;
  onHover: (n: number | null) => void;
  selected: number | null;
  onSelect: (n: number) => void;
}) {
  const reduced = useReducedMotion();
  const brushRef = useRef<SVGGElement>(null);
  const { x, y, gLo, gHi, maxRev } = useMemo(() => {
    const xs = all.map((t) => t.objectives.mean_delay_s);
    const ys = all.map((t) => t.objectives.co2_kg);
    const pad = (lo: number, hi: number) => [lo - (hi - lo) * 0.06, hi + (hi - lo) * 0.06] as [number, number];
    const gs = all.map((t) => t.objectives.equity_gini_dwell);
    return {
      x: scaleLinear().domain(pad(Math.min(...xs), Math.max(...xs))).nice().range([M.l, W - M.r]),
      y: scaleLinear().domain(pad(Math.min(...ys), Math.max(...ys))).nice().range([H - M.b, M.t]),
      gLo: Math.min(...gs),
      gHi: Math.max(...gs),
      maxRev: Math.max(0, ...all.map((t) => t.revenue_inr ?? 0)),
    };
  }, [all]);

  // d3 brush (2D). Converts pixel selection to data units on end.
  useEffect(() => {
    if (!brushRef.current) return;
    const b = d3brush<unknown>()
      .extent([[M.l, M.t], [W - M.r, H - M.b]])
      .on("end", (e: D3BrushEvent<unknown>) => {
        if (!e.sourceEvent) return; // programmatic clear
        const s = e.selection as [[number, number], [number, number]] | null;
        if (!s) return onRect(null);
        onRect({ x: [x.invert(s[0][0]), x.invert(s[1][0])], y: [y.invert(s[1][1]), y.invert(s[0][1])] });
      });
    const g = select(brushRef.current);
    g.call(b);
    g.select(".selection").attr("fill", "color-mix(in srgb, var(--color-flow) 8%, transparent)").attr("stroke", "var(--color-flow)");
    return () => {
      g.on(".brush", null);
    };
  }, [x, y, onRect]);

  // Clearing filters elsewhere clears the drawn brush.
  useEffect(() => {
    if (!filters.rect && brushRef.current) select(brushRef.current).selectAll(".selection").attr("width", 0).attr("height", 0).style("display", "none");
  }, [filters.rect]);

  const ht = all.find((t) => t.trial === hovered);
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none" role="img" aria-label="Scatter of optimiser trials: mean delay against CO2e" data-testid="pareto-scatter">
        {x.ticks(6).map((v) => (
          <g key={`x${v}`}>
            <line x1={x(v)} x2={x(v)} y1={M.t} y2={H - M.b} stroke="rgb(148 226 236 / 0.08)" />
            <text x={x(v)} y={H - M.b + 16} textAnchor="middle" fill="#a3bcc2" fontSize="11" className="num">{v}</text>
          </g>
        ))}
        {y.ticks(5).map((v) => (
          <g key={`y${v}`}>
            <line x1={M.l} x2={W - M.r} y1={y(v)} y2={y(v)} stroke="rgb(148 226 236 / 0.08)" />
            <text x={M.l - 8} y={y(v)} dy="0.32em" textAnchor="end" fill="#a3bcc2" fontSize="11" className="num">{v}</text>
          </g>
        ))}
        <text x={(M.l + W - M.r) / 2} y={H - 6} textAnchor="middle" fill="#e6f1f3" fontSize="12">Mean delay per vehicle (s), lower is better</text>
        <text transform={`translate(14 ${(M.t + H - M.b) / 2}) rotate(-90)`} textAnchor="middle" fill="#e6f1f3" fontSize="12">CO₂e per day (kg), lower is better</text>
        <g ref={brushRef} />
        {shown.map((t) => {
          const ok = match(t);
          const sel = t.trial === selected;
          const r = revenueRadius(t.revenue_inr, maxRev);
          const c = giniColor(t.objectives.equity_gini_dwell, gLo, gHi);
          return (
            <motion.circle
              key={t.trial}
              initial={reduced ? false : { opacity: 0, r: 0 }}
              animate={{ opacity: ok ? (t.pareto ? 1 : 0.55) : 0.12, r }}
              transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
              cx={x(t.objectives.mean_delay_s)}
              cy={y(t.objectives.co2_kg)}
              fill={t.pareto ? c : "transparent"}
              stroke={sel ? "#e6f1f3" : t.pareto ? "#06121a" : c}
              strokeWidth={sel ? 2.5 : t.pareto ? 1 : 1.5}
              style={{ cursor: "pointer" }}
              tabIndex={0}
              role="button"
              aria-label={`Trial ${t.trial}${t.pareto ? ", Pareto-optimal" : ""}: delay ${t.objectives.mean_delay_s.toFixed(2)} s, CO2 ${t.objectives.co2_kg.toFixed(1)} kg`}
              data-testid={`point-${t.trial}`}
              onPointerEnter={() => onHover(t.trial)}
              onPointerLeave={() => onHover(null)}
              onClick={() => onSelect(t.trial)}
              onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(t.trial)}
            />
          );
        })}
      </svg>
      {ht ? (
        <div role="tooltip" className="glass-strong pointer-events-none absolute top-2 right-2 rounded-[10px] px-2.5 py-2 text-micro">
          <div className="mb-1 font-medium text-ink">Trial {ht.trial}{ht.pareto ? " (Pareto-optimal)" : " (dominated)"}</div>
          <div className="num grid grid-cols-[auto_auto] gap-x-3 text-ink-2">
            <span>Delay</span><span className="text-right text-ink">{ht.objectives.mean_delay_s.toFixed(2)} s</span>
            <span>CO₂e</span><span className="text-right text-ink">{ht.objectives.co2_kg.toFixed(1)} kg</span>
            <span>Revenue</span><span className="text-right text-ink">{ht.revenue_inr == null ? "not recorded" : `₹${Math.round(ht.revenue_inr).toLocaleString("en-IN")}`}</span>
            <span>Gini</span><span className="text-right text-ink">{ht.objectives.equity_gini_dwell.toFixed(3)}</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}
