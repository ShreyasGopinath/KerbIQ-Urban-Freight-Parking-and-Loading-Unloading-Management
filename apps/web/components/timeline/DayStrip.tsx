"use client";
/**
 * "Delivery day" strip: trips started per 5-minute bin (bars) with two
 * heat-strips underneath (mean double-parked vehicles in red, legal-bay
 * utilisation in green, each scaled to its own day maximum), the playhead,
 * and scrubbing by pointer or keyboard. Playhead position is written to the DOM
 * per frame; React only renders when data changes.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import type { TimeseriesBin } from "@/lib/api/types";
import { playhead, seek } from "@/lib/store/playhead";
import { binIndex, clock } from "@/lib/time";

const H = 40; // bar area height (viewBox units)
const BAND = 5; // heat-strip height
const GAP = 2;
const Y_DP = H + GAP;
const Y_OCC = Y_DP + BAND + 1;
const TOTAL_H = Y_OCC + BAND;

export function DayStrip({ bins, binS }: { bins: TimeseriesBin[]; binS: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const head = useRef<HTMLDivElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const start = bins[0]?.bin_start_s ?? 0;
  const end = start + bins.length * binS;
  const maxArr = useMemo(() => Math.max(1, ...bins.map((b) => b.arrivals)), [bins]);
  const maxDp = useMemo(() => Math.max(...bins.map((b) => b.dp_count_mean), 0), [bins]);
  const maxOcc = useMemo(() => Math.max(...bins.map((b) => b.bay_util_mean), 0), [bins]);

  useEffect(() => {
    const paint = () => {
      const t = playhead.getState().t;
      const f = (t - start) / (end - start);
      if (head.current) head.current.style.left = `${Math.min(1, Math.max(0, f)) * 100}%`;
      wrap.current?.setAttribute("aria-valuenow", String(Math.round(t)));
      wrap.current?.setAttribute("aria-valuetext", clock(t));
    };
    paint();
    return playhead.subscribe(paint);
  }, [start, end]);

  const tAt = (clientX: number) => {
    const r = wrap.current!.getBoundingClientRect();
    return start + ((clientX - r.left) / r.width) * (end - start);
  };

  const onPointer = (e: React.PointerEvent) => {
    if (e.type === "pointerdown") wrap.current?.setPointerCapture(e.pointerId);
    const t = tAt(e.clientX);
    setHover(binIndex(t, start, binS, bins.length));
    if (e.buttons & 1) seek(t);
  };

  // Arrows/Space/+/- are global shortcuts (TimelineDock); the slider adds Home/End/PageUp/PageDown.
  const onKey = (e: React.KeyboardEvent) => {
    const t = playhead.getState().t;
    const step = { PageUp: 3600, PageDown: -3600 }[e.key];
    if (step) seek(t + step);
    else if (e.key === "Home") seek(start);
    else if (e.key === "End") seek(end);
    else return;
    e.preventDefault();
  };

  // Label spacing adapts to width: ~56 px per "HH:MM" label keeps them apart.
  const spanH = (end - start) / 3600;
  const step = [1, 2, 3, 4, 6].find((s) => (width / spanH) * s >= 56) ?? 6;
  const ticks = [];
  for (let h = Math.ceil(start / 3600 / step) * step; h * 3600 <= end; h += step) ticks.push(h);
  const hb = hover !== null ? bins[hover] : null;

  return (
    <div className="relative min-w-0 flex-1">
      <div
        ref={wrap}
        role="slider"
        tabIndex={0}
        aria-label="Simulated time. Bars show trips started per 5 minutes; the red strip shows double-parking and the green strip loading-bay use."
        aria-valuemin={start}
        aria-valuemax={end}
        // Current value at render; between renders it is updated imperatively from the playhead.
        aria-valuenow={Math.round(playhead.getState().t)}
        aria-valuetext={clock(playhead.getState().t)}
        data-testid="day-strip"
        onPointerDown={onPointer}
        onPointerMove={onPointer}
        onPointerLeave={() => setHover(null)}
        onKeyDown={onKey}
        className="relative h-[56px] cursor-ew-resize touch-none rounded-[6px] outline-none select-none focus-visible:ring-2 focus-visible:ring-flow"
      >
        <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${bins.length} ${TOTAL_H}`} preserveAspectRatio="none" aria-hidden>
          {bins.map((b, i) => {
            const h = (b.arrivals / maxArr) * (H - 2);
            return <rect key={i} x={i + 0.12} y={H - h} width={0.76} height={h} fill={i === hover ? "var(--color-flow)" : "var(--color-flow-dim)"} />;
          })}
          <rect x={0} y={Y_DP} width={bins.length} height={BAND} fill="rgb(244 96 92 / 0.08)" />
          <rect x={0} y={Y_OCC} width={bins.length} height={BAND} fill="rgb(110 231 160 / 0.06)" />
          {bins.map((b, i) => (
            <g key={`h${i}`}>
              {maxDp > 0 && b.dp_count_mean > 0 ? (
                <rect x={i} y={Y_DP} width={1} height={BAND} fill="var(--color-block)" opacity={0.3 + 0.7 * (b.dp_count_mean / maxDp)} />
              ) : null}
              {maxOcc > 0 && b.bay_util_mean > 0 ? (
                <rect x={i} y={Y_OCC} width={1} height={BAND} fill="var(--color-ok)" opacity={0.15 + 0.85 * (b.bay_util_mean / maxOcc)} />
              ) : null}
            </g>
          ))}
        </svg>
        <div ref={head} className="pointer-events-none absolute -top-1 -bottom-1 w-0" style={{ left: 0 }}>
          <div className="absolute inset-y-0 -left-px w-0.5 rounded-full bg-ink shadow-[0_0_10px_rgb(45_212_191_/_0.9)]" />
          <div className="absolute -top-1 -left-[5px] size-2.5 rounded-full border-2 border-ink bg-ground" />
        </div>
      </div>
      <div className="relative mt-1 h-3.5" aria-hidden>
        {ticks.map((h) => (
          <span
            key={h}
            className="num absolute -translate-x-1/2 text-[10px] text-ink-2 first:translate-x-0 last:-translate-x-full"
            style={{ left: `${((h * 3600 - start) / (end - start)) * 100}%` }}
          >
            {String(h).padStart(2, "0")}:00
          </span>
        ))}
      </div>
      {hb ? (
        <div
          role="tooltip"
          className="glass-strong pointer-events-none absolute bottom-full mb-2 -translate-x-1/2 rounded-[10px] px-2.5 py-2 text-micro whitespace-nowrap"
          style={{ left: `${((hover! + 0.5) / bins.length) * 100}%` }}
        >
          <div className="num mb-1 font-medium text-ink">
            {clock(hb.bin_start_s)}–{clock(hb.bin_start_s + binS)}
          </div>
          <div className="flex justify-between gap-4 text-ink-2">
            Trips started <span className="num text-ink">{hb.arrivals}</span>
          </div>
          <div className="flex justify-between gap-4 text-ink-2">
            Double-parked (avg) <span className="num text-ink">{hb.dp_count_mean.toFixed(2)}</span>
          </div>
          <div className="flex justify-between gap-4 text-ink-2">
            Loading-bay use <span className="num text-ink">{(hb.bay_util_mean * 100).toFixed(2)}%</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}
