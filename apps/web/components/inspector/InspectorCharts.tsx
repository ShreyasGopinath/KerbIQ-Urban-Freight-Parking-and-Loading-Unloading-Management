"use client";
/** Charts for the Kerb Inspector: occupancy timeline, class-mix donut, hour × day heatmap. */
import { useEffect, useRef, useState } from "react";
import type { BayProfileResponse } from "@/lib/api/types";
import { CLASS_GROUPS, classGroup } from "@/lib/replay/decode";
import { CLASS_COLOR, CLASS_LABEL } from "@/lib/map/visual";
import { GINI_RAMP } from "@/lib/pareto/model";
import { playhead } from "@/lib/store/playhead";
import { clock } from "@/lib/time";

const rgb = (c: readonly number[]) => `rgb(${c[0]},${c[1]},${c[2]})`;

/** Stops on the replayed day as segments along 06:00–22:00, with the playhead. */
export function OccupancyTimeline({ p }: { p: BayProfileResponse }) {
  const start = p.hours[0] * 3600;
  const end = (p.hours[p.hours.length - 1] + 1) * 3600;
  const head = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const paint = () => {
      const f = (playhead.getState().t - start) / (end - start);
      if (head.current) head.current.style.left = `${Math.min(1, Math.max(0, f)) * 100}%`;
    };
    paint();
    return playhead.subscribe(paint);
  }, [start, end]);
  const pct = (t: number) => ((t - start) / (end - start)) * 100;
  const h = hover !== null ? p.timeline[hover] : null;
  return (
    <figure>
      <figcaption className="mb-1 text-micro text-ink-2">Occupancy on the replayed day (seed {p.seeds[0]})</figcaption>
      <div className="relative h-7 rounded-[6px] bg-white/[0.05]" role="img" aria-label={`${p.timeline.length} stops on the replayed day`}>
        {p.timeline.map((s, i) => (
          <button
            key={i}
            type="button"
            aria-label={`${CLASS_LABEL[classGroup(s.vehicle_class)]} ${clock(s.t_start)} to ${clock(s.t_end)}`}
            onFocus={() => setHover(i)}
            onBlur={() => setHover(null)}
            onPointerEnter={() => setHover(i)}
            onPointerLeave={() => setHover(null)}
            className="absolute inset-y-1 min-w-[3px] rounded-[2px] focus-visible:outline-2"
            style={{ left: `${pct(s.t_start)}%`, width: `${Math.max(0.4, pct(s.t_end) - pct(s.t_start))}%`, background: rgb(CLASS_COLOR[classGroup(s.vehicle_class)]) }}
          />
        ))}
        <div ref={head} className="pointer-events-none absolute -inset-y-1 w-0.5 bg-ink" aria-hidden />
      </div>
      <div className="num mt-0.5 flex justify-between text-[10px] text-ink-2" aria-hidden>
        {p.hours.filter((x) => x % 4 === 2).map((x) => <span key={x}>{String(x).padStart(2, "0")}:00</span>)}
      </div>
      <p className="mt-0.5 min-h-4 text-[10.5px] text-ink-2" aria-live="polite">
        {h ? <>{CLASS_LABEL[classGroup(h.vehicle_class)]}, <span className="num text-ink">{clock(h.t_start)}–{clock(h.t_end)}</span>{h.price_per_hour ? <>, ₹{h.price_per_hour.toFixed(0)}/h</> : null}</> : p.timeline.length === 0 ? "No legal stops in this bay on the replayed day." : "Hover or focus a stop for details."}
      </p>
    </figure>
  );
}

