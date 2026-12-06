"use client";
/**
 * Parallel coordinates over every objective and cost. Drag along an axis to
 * keep a range (brushes combine with the scatter selection); click a line to
 * select that trial. Pareto-optimal trials are coloured by dwell inequality.
 */
import { brushY, scaleLinear, select, type D3BrushEvent } from "d3";
import { useEffect, useMemo, useRef } from "react";
import type { ParetoTrial } from "@/lib/api/types";
import { DIMS, giniColor, type Filters } from "@/lib/pareto/model";

const W = 980;
const H = 260;
const M = { l: 52, r: 64, t: 34, b: 16 };

function AxisBrush({ x, y, dimKey, active, onRange }: { x: number; y: ReturnType<typeof scaleLinear<number, number>>; dimKey: string; active: boolean; onRange: (k: string, r: [number, number] | null) => void }) {
  const ref = useRef<SVGGElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const b = brushY<unknown>()
      .extent([[x - 11, M.t], [x + 11, H - M.b]])
      .on("end", (e: D3BrushEvent<unknown>) => {
        if (!e.sourceEvent) return;
        const s = e.selection as [number, number] | null;
        onRange(dimKey, s ? [y.invert(s[1]), y.invert(s[0])] : null);
      });
    const g = select(ref.current);
    g.call(b);
    g.select(".selection").attr("fill", "color-mix(in srgb, var(--color-flow) 15%, transparent)").attr("stroke", "var(--color-flow)");
    return () => {
      g.on(".brush", null);
    };
  }, [x, y, dimKey, onRange]);
  useEffect(() => {
    if (!active && ref.current) select(ref.current).selectAll(".selection").style("display", "none");
  }, [active]);
  return <g ref={ref} data-testid={`axis-brush-${dimKey}`} />;
}

export function ParallelCoords({
  all,
  shown,
  match,
  filters,
  onAxis,
  hovered,
  onHover,
  selected,
  onSelect,
}: {
  all: ParetoTrial[];
  shown: ParetoTrial[];
  match: (t: ParetoTrial) => boolean;
  filters: Filters;
  onAxis: (k: string, r: [number, number] | null) => void;
  hovered: number | null;
  onHover: (n: number | null) => void;
  selected: number | null;
  onSelect: (n: number) => void;
}) {
  const step = (W - M.l - M.r) / (DIMS.length - 1);
  const scales = useMemo(
    () =>
      DIMS.map((d) => {
        const v = all.map(d.get);
        const lo = Math.min(...v);
        const hi = Math.max(...v);
        const pad = (hi - lo) * 0.05 || 1;
        return scaleLinear().domain([lo - pad, hi + pad]).range([H - M.b, M.t]);
      }),
    [all],
  );
  const [gLo, gHi] = useMemo(() => {
    const g = all.map((t) => t.objectives.equity_gini_dwell);
    return [Math.min(...g), Math.max(...g)];
  }, [all]);
  const path = (t: ParetoTrial) => DIMS.map((d, i) => `${i ? "L" : "M"}${M.l + i * step},${scales[i](d.get(t))}`).join("");
  const ordered = [...shown].sort((a, b) => Number(a.pareto) - Number(b.pareto));

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none" role="img" aria-label="Parallel coordinates of trial objectives and costs" data-testid="parallel-coords">
      {ordered.map((t) => {
        const ok = match(t);
        const focus = t.trial === selected || t.trial === hovered;
        return (
          <path
            key={t.trial}
            d={path(t)}
            fill="none"
            stroke={focus ? "#e6f1f3" : t.pareto ? giniColor(t.objectives.equity_gini_dwell, gLo, gHi) : "#5b6f76"}
            strokeWidth={focus ? 2.2 : t.pareto ? 1.3 : 0.9}
            opacity={ok ? (t.pareto ? 0.9 : 0.35) : 0.06}
            style={{ cursor: "pointer" }}
            onPointerEnter={() => onHover(t.trial)}
            onPointerLeave={() => onHover(null)}
            onClick={() => onSelect(t.trial)}
          />
        );
      })}
      {DIMS.map((d, i) => {
        const x = M.l + i * step;
        const s = scales[i];
        const [a, b] = s.domain();
        return (
          <g key={d.key}>
            <line x1={x} x2={x} y1={M.t} y2={H - M.b} stroke="#a3bcc2" strokeWidth={1} />
            <text x={x} y={12} textAnchor="middle" fill="#e6f1f3" fontSize="11">{d.label}</text>
            <text x={x} y={25} textAnchor="middle" fill="#a3bcc2" fontSize="9.5">{d.unit}, {d.better} is better</text>
            <text x={x + 5} y={M.t + 4} fill="#a3bcc2" fontSize="9" className="num">{Number(b.toPrecision(3))}</text>
            <text x={x + 5} y={H - M.b} fill="#a3bcc2" fontSize="9" className="num">{Number(a.toPrecision(3))}</text>
            <AxisBrush x={x} y={s} dimKey={d.key} active={d.key in filters.axes} onRange={onAxis} />
          </g>
        );
      })}
    </svg>
  );
}
