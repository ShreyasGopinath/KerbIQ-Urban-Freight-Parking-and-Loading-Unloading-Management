"use client";
/**
 * Pareto Explorer: optimiser trials appear in the order they ran, then can be
 * brushed in the scatter and along parallel axes. Selecting a trial offers
 * "Replay this policy" (2 clicks from the chart) and "Open in Policy Lab".
 */
import { useReducedMotion } from "framer-motion";
import { RotateCcw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { TopBar } from "@/components/shell/TopBar";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { usePareto } from "@/lib/api/hooks";
import { GINI_RAMP, isFiltered, NO_FILTERS, passes, type Filters } from "@/lib/pareto/model";
import { ParallelCoords } from "./ParallelCoords";
import { ParetoScatter } from "./ParetoScatter";
import { TrialPanel } from "./TrialPanel";

const ARRIVAL_MS = 55;

export function ParetoScreen() {
  const q = usePareto();
  const reduced = useReducedMotion();
  const trials = useMemo(() => q.data?.trials ?? [], [q.data]);
  const [revealed, setRevealed] = useState(0);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [hovered, setHovered] = useState<number | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const [round, setRound] = useState(0);

  // Trial arrival in study order.
  useEffect(() => {
    if (!trials.length) return;
    if (reduced) {
      const id = requestAnimationFrame(() => setRevealed(trials.length));
      return () => cancelAnimationFrame(id);
    }
    let i = 0;
    const id = setInterval(() => {
      i += 1;
      setRevealed(i);
      if (i >= trials.length) clearInterval(id);
    }, ARRIVAL_MS);
    return () => clearInterval(id);
  }, [trials, reduced, round]);

  const shown = trials.slice(0, revealed);
  const match = useCallback((t: (typeof trials)[number]) => passes(t, filters), [filters]);
  const nMatch = trials.filter(match).length;
  const nPareto = trials.filter((t) => t.pareto).length;
  const onRect = useCallback((rect: Filters["rect"]) => setFilters((f) => ({ ...f, rect })), []);
  const onAxis = useCallback(
    (k: string, r: [number, number] | null) =>
      setFilters((f) => {
        const axes = { ...f.axes };
        if (r) axes[k] = r;
        else delete axes[k];
        return { ...f, axes };
      }),
    [],
  );
  const sel = trials.find((t) => t.trial === selected) ?? null;
  const hasRevenue = trials.some((t) => t.revenue_inr != null);

  return (
    <main id="main" tabIndex={-1} className="relative h-dvh overflow-y-auto bg-ground" data-testid="pareto">
      <TopBar />
      <div className="mx-auto max-w-[1680px] px-gutter pt-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2.5)] pb-10">
        <header className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-ink">Pareto Explorer</h1>
            <p className="text-micro text-ink-2">
              {q.data ? (
                <>
                  NSGA-II study <span className="num text-ink">{q.data.study_name}</span>: {q.data.n_trials} trials × {q.data.n_seeds} seeds, budget cap ₹{q.data.budget_cap_inr.toLocaleString("en-IN")}; {nPareto} Pareto-optimal.
                </>
              ) : (
                "Loading the optimiser study…"
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-micro">
            <span className="num text-ink-2" aria-live="polite" data-testid="arrival-counter">
              Trial {Math.min(revealed, trials.length)} of {trials.length}
            </span>
            <button type="button" onClick={() => { setRevealed(0); setRound((r) => r + 1); }} className="inline-flex h-8 items-center gap-1 rounded-control border border-line px-2.5 text-ink-2 hover:text-ink">
              <RotateCcw className="size-3.5" /> Replay trial order
            </button>
            <span className="num text-ink-2" data-testid="match-count">{nMatch} of {trials.length} match</span>
            <button type="button" disabled={!isFiltered(filters)} onClick={() => setFilters(NO_FILTERS)} className="h-8 rounded-control border border-line px-2.5 text-ink hover:bg-white/5 disabled:opacity-40" data-testid="clear-filters">
              Clear filters
            </button>
            <button type="button" onClick={() => setTable(!table)} className="h-8 rounded-control border border-line px-2.5 text-ink-2 hover:text-ink">
              {table ? "Charts" : "Table"}
            </button>
          </div>
        </header>
        {q.isError ? (
          <div className="glass"><ErrorPanel title="Couldn't load the optimiser study" error={q.error} onRetry={() => void q.refetch()} /></div>
        ) : !q.data ? (
          <div className="skeleton h-[60vh]" role="status" aria-label="Loading" />
        ) : table ? (
          <div className="glass overflow-x-auto p-3">
            <table className="num w-full text-micro" data-testid="pareto-table">
              <thead><tr className="text-left text-ink-2"><th className="font-normal">Trial</th><th className="font-normal">Pareto</th><th className="text-right font-normal">Delay s</th><th className="text-right font-normal">CO₂e kg</th><th className="text-right font-normal">DP veh-min</th><th className="text-right font-normal">Net benefit ₹</th><th className="text-right font-normal">Gini</th><th className="text-right font-normal">Revenue ₹</th><th /></tr></thead>
              <tbody>
                {trials.filter(match).map((t) => (
                  <tr key={t.trial} className="border-t border-line text-ink">
                    <td>{t.trial}</td><td>{t.pareto ? "yes" : ""}</td>
                    <td className="text-right">{t.objectives.mean_delay_s.toFixed(2)}</td><td className="text-right">{t.objectives.co2_kg.toFixed(1)}</td>
                    <td className="text-right">{t.objectives.dp_minutes_total.toFixed(1)}</td><td className="text-right">{Math.round(t.objectives.net_city_benefit_inr).toLocaleString("en-IN")}</td>
                    <td className="text-right">{t.objectives.equity_gini_dwell.toFixed(3)}</td><td className="text-right">{t.revenue_inr == null ? "" : Math.round(t.revenue_inr).toLocaleString("en-IN")}</td>
                    <td><button type="button" className="text-flow underline" onClick={() => { setSelected(t.trial); setTable(false); }}>Select</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_20rem]">
            <div className="space-y-3">
              <section className="glass p-3" aria-labelledby="scatter-h">
                <h2 id="scatter-h" className="sr-only">Delay against CO₂e</h2>
                <ParetoScatter all={trials} shown={shown} match={match} filters={filters} onRect={onRect} hovered={hovered} onHover={setHovered} selected={selected} onSelect={setSelected} />
                <div className="mt-1 flex flex-wrap items-center gap-x-5 gap-y-1 text-micro text-ink-2" aria-label="Legend">
                  <span className="flex items-center gap-1.5">
                    Dwell inequality (Gini), low → high
                    {GINI_RAMP.map((c) => <span key={c} className="inline-block h-2.5 w-4" style={{ background: c }} />)}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="inline-block size-2 rounded-full bg-ink-2" />
                    <span className="inline-block size-3.5 rounded-full bg-ink-2" />
                    {hasRevenue ? "Area ∝ kerb revenue" : "Revenue not recorded for this study (equal sizes)"}
                  </span>
                  <span className="flex items-center gap-1.5"><span className="inline-block size-2.5 rounded-full bg-[#519ced]" /> Pareto-optimal <span className="ml-2 inline-block size-2.5 rounded-full border border-[#519ced]" /> dominated</span>
                </div>
              </section>
              <section className="glass p-3" aria-labelledby="pc-h">
                <h2 id="pc-h" className="mb-1 text-micro font-medium text-ink">All objectives and costs (drag along an axis to filter)</h2>
                <ParallelCoords all={trials} shown={shown} match={match} filters={filters} onAxis={onAxis} hovered={hovered} onHover={setHovered} selected={selected} onSelect={setSelected} />
              </section>
            </div>
            <aside className="glass self-start lg:sticky lg:top-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2)]" aria-label="Selected policy">
              <TrialPanel trial={sel} />
            </aside>
          </div>
        )}
      </div>
    </main>
  );
}