/** Donut of occupied minutes by vehicle class (mean per day). */
export function ClassDonut({ p }: { p: BayProfileResponse }) {
  const parts = CLASS_GROUPS.map((g) => ({
    g,
    v: Object.entries(p.class_minutes).filter(([c]) => classGroup(c) === g).reduce((a, [, m]) => a + m, 0),
  })).filter((x) => x.v > 0);
  const total = parts.reduce((a, x) => a + x.v, 0);
  const R = 34;
  const C = 2 * Math.PI * R;
  // Start offset of each segment along the ring (cumulative share before it).
  const offsets = parts.map((_, i) => parts.slice(0, i).reduce((a, x) => a + (x.v / total) * C, 0));
  return (
    <figure className="flex items-center gap-3">
      <svg viewBox="0 0 90 90" className="size-[84px] shrink-0" role="img" aria-label={total ? `Class mix: ${parts.map((x) => `${CLASS_LABEL[x.g]} ${((x.v / total) * 100).toFixed(0)}%`).join(", ")}` : "No legal stops"}>
        <circle cx="45" cy="45" r={R} fill="none" stroke="rgb(148 226 236 / 0.08)" strokeWidth="12" />
        {parts.map((x, i) => {
          const len = (x.v / total) * C;
          return (
            <circle key={x.g} cx="45" cy="45" r={R} fill="none" stroke={rgb(CLASS_COLOR[x.g])} strokeWidth="12" strokeDasharray={`${Math.max(0, len - 2)} ${C}`} strokeDashoffset={-offsets[i]} transform="rotate(-90 45 45)">
              <title>{`${CLASS_LABEL[x.g]}: ${x.v.toFixed(1)} min/day`}</title>
            </circle>
          );
        })}
        <text x="45" y="43" textAnchor="middle" fill="#e6f1f3" fontSize="13" className="num">{total.toFixed(0)}</text>
        <text x="45" y="56" textAnchor="middle" fill="#a3bcc2" fontSize="8">min / day</text>
      </svg>
      <figcaption className="min-w-0 flex-1">
        <div className="mb-1 text-micro text-ink-2">Occupied time by vehicle class, mean per day</div>
        <ul className="space-y-0.5">
          {parts.length === 0 ? <li className="text-micro text-ink-2">Never used in these simulated days.</li> : null}
          {parts.map((x) => (
            <li key={x.g} className="flex items-center gap-2 text-micro text-ink-2">
              <span aria-hidden className="size-2 shrink-0 rounded-full" style={{ background: rgb(CLASS_COLOR[x.g]) }} />
              <span className="flex-1 truncate">{CLASS_LABEL[x.g]}</span>
              <span className="num text-ink">{x.v.toFixed(1)}</span>
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}

/** Seeds (simulated days) × hours, occupied minutes per cell. */
export function HourDayHeatmap({ p }: { p: BayProfileResponse }) {
  const max = Math.max(1e-9, ...p.heatmap.flat());
  const [cell, setCell] = useState<[number, number] | null>(null);
  const color = (v: number) => (v <= 0 ? "rgb(148 226 236 / 0.05)" : GINI_RAMP[Math.min(GINI_RAMP.length - 1, Math.floor((v / max) * GINI_RAMP.length))]);
  const sel = cell ? p.heatmap[cell[0]][cell[1]] : null;
  return (
    <figure>
      <figcaption className="mb-1 text-micro text-ink-2">
        Occupied minutes by hour, each row one simulated day (seed); max <span className="num">{max.toFixed(0)}</span> min
      </figcaption>
      <div className="grid gap-px" style={{ gridTemplateColumns: `1.75rem repeat(${p.hours.length}, minmax(0, 1fr))` }} role="grid" aria-label="Hour by day occupancy heatmap">
        {p.heatmap.map((row, r) => (
          <div key={r} role="row" className="contents">
            <span role="rowheader" className="num pr-1 text-right text-[9px] leading-3 text-ink-2">{p.seeds[r]}</span>
            {row.map((v, c) => (
              <span
                key={c}
                role="gridcell"
                aria-label={`Seed ${p.seeds[r]}, ${String(p.hours[c]).padStart(2, "0")}:00, ${v.toFixed(1)} minutes`}
                onPointerEnter={() => setCell([r, c])}
                onPointerLeave={() => setCell(null)}
                className="h-3 rounded-[1px]"
                style={{ background: color(v) }}
              />
            ))}
          </div>
        ))}
        <span />
        {p.hours.map((h) => (
          <span key={h} className="num text-center text-[8.5px] text-ink-2" aria-hidden>{h % 4 === 2 ? h : ""}</span>
        ))}
      </div>
      <p className="mt-0.5 min-h-4 text-[10.5px] text-ink-2" aria-live="polite">
        {cell && sel !== null ? <>Seed {p.seeds[cell[0]]}, <span className="num text-ink">{String(p.hours[cell[1]]).padStart(2, "0")}:00</span>: <span className="num text-ink">{sel.toFixed(1)}</span> min occupied</> : "Hover a cell for its value."}
      </p>
    </figure>
  );
}
