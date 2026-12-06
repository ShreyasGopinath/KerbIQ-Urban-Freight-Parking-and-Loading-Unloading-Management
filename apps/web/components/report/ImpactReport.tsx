"use client";
/**
 * Impact Report: city-level effects of B vs A with 95% confidence intervals,
 * programme costs, the scenario cards (seeds, hashes) and the project's own
 * assumptions and limitations. "Download PDF" uses the browser print flow;
 * the print stylesheet (globals.css) renders it as a clean A4 document.
 */
import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { TopBar } from "@/components/shell/TopBar";
import { ErrorPanel } from "@/components/states/ErrorPanel";
import { api } from "@/lib/api/client";
import type { ImpactMetric, ImpactResponse } from "@/lib/api/types";
import { Markdown, section } from "./Markdown";

const HEADLINE: { key: string; label: string; unit: string; fmt: (n: number) => string; note: string }[] = [
  { key: "net_benefit", label: "Net city benefit", unit: "₹ / day", fmt: (n) => Math.round(n).toLocaleString("en-IN"), note: "Kerb revenue + fines − programme cost − value of delay" },
  { key: "vhl", label: "Vehicle-hours saved", unit: "h / day", fmt: (n) => n.toFixed(2), note: "Delivery-vehicle delay avoided" },
  { key: "co2", label: "CO₂e avoided", unit: "kg / day", fmt: (n) => n.toFixed(1), note: "Travel + idling emissions; negative means more" },
  { key: "gini", label: "Equity change", unit: "Gini points", fmt: (n) => (n * 100).toFixed(2), note: "Fall in dwell-time inequality; positive is fairer" },
  { key: "dp", label: "Double-parking avoided", unit: "veh-min / day", fmt: (n) => n.toFixed(1), note: "Vehicle-minutes stopped in the live lane" },
  { key: "compliance", label: "Legal parking gained", unit: "pp", fmt: (n) => (n * 100).toFixed(1), note: "Share of deliveries parked in a loading bay" },
];

function verdict(m: ImpactMetric): string {
  if (m.ci95 == null) return m.effect > 0 ? "improves (single seed, no interval)" : m.effect < 0 ? "worsens (single seed, no interval)" : "no change";
  if (Math.abs(m.effect) <= m.ci95) return "no clear difference";
  return m.effect > 0 ? "improves" : "worsens";
}

