"use client";
/**
 * "Cost of inaction" counter: what keeping run A instead of adopting run B has
 * cost so far today, ticking with the shared replay clock. Values are written
 * straight to the DOM from the playhead (no React render per frame).
 */
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { useEffect, useMemo, useRef } from "react";
import { api } from "@/lib/api/client";
import { useEconomics } from "@/lib/api/hooks";
import { COST_FORMULA, costOfInaction, cumulative, inr } from "@/lib/compare/costOfInaction";
import { playhead } from "@/lib/store/playhead";
import { clock } from "@/lib/time";

export function CostOfInaction({ a, b, aLabel, bLabel }: { a: string; b: string; aLabel: string; bLabel: string }) {
  const econ = useEconomics();
  const ta = useQuery({ queryKey: ["timeseries", a], queryFn: () => api.timeseries(a), staleTime: Infinity });
  const tb = useQuery({ queryKey: ["timeseries", b], queryFn: () => api.timeseries(b), staleTime: Infinity });
  const total = useRef<HTMLSpanElement>(null);
  const parts = useRef<HTMLDListElement>(null);
  const at = useRef<HTMLSpanElement>(null);

  const ready = useMemo(() => {
    if (!ta.data || !tb.data || !econ.data) return null;
    const hasSeries = ta.data.bins.some((x) => x.co2_kg != null) && tb.data.bins.some((x) => x.co2_kg != null);
    return { ca: cumulative(ta.data.bins), cb: cumulative(tb.data.bins), start: ta.data.bins[0]?.bin_start_s ?? 0, binS: ta.data.bin_s, e: econ.data, hasSeries };
  }, [ta.data, tb.data, econ.data]);

  useEffect(() => {
    if (!ready) return;
    let last = "";
    const paint = () => {
      const t = playhead.getState().t;
      const c = costOfInaction(ready.ca, ready.cb, ready.e, t, ready.start, ready.binS);
      const s = inr(c.total);
      if (s === last) return;
      last = s;
      if (total.current) total.current.textContent = s;
      if (at.current) at.current.textContent = clock(t);
      const dd = parts.current?.querySelectorAll("dd");
      if (dd) [c.delay, c.fuel, c.fines].forEach((v, i) => (dd[i].textContent = inr(v)));
    };
    paint();
    return playhead.subscribe(paint);
  }, [ready]);

  const err = ta.error ?? tb.error ?? econ.error;
  return (
    <section aria-labelledby="coi-h" className="glass p-3" data-testid="cost-of-inaction">
      <div className="flex items-start justify-between gap-2">
        <h2 id="coi-h" className="font-semibold text-ink">Cost of inaction</h2>
        <span className="group relative">
          <button type="button" aria-describedby="coi-formula" className="grid size-6 place-items-center rounded-full text-ink-2 hover:text-ink" aria-label="How this is calculated">
            <Info className="size-4" />
          </button>
          <span id="coi-formula" role="tooltip" className="glass-strong pointer-events-none absolute top-7 right-0 z-30 hidden w-72 rounded-[10px] p-2.5 text-micro text-ink group-focus-within:block group-hover:block">
            {COST_FORMULA}
            {ready ? (
              <span className="num mt-1.5 block text-ink-2">
                Value of time ₹{ready.e.driver_vot_inr_per_hr}/h · fuel ₹{ready.e.fuel_price_inr_per_l}/L · {ready.e.co2_kg_per_litre_fuel} kg CO₂/L (params.yaml)
              </span>
            ) : null}
          </span>
        </span>
      </div>
      <p className="text-micro text-ink-2">
        Keeping <span className="text-ink">{aLabel}</span> instead of <span className="text-ink">{bLabel}</span>, up to <span ref={at} className="num text-ink">--:--</span>
      </p>
      {err ? (
        <p role="alert" className="mt-2 text-micro text-block-ink">{err instanceof Error ? err.message : String(err)}</p>
      ) : !ready ? (
        <div className="skeleton mt-2 h-9 w-40" role="status" aria-label="Loading" />
      ) : !ready.hasSeries ? (
        <p className="mt-2 text-micro text-ink-2">These runs predate the per-5-minute economics output. Run them again to see the counter.</p>
      ) : (
        <>
          <span ref={total} className="num mt-1 block text-[28px] leading-9 font-medium text-ink" data-testid="coi-total">₹0</span>
          <dl ref={parts} className="num mt-1 grid grid-cols-[1fr_auto] gap-x-3 text-micro">
            <dt className="text-ink-2">Delay (value of time)</dt>
            <dd className="text-right text-ink">₹0</dd>
            <dt className="text-ink-2">Extra fuel</dt>
            <dd className="text-right text-ink">₹0</dd>
            <dt className="text-ink-2">Fines forgone</dt>
            <dd className="text-right text-ink">₹0</dd>
          </dl>
          <p className="mt-1.5 text-[10.5px] text-ink-2">From each run&apos;s first seed (the replay). Negative: the status quo is cheaper so far.</p>
        </>
      )}
    </section>
  );
}