function Headline({ d }: { d: ImpactResponse }) {
  return (
    <section aria-labelledby="h-results" className="report-block">
      <h2 id="h-results" className="text-base font-semibold">Results: B compared with A</h2>
      <p className="text-micro text-ink-2 print:text-black">
        Effects signed so that positive is better. Means with 95% confidence intervals, {d.method === "paired" ? `paired over ${d.n_seeds} common seeds (simulated days)` : d.method === "welch" ? "Welch t (unpaired seeds)" : "single seed: no interval"}.
      </p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {HEADLINE.map((h) => {
          const m = d.metrics[h.key];
          if (!m) return null;
          return (
            <div key={h.key} className="report-card rounded-[12px] border border-line bg-white/[0.025] p-3" data-testid={`impact-${h.key}`}>
              <div className="text-micro text-ink-2">{h.label}</div>
              <div className="mt-0.5 flex flex-wrap items-baseline gap-1">
                <span className="num text-[22px] font-medium text-ink">{m.effect > 0 ? "+" : m.effect < 0 ? "−" : ""}{h.fmt(Math.abs(m.effect))}</span>
                {m.ci95 != null ? <span className="num text-micro text-ink-2">± {h.fmt(m.ci95)}</span> : null}
                <span className="text-micro text-ink-2">{h.unit}</span>
              </div>
              <div className="text-[11px] text-ink-2">
                {verdict(m)}
                {m.p_value != null ? <span className="num"> (p {m.p_value < 0.001 ? "< 0.001" : `= ${m.p_value.toFixed(3)}`})</span> : null}
              </div>
              <div className="num text-[11px] text-ink-2">A {h.fmt(m.a_mean)} → B {h.fmt(m.b_mean)}</div>
              <div className="mt-1 text-[10.5px] text-ink-2">{h.note}</div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function Costs({ d }: { d: ImpactResponse }) {
  const keys = Array.from(new Set([d.a, d.b].flatMap((r) => Object.keys(d.costs[r] ?? {})))).filter((k) => k !== "total");
  return (
    <section aria-labelledby="h-costs" className="report-block">
      <h2 id="h-costs" className="text-base font-semibold">Programme cost (₹ / day)</h2>
      <table className="num mt-2 w-full max-w-lg text-micro">
        <thead><tr className="text-left text-ink-2"><th className="font-normal">Component</th><th className="text-right font-normal">A</th><th className="text-right font-normal">B</th></tr></thead>
        <tbody>
          {[...keys, "total"].map((k) => (
            <tr key={k} className={k === "total" ? "border-t border-line font-medium text-ink" : "text-ink"}>
              <td>{k.replaceAll("_", " ")}</td>
              <td className="text-right">{Math.round(d.costs[d.a]?.[k] ?? 0).toLocaleString("en-IN")}</td>
              <td className="text-right">{Math.round(d.costs[d.b]?.[k] ?? 0).toLocaleString("en-IN")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-[11px] text-ink-2">Rates from <code className="num">config/params.yaml</code> (economics.programme_costs, all assumptions). Value of time ₹{d.economics.driver_vot_inr_per_hr}/h.</p>
    </section>
  );
}

function Card({ id, tag, card }: { id: string; tag: string; card: Record<string, unknown> }) {
  const seeds = (card.seeds as number[]) ?? [];
  return (
    <div className="report-card rounded-[12px] border border-line bg-white/[0.025] p-3" data-testid={`card-${tag}`}>
      <div className="text-micro text-ink-2">{tag}</div>
      <div className="font-medium text-ink">{String(card.scenario_name ?? id).replaceAll("_", " ")}</div>
      <p className="text-[11px] text-ink-2">{String(card.description ?? "")}</p>
      <dl className="num mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-[11px]">
        <dt className="text-ink-2">Run</dt><dd className="truncate text-ink">{id}</dd>
        <dt className="text-ink-2">Seeds</dt><dd className="text-ink">{seeds.length > 1 ? `${seeds[0]}–${seeds[seeds.length - 1]} (${seeds.length})` : seeds.join(", ")}</dd>
        <dt className="text-ink-2">Params hash</dt><dd className="break-all text-ink">{String(card.config_sha256 ?? "not recorded")}</dd>
        <dt className="text-ink-2">Scenario hash</dt><dd className="break-all text-ink">{String(card.scenario_sha256 ?? "not recorded")}</dd>
        <dt className="text-ink-2">Code version</dt><dd className="text-ink">{card.git_sha && card.git_sha !== "nogit" ? String(card.git_sha) : "not recorded (not a git checkout)"}</dd>
      </dl>
      {Array.isArray(card.summary) ? <ul className="mt-2 list-disc pl-4 text-[11px] text-ink-2">{(card.summary as string[]).map((s, i) => <li key={i}>{s}</li>)}</ul> : null}
    </div>
  );
}

export function ImpactReport() {
  const params = useSearchParams();
  const a = params.get("a") ?? "demo_batch_baseline";
  const b = params.get("b") ?? "demo_batch_combined_example";
  const imp = useQuery({ queryKey: ["impact", a, b], queryFn: () => api.impact(a, b), staleTime: Infinity, retry: false });
  const asm = useQuery({ queryKey: ["doc", "assumptions"], queryFn: () => api.doc("assumptions"), staleTime: Infinity });
  const val = useQuery({ queryKey: ["doc", "validation"], queryFn: () => api.doc("validation"), staleTime: Infinity });
  const d = imp.data;
  const nameA = String(d?.cards[a]?.scenario_name ?? a).replaceAll("_", " ");
  const nameB = String(d?.cards[b]?.scenario_name ?? b).replaceAll("_", " ");

  return (
    <main id="main" tabIndex={-1} className="report relative h-dvh overflow-y-auto bg-ground print:h-auto print:overflow-visible print:bg-white" data-testid="report">
      <div className="print:hidden"><TopBar /></div>
      <article className="mx-auto max-w-[960px] space-y-6 px-gutter pt-[calc(var(--spacing-topbar)+var(--spacing-gutter)*2.5)] pb-12 print:max-w-none print:p-0 print:text-black">
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-micro text-ink-2">KerbIQ impact report, Commercial Street, Shivajinagar</p>
            <h1 className="text-xl font-semibold tracking-tight text-ink">{nameB} compared with {nameA}</h1>
            <p className="text-micro text-ink-2">Generated {new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })} from simulation outputs; every figure is read from the runs below.</p>
          </div>
          <div className="flex gap-2 print:hidden">
            <Link href={`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`} className="inline-flex h-9 items-center rounded-control border border-line-strong px-3 text-ink hover:bg-white/5">Open in Compare</Link>
            <button type="button" onClick={() => window.print()} disabled={!d} className="inline-flex h-9 items-center gap-2 rounded-control bg-flow px-3 font-semibold text-[#04201c] hover:brightness-110 disabled:opacity-45" data-testid="download-pdf">
              <Printer className="size-4" /> Download PDF
            </button>
          </div>
        </header>
        {imp.isError ? (
          <div className="glass"><ErrorPanel title="Couldn't build this report" error={imp.error} onRetry={() => void imp.refetch()} /></div>
        ) : !d ? (
          <div className="skeleton h-64" role="status" aria-label="Loading report" />
        ) : (
          <>
            <Headline d={d} />
            <Costs d={d} />
            <section aria-labelledby="h-cards" className="report-block">
              <h2 id="h-cards" className="text-base font-semibold">Scenario cards</h2>
              <div className="mt-2 grid gap-2 md:grid-cols-2">
                <Card id={a} tag="A (status quo)" card={d.cards[a] ?? {}} />
                <Card id={b} tag="B (policy)" card={d.cards[b] ?? {}} />
              </div>
            </section>
            <section aria-labelledby="h-method" className="report-block text-ui text-ink-2 print:text-black">
              <h2 id="h-method" className="text-base font-semibold text-ink">Method</h2>
              <p className="mt-1">Each seed is one simulated 06:00–22:00 day of the calibrated mesoscopic model. Net city benefit per day = kerb revenue + fines − programme cost − vehicle-hours lost × value of time (₹{d.economics.driver_vot_inr_per_hr}/h). Differences are computed per seed and summarised with a t-interval.</p>
            </section>
          </>
        )}
        <section aria-labelledby="h-lim" className="report-block text-ui text-ink-2 print:text-black" data-testid="limitations">
          <h2 id="h-lim" className="text-base font-semibold text-ink">Limitations</h2>
          {val.data ? <Markdown source={section(val.data.markdown, "Limitations")} /> : <p>Loading…</p>}
        </section>
        <section aria-labelledby="h-asm" className="report-block text-ui text-ink-2 print:text-black" data-testid="assumptions">
          <h2 id="h-asm" className="text-base font-semibold text-ink">Assumptions</h2>
          <p className="text-[11px]">From <code className="num">docs/ASSUMPTIONS.md</code>, as of this report.</p>
          {asm.data ? <Markdown source={asm.data.markdown} /> : asm.isError ? <p>Couldn&apos;t load the assumptions document.</p> : <p>Loading…</p>}
        </section>
      </article>
    </main>
  );
}
